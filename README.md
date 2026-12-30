# CutQC · Export quality review

**Catch rendering and audio failures before delivering a video.**

CutQC is a local media-engineering project: decode a video, detect candidate black frames, frozen images, total silence and one-sided audio dropouts, then review the timestamped results. It compares a low-threshold detector with a duration- and context-aware policy that honors explicit editorial intent. No machine learning model or external service is involved.

![CutQC architecture showing decoding, detection, policy and timecoded review](docs/workflow.svg)

## Run

Requires Python 3.10+ and FFmpeg/ffprobe on PATH, with H.264/libx264 and AAC for fixture generation. Install FFmpeg from [ffmpeg.org/download.html](https://ffmpeg.org/download.html), then confirm `ffmpeg -version` and `ffprobe -version` in your terminal. Windows may use `py` instead of `python` if that is how Python is installed.

```sh
python -B server.py
```

Open **http://127.0.0.1:8768/**. Eight included clips are wholly synthetic, generated from test patterns and tones. Select interrupted render to see three timecoded flags. Click a timeline interval or flag to seek; use context-aware/raw baseline toggles to compare review noise. Try **Intentional title and fade**, then disable declared intent. **Brief but unacceptable glitch** exposes the downside of minimum-duration rules: real brief faults can disappear. **Regenerate synthetic fixtures** rebuilds all eight clips and reruns the benchmark.

To analyze a supported local media file from the terminal, not uploaded to the dashboard:

```sh
python -B cutqc.py fixtures/export_faults.mp4
python -B fixtures.py
python -B benchmark.py
python -B -m unittest discover -s tests -p "test_cutqc.py" -v
python -B -m unittest discover -s tests -p "test_recheck.py" -v
```

Optional `--intent intent.json` accepts an array of declared intervals, e.g. `[{"kind":"black","start":0,"end":1}]`. Supported kinds: black, freeze, silence, left_dropout, right_dropout. Times are seconds, finite, ordered, and bounded by clip duration.

## Why it is not just a detector wrapper

- FFmpeg visual filters flag black pixels and low-motion intervals. A black region can also appear static, so interval subtraction prevents counting it twice.
- Scan left and right audio channels independently. Intersection identifies total silence; set subtraction identifies one-sided dropout.
- Baseline returns raw candidate intervals. Context-aware policy subtracts *only the overlapping interval* of predeclared editorial intent, then tests the remainder against per-category minimum durations. Review retains the suppressed intervals and their reason.
- Evaluate with same-type, one-to-one interval matching using temporal intersection-over-union ≥ 0.5. Maximum-cardinality matching prevents duplicate detections inflating results. Boundary error is calculated only for matched detections.

The [December 26 recheck](RECHECK.md) corrects unequal-stream tail handling and tests longer synthetic media; the original controlled benchmark below is preserved as historical evidence.

## Controlled benchmark

Eight 8-second generated clips, 64 seconds total, 13 genuine labeled anomalies. Ground truth and editorial intent are separately declared in `fixtures.py`. Same raw detector output in both policies. Results on Python 3.12 / FFmpeg 7.1.6:

| Metric | Raw baseline | Context-aware |
|---|---:|---:|
| True positives | 13 | 11 |
| False positives | 10 | 1 |
| False negatives | 0 | 2 |
| Precision | 56.52% | 91.67% |
| Recall | 100% | 84.62% |
| F1 | 0.7222 | 0.8800 |
| Matched boundary mean absolute error | 0.0015 s | 0.0018 s |

The aware policy removed 9 false alarms but missed two genuine brief faults (0.32-second black and stereo silence). It still flagged an intentional still without a declaration. These examples demonstrate the tradeoff; they do not establish real-world generalization or sub-frame accuracy. Timing results reflect synthetic aligned intervals, and frame rate/audio buffering limit precision. This tiny designed fixture set is not an independent holdout. See [methodology](BENCHMARK.md), [full outputs](benchmark.json) and [interview notes](INTERVIEW.md).

## Verification and scope

17 automated tests passed on the cloud Linux environment, including real FFmpeg execution, channel partition, malformed intent, missing audio, trailing intervals, local HTTP analysis and byte-range seeking support. JavaScript syntax was checked. A headless browser verification was attempted but the environment's Chromium executable was absent; interactive playback/UI rendering was not visually verified. This initial FFmpeg verification did not include native Windows execution; see the separate Windows-native adapter evidence below. Production deployment is not claimed.

The web lab binds to numeric loopback, accepts only generated fixture IDs, uses no shell or remote URL, and checks Host plus same-origin POST. CLI accepts local MP4/MOV/MKV/WebM up to 512 MiB, ten minutes, first video and first audio stream. FFmpeg input protocol is restricted to file. No browser upload or private client footage. Audio checks skip missing/multichannel tracks with a warning, mono checks silence only. Format extension alone does not guarantee decoder support. Audio dB and visual thresholds are intentionally simple and can confuse intentional silence, natural stillness or dark scenes with defects. Terminal boundaries may be one frame off, and earlier candidate detection can miss sufficiently short faults. Always review before delivery.

## Development note

AI-assisted initial coding and documentation for a portfolio learning exercise. Generated fixtures, benchmark and tests were executed; no claim of independent human authorship or customer usage. FFmpeg is an external prerequisite, not bundled. Technical reference: [FFmpeg filter documentation](https://ffmpeg.org/ffmpeg-filters.html#blackdetect).

## Windows-native adapter

If FFmpeg is unavailable, see [Windows-native instructions and measured results](WINDOWS_NATIVE.md). This adapter has separate evidence and limits; it is not identical to the FFmpeg backend.
