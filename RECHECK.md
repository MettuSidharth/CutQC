# Technical recheck — December 26, 2026

The original eight eight-second synthetic fixture clips, ground-truth intervals, policy benchmark and Windows-native recorded results are preserved. This follow-up tests additional real decoded synthetic media on Linux FFmpeg 7.1.6, not client footage or new native Windows acceptance.

## Diagnosed issue: unequal stream lengths

A newly generated MP4 had three seconds of video followed by three seconds of audio alone. Its last video frames froze beginning at 1.52 seconds. The prior FFmpeg path used the overall six-second container duration to close an open freeze interval, reporting 1.52–6.00 seconds despite no decoded video frames after 3.00 seconds.

The revised probe records known selected stream end timestamps relative to the format start. Open-ended freeze and silence intervals are clamped to the corresponding known stream end, not the container end. The same clip now reports 1.52–3.00 seconds and warns that the video ends before the container. A reciprocal short-audio case verifies that missing audio tail is not silently labelled decoded silence. Missing tails are warnings, not detections of a new anomaly class. If stream end metadata is unavailable, the container bound is retained with an explicit warning. Unknown/incorrect stream metadata, unusual offsets and variable timestamps still require manual verification.

## Reproducible additional checks

```sh
python -B -m unittest discover -s tests -p "test_cutqc.py" -v
python -B -m unittest discover -s tests -p "test_recheck.py" -v
```

Four new real-media tests passed:

- Unequal stream lengths in both directions: short video/open freeze and short audio/open silence.
- Terminal black frames, allowing one frame of timing difference.
- A generated 48-second stereo reel (1,200 video frames at 25 fps, 2,304,000 nominal samples per audio channel at 48 kHz). It contains 15 predeclared, well-separated fault intervals: 4 black, 4 freeze, 3 left dropout, 2 right dropout and 2 stereo silence.

On that straightforward synthetic reel, both raw and context-aware policies matched all 15 intervals with zero extra flags under the original one-to-one temporal-IoU matcher. Declaring exactly one black interval and one silence interval as editorial intent reduced context-aware flags from 15 to 13, while raw remained at 15. This tests control behavior; it does not contradict the historical benchmark's two missed brief faults or establish real-world recall.

The 17 original FFmpeg tests and the four added tests passed on the cloud Linux environment. The revised FFmpeg detector does not change the separate historical Windows Media Foundation adapter. Its old native results remain recorded in `WINDOWS_NATIVE.md` and `windows_native_benchmark.json`; native tests were not rerun during this follow-up.

The portfolio browser edition is a disclosed recorded benchmark replay, not live media analysis. A JavaScript handler test with a mocked DOM and media element exercised 64 combinations of eight clips, two recorded backends, two policy modes and both intent settings; 50 seek-handler assertions matched the timeline positions. Actual playback and visual rendering were not tested by that harness because a real Chromium executable was unavailable. Local CLI remains the entry point for different authorized video files; the local dashboard analyzes bundled generated clips only.
