"""Windows-native CutQC adapter: Media Foundation, not an FFmpeg executable.

Only local MP4 files. Frame timestamps use the nominal constant frame rate.
Audio decoding uses a separate native audio-only capture to avoid A/V startup
offset in synchronized capture. No audio is played or synthesized.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import time
from pathlib import Path

from cutqc import BASE, local_media, merge, intersect, subtract, segment, classify, validate_intent
from benchmark import score, aggregate

BACKEND = "Windows Media Foundation (OpenCV CAP_MSMF)"
BLACK_LUMA = 25
BLACK_RATIO = .98
FREEZE_DIFFERENCE = 255 * 10 ** (-55 / 20)
SILENCE_AMPLITUDE = 32768 * 10 ** (-45 / 20)
RAW_DURATION = .18


def libraries():
    if os.name != "nt":
        raise RuntimeError("The Windows-native adapter requires Windows Media Foundation.")
    try:
        import cv2
        import numpy as np
    except ImportError as exc:
        raise RuntimeError("The Windows-native adapter requires OpenCV and NumPy in the selected Python environment.") from exc
    return cv2, np


def runs(flags, step, np):
    """Inclusive sample/frame flags to half-open time intervals."""
    x = np.asarray(flags, dtype=np.int8)
    changes = np.flatnonzero(np.diff(np.r_[0, x, 0]))
    return [(float(s) * step, float(e) * step)
            for s, e in zip(changes[::2], changes[1::2])
            if (e-s)*step >= RAW_DURATION]


def check_deadline(deadline):
    if time.monotonic() > deadline:
        raise RuntimeError("Windows-native decoding exceeded the 120-second lab limit.")


def native_video(path, cv2, np, deadline):
    cap = cv2.VideoCapture(str(path), cv2.CAP_MSMF)
    try:
        if not cap.isOpened() or cap.getBackendName() != "MSMF":
            raise RuntimeError("Media Foundation could not decode this local MP4.")
        fps = cap.get(cv2.CAP_PROP_FPS)
        count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        width = cap.get(cv2.CAP_PROP_FRAME_WIDTH)
        height = cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
        if (not all(math.isfinite(x) for x in (fps, count, width, height)) or not 1 <= fps <= 240
                or not 0 < count <= 600*fps or not 1 <= width <= 4096 or not 1 <= height <= 2160):
            raise ValueError("Unsupported video metadata: bad frame rate/count, dimensions, or duration over ten minutes.")
        black, frozen = [], []
        prev = None
        while True:
            check_deadline(deadline)
            ok, frame = cap.read()
            if not ok:
                break
            if frame is None or frame.ndim != 3 or frame.shape[:2] != (int(height), int(width)):
                raise RuntimeError("Unexpected native decoded frame shape.")
            if len(black) >= math.ceil(count):
                raise RuntimeError("Decoded more frames than the reported frame count; timing may be invalid.")
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            black.append(float((gray <= BLACK_LUMA).mean()) >= BLACK_RATIO)
            frozen.append(prev is not None and float(cv2.absdiff(gray, prev).mean()) <= FREEZE_DIFFERENCE)
            prev = gray
        if len(black) != int(count):
            raise RuntimeError(f"Native video decoded {len(black)} frames; expected {int(count)}. No partial result.")
        duration = len(black)/fps
        # A repeated-frame pair starts with the immediately preceding frame.
        freeze_flags = list(frozen)
        for i in range(1, len(frozen)):
            if frozen[i] and not frozen[i-1]:
                freeze_flags[i-1] = True
        black_intervals = runs(black, 1/fps, np)
        freeze_intervals = subtract(runs(freeze_flags, 1/fps, np), black_intervals)
        return {"duration": duration, "width": int(width), "height": int(height)}, black_intervals, freeze_intervals
    finally:
        cap.release()


def native_audio(path, duration, cv2, np, deadline):
    cap = cv2.VideoCapture(str(path), cv2.CAP_MSMF,
                           [cv2.CAP_PROP_VIDEO_STREAM, -1, cv2.CAP_PROP_AUDIO_STREAM, 0])
    try:
        if not cap.isOpened() or cap.getBackendName() != "MSMF":
            return 0, [], ["No native audio track decoded (missing/unsupported audio or decoder failure); audio checks not run."]
        channels = int(cap.get(cv2.CAP_PROP_AUDIO_TOTAL_CHANNELS))
        rate = cap.get(cv2.CAP_PROP_AUDIO_SAMPLES_PER_SECOND)
        base = int(cap.get(cv2.CAP_PROP_AUDIO_BASE_INDEX))
        if channels not in (1,2):
            return channels, [], ["Native audio is not supported mono/stereo; audio checks not run."]
        if not math.isfinite(rate) or not 8000 <= rate <= 192000 or base < 1:
            raise RuntimeError("Invalid native audio metadata.")
        # Boolean amplitude flags require only one byte per sample, not full PCM.
        # Audio duration/position checked before accepting the result.
        flags = [[] for _ in range(channels)]
        total = 0
        while cap.grab():
            check_deadline(deadline)
            pos = cap.get(cv2.CAP_PROP_AUDIO_POS)
            if not math.isfinite(pos) or abs(pos-total) > 1:
                raise RuntimeError("Noncontinuous native audio sample position; no partial result.")
            size = None
            for ch in range(channels):
                ok, pcm = cap.retrieve(None, base+ch)
                if not ok or pcm is None or pcm.dtype != np.int16 or pcm.size == 0:
                    raise RuntimeError("Incomplete native audio sample block.")
                if size is None:
                    size = pcm.size
                elif size != pcm.size:
                    raise RuntimeError("Native audio channel lengths differ.")
                flags[ch].append(np.abs(pcm.ravel().astype(np.int32)) <= SILENCE_AMPLITUDE)
            total += size
            if total > (duration+.5)*rate:
                raise RuntimeError("Native audio is longer than the decoded video; alignment unsupported.")
        if total == 0 or abs(total/rate-duration) > .5:
            raise RuntimeError("Native audio length and video duration disagree; no partial result.")
        intervals = []
        for chunks in flags:
            # This clip limit bounds storage; trim AAC padding at the video end.
            intervals.append([(s, min(duration,e)) for s,e in runs(np.concatenate(chunks), 1/rate, np) if s < duration])
        warnings = ["Native audio timecodes can include codec priming and resampling offsets."]
        if channels == 1:
            warnings.append("Mono audio: stereo dropout checks unavailable.")
        if total/rate < duration-.01:
            warnings.append("Audio ends before video: missing tail is not classified as silence.")
        return channels, intervals, warnings
    finally:
        cap.release()


def analyze_windows(path, intent=None):
    path = local_media(path)
    if path.suffix.lower() != ".mp4":
        raise ValueError("The native adapter is validated for constant-frame-rate local MP4 only.")
    cv2, np = libraries()
    deadline = time.monotonic()+120
    meta, black, freeze = native_video(path, cv2, np, deadline)
    channels, audio, warnings = native_audio(path, meta["duration"], cv2, np, deadline)
    meta["channels"] = channels
    kinds = {"black": merge(black), "freeze": merge(freeze)}
    if channels == 1:
        kinds["silence"] = audio[0]
    elif channels == 2:
        kinds["silence"] = intersect(*audio)
        kinds["left_dropout"] = subtract(audio[0], kinds["silence"])
        kinds["right_dropout"] = subtract(audio[1], kinds["silence"])
    raw = sorted([segment(k,s,e) for k,intervals in kinds.items() for s,e in intervals if e-s >= .15],
                 key=lambda x: (x["start"],x["kind"]))
    checked = validate_intent([] if intent is None else intent, meta["duration"])
    aware, skipped = classify(raw, "aware", checked)
    warnings.append("Native video timecodes assume constant frame rate; VFR and non-MP4 formats are not validated.")
    return {"backend": BACKEND, "metadata": meta, "baseline": raw, "aware": aware,
            "suppressed": skipped, "intent": checked, "warnings": warnings}


def run_windows_benchmark(directory=BASE/"fixtures"):
    manifest = json.loads((directory/"manifest.json").read_text(encoding="utf-8"))
    clips = []
    for clip in manifest:
        report = analyze_windows(directory/clip["filename"],clip["intent"])
        if report["metadata"]["channels"] != 2:
            raise RuntimeError(f"Expected stereo fixture: {clip['id']}.")
        clips.append({**clip,**report,"scores":{m:score(clip["truth"],report[m]) for m in ("baseline","aware")}})
    cv2, np = libraries()
    return {"backend": BACKEND, "opencv":cv2.__version__, "numpy":np.__version__,
            "dataset":"Eight unchanged synthetic, 8-second fixture clips; 64 seconds total.",
            "match":"Same kind, temporal IoU >= 0.5, one-to-one maximum cardinality.",
            "policies":{m:aggregate([c["scores"][m] for c in clips]) for m in ("baseline","aware")},
            "clips":clips}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video",nargs="?",type=Path)
    parser.add_argument("--intent",type=Path)
    parser.add_argument("--benchmark", action="store_true")
    args = parser.parse_args()
    if args.benchmark:
        if args.video or args.intent:
            parser.error("--benchmark cannot be combined with a video or intent")
        result = run_windows_benchmark()
    elif args.video:
        result = analyze_windows(args.video, json.loads(args.intent.read_text(encoding="utf-8")) if args.intent else None)
    else:
        parser.error("choose a local MP4 or --benchmark")
    print(json.dumps(result,indent=2))
