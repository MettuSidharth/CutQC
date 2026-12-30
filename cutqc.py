"""Deterministic video/audio quality inspection using FFmpeg detectors."""
from __future__ import annotations
import argparse
import json
import math
import re
import shutil
import subprocess
from pathlib import Path

BASE = Path(__file__).resolve().parent
KINDS = ("black", "freeze", "silence", "left_dropout", "right_dropout")
MIN_DURATION = {"black": .65, "freeze": .75, "silence": .65,
                "left_dropout": .55, "right_dropout": .55}


def command(args, timeout=120, binary="ffmpeg"):
    exe = shutil.which(binary)
    if not exe:
        raise RuntimeError(f"Install {binary} and add it to PATH.")
    p = subprocess.run([exe, *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    if p.returncode != 0:
        raise RuntimeError(f"{binary} exit {p.returncode}: {p.stderr[-500:]}")
    return p.stdout, p.stderr


def segment(kind, start, end):
    return {"kind": kind, "start": round(start, 3), "end": round(end, 3)}


def merge(intervals, threshold=.06):
    out = []
    for s, e in sorted(intervals):
        if e <= s:
            continue
        if out and s <= out[-1][1] + threshold:
            out[-1] = (out[-1][0], max(e, out[-1][1]))
        else:
            out.append((s, e))
    return out


def intersect(a, b):
    return merge((max(s, u), min(e, v)) for s, e in a for u, v in b)


def subtract(a, b):
    out = list(a)
    for u, v in b:
        rest = []
        for s, e in out:
            if v <= s or u >= e:
                rest.append((s, e))
            else:
                if s < u:
                    rest.append((s, u))
                if v < e:
                    rest.append((v, e))
        out = rest
    return out


def paired(log, start, end, duration):
    pending = None
    intervals = []
    pattern = re.compile(rf'({start}|{end}):\s*(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)')
    for m in pattern.finditer(log):
        value = max(0., min(duration, float(m.group(2))))
        if m.group(1) == start:
            pending = value
        elif pending is not None:
            intervals.append((pending, value))
            pending = None
    if pending is not None:
        intervals.append((pending, duration))
    return merge(intervals)


def local_media(path):
    path=Path(path).resolve(strict=True)
    if not path.is_file() or path.suffix.lower() not in {".mp4",".mov",".mkv",".webm"}:
        raise ValueError("Expected a local MP4, MOV, MKV or WebM file.")
    if path.stat().st_size > 512*1024*1024:
        raise ValueError("Input exceeds the 512 MiB lab limit.")
    return path


def validate_intent(intent, duration):
    if not isinstance(intent, list) or len(intent)>1000:
        raise ValueError("Intent must be an array of up to 1000 intervals.")
    checked=[]
    for item in intent:
        if not isinstance(item,dict) or set(item)!={"kind","start","end"} or item["kind"] not in KINDS:
            raise ValueError("Each interval requires a known kind, start and end.")
        s,e=item["start"],item["end"]
        if any(type(x) not in (int,float) or not math.isfinite(x) for x in (s,e)) or not 0<=s<e<=duration:
            raise ValueError("Intent times must be finite, ordered and within the clip.")
        checked.append(segment(item["kind"],s,e))
    return checked


def probe(path):
    path=local_media(path)
    out, _ = command(["-v", "error", "-protocol_whitelist", "file", "-show_format", "-show_streams", "-of", "json",
                      str(path)], binary="ffprobe")
    info = json.loads(out)
    duration = float(info["format"]["duration"])
    if not 0 < duration <= 600:
        raise ValueError("Only clips of 10 minutes or less are supported.")
    video = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    audio = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    if not video:
        raise ValueError("A video stream is required.")
    def end_time(stream):
        if not stream:
            return None
        try:
            start=float(stream.get("start_time",0))-float(info["format"].get("start_time",0))
            length=float(stream["duration"])
            end=start+length
        except (KeyError,TypeError,ValueError):
            return None
        if not math.isfinite(end) or length <= 0 or end <= 0:
            return None
        return min(duration,end)
    return {"duration": duration, "width": video["width"], "height": video["height"],
            "channels": audio["channels"] if audio else 0,
            "video_end":end_time(video), "audio_end":end_time(audio)}


def inspect(path):
    path = local_media(path)
    meta = probe(path)
    dur = meta["duration"]
    video_end = meta["video_end"] if meta["video_end"] is not None else dur
    audio_end = meta["audio_end"] if meta["audio_end"] is not None else dur
    _, log = command(["-hide_banner", "-nostats", "-protocol_whitelist", "file", "-i", str(path), "-map", "0:v:0",
                      "-an", "-vf", "blackdetect=d=0.18:pix_th=0.10:pic_th=0.98,"
                      "freezedetect=n=-55dB:d=0.18", "-f", "null", "-"])
    black = [(max(0.,float(m.group(1))), min(video_end,float(m.group(2)))) for m in
             re.finditer(r"black_start:([\d.]+)\s+black_end:([\d.]+)", log)]
    freeze = paired(log, "lavfi.freezedetect.freeze_start", "lavfi.freezedetect.freeze_end", video_end)
    # A black segment is visually static too. Avoid double counting the same defect.
    freeze = subtract(freeze, black)
    kinds = {"black": merge(black), "freeze": merge(freeze)}
    channels = meta["channels"]
    audio = []
    # Mono: silence only; stereo: independently scan channels, then partition silence/dropout.
    if channels in (1, 2):
        for c in range(channels):
            _, alog = command(["-hide_banner", "-nostats", "-protocol_whitelist", "file", "-i", str(path), "-map", "0:a:0",
                               "-vn", "-af", f"pan=mono|c0=c{c},silencedetect=n=-45dB:d=0.18",
                               "-f", "null", "-"])
            audio.append(paired(alog, "silence_start", "silence_end", audio_end))
        if channels == 1:
            kinds["silence"] = audio[0]
        else:
            kinds["silence"] = intersect(*audio)
            kinds["left_dropout"] = subtract(audio[0], kinds["silence"])
            kinds["right_dropout"] = subtract(audio[1], kinds["silence"])
    raw = [segment(kind, s, e) for kind, intervals in kinds.items() for s, e in intervals
           if e-s >= .15]
    return meta, sorted(raw, key=lambda x: (x["start"], x["kind"]))


def classify(raw, mode="aware", intent=()):
    if mode not in ("baseline", "aware"):
        raise ValueError("Invalid policy.")
    if mode == "baseline":
        return list(raw), []
    accepted, suppressed = [], []
    for item in raw:
        kind, s, e = item["kind"], item["start"], item["end"]
        declared = [(x["start"], x["end"]) for x in intent if x["kind"] == kind]
        # Coverage rather than blanket suppression; uncovered tail remains inspectable.
        remaining = subtract([(s,e)], declared)
        excluded = subtract([(s,e)], remaining)
        for u,v in excluded:
            if v-u > .001:
                suppressed.append({**segment(kind,u,v), "reason":"Declared editorial intent"})
        for u,v in remaining:
            seg = segment(kind,u,v)
            if v-u >= MIN_DURATION[kind]:
                accepted.append(seg)
            else:
                suppressed.append({**seg, "reason":"Below minimum duration"})
    return accepted, suppressed


def analyze(path, intent=None):
    meta, raw = inspect(path)
    intent = validate_intent([] if intent is None else intent, meta["duration"])
    aware, skipped = classify(raw, "aware", intent)
    warnings = (["Mono audio: stereo dropout checks unavailable."] if meta["channels"] == 1 else [] if meta["channels"] == 2 else
                ["No supported mono/stereo audio stream; audio checks not run."])
    for stream in ("video","audio"):
        if stream=="audio" and meta["channels"] not in (1,2):
            continue
        end=meta[stream+"_end"]
        if end is None:
            warnings.append(f"{stream.capitalize()} stream end unavailable; open-ended detector intervals use container duration. Verify the tail manually.")
        elif end < meta["duration"]-.10:
            warnings.append(f"{stream.capitalize()} ends at {end:.3f}s before the {meta['duration']:.3f}s container end. Missing tail is not classified as a decoded frame/audio defect.")
    return {"metadata": meta, "baseline": raw, "aware": aware, "suppressed": skipped,
            "intent": list(intent), "warnings": warnings}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("video", type=Path)
    parser.add_argument("--intent", type=Path, help="JSON array of pre-declared editorial intervals")
    args = parser.parse_args()
    intent = json.loads(args.intent.read_text()) if args.intent else []
    print(json.dumps(analyze(args.video, intent), indent=2))

if __name__ == "__main__":
    main()
