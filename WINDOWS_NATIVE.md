# CutQC — Windows-native inspection adapter

The original CutQC project uses FFmpeg/ffprobe. On this laptop both installed executables returned `-1058471934` (`0xC0E90002`, a Windows code-integrity policy error), and Authenticode reported both executables unsigned. The exact policy event was inaccessible. No Windows security controls, PATH, system packages or original files were changed; no alternate unsigned FFmpeg executable was installed.

A separate, explicitly selected adapter uses the already installed Python 3.11.9, OpenCV 4.13.0, and NumPy 2.4.6 to decode local MP4 through the Windows **Microsoft Media Foundation** backend (CAP_MSMF). It never calls FFmpeg as a subprocess. This is a different native implementation, not FFmpeg execution or an attempt to defeat the code-integrity decision.

## Start

From PowerShell inside the existing CutQC folder:

```powershell
cd <your-CutQC-repository>
python -B server_windows.py --port 8793
```

Wait for "Windows Media Foundation ... http://127.0.0.1:8793/" (the startup benchmark decodes all eight videos, so allow about 20–30 seconds), then open http://127.0.0.1:8793/ in a browser. The dashboard recomputes inspection results from actual video frames and PCM, not saved result screenshots. The benchmark is recomputed at startup. Select Interrupted render, Audio-channel failure, Intentional title and fade, and Brief but unacceptable glitch. Click a flag to seek, toggle baseline/context policy, and toggle editorial intent. Fixture generation is deliberately disabled in this native dashboard; original fixture generation still requires the original working FFmpeg setup.

Command-line use / tests:

```powershell
python -B cutqc_windows.py fixtures/export_faults.mp4
python -B cutqc_windows.py --benchmark
python -B -c "import sys,unittest; sys.path.insert(0,'tests'); suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromName('test_cutqc.IntervalTests'),unittest.defaultTestLoader.loadTestsFromName('test_windows_native.NativeTests')]); result=unittest.TextTestRunner(verbosity=2).run(suite); sys.exit(not result.wasSuccessful())"
```

The adapter ZIP contains only the new source/test files, results and this readme. Extract into the existing original CutQC folder to supplement its code and fixtures; leave original FFmpeg files and original benchmark intact. On a new machine use a Python environment with OpenCV built with Windows MSMF support and NumPy; this package does not install dependencies and only the laptop versions above were verified.

## Independent native implementation

* Video: decode every frame through CAP_MSMF. Convert to grayscale; black if >=98% pixels at <=25 intensity. Freeze if mean absolute adjacent frame difference <=255 * 10^(-55/20). Candidate minimum 0.18s; subtract black overlap from freeze.
* Audio: separate native audio-only capture, decode mono/stereo signed PCM. Check sample position continuity, channel lengths, rate and duration. Count contiguous samples below -45 dBFS. Intersect per-channel quiet intervals for silence, subtract for one-sided dropout. No audio playback or synthesis.
* Use unchanged original review policy, same threshold and explicit editorial-intent interval subtraction, and original one-to-one temporal IoU scoring. Bound duration and file size; restrict browser access to the existing synthetic fixtures and numeric loopback. No customer footage or external requests.

## Actual native benchmark (eight unchanged synthetic clips)

| Metric | Original FFmpeg raw / aware | Windows-native raw / aware |
|---|---:|---:|
| TP | 13 / 11 | 13 / 11 |
| FP | 10 / 1 | 10 / 1 |
| FN | 0 / 2 | 0 / 2 |
| Precision | 56.52% / 91.67% | 56.52% / 91.67% |
| Recall | 100% / 84.62% | 100.00% / 84.62% |
| F1 | .7222 / .8800 | 0.7222 / 0.88 |
| Mean matched boundary absolute error (s) | .0015 / .0018 | 0.012 / 0.0123 |

All eight files were truly decoded in the native backend. Equal detection counts on these designed fixtures do not establish full equivalence or independent generalization. The native timecodes differ: codec priming/resampling adds ~21ms to many audio interval boundaries. Video timing uses nominal CFR frame indices (not arbitrary VFR timestamps). Native adapter only validated with constant-frame-rate MP4, stereo PCM decode. No-audio/unsupported audio is explicitly warned and not silently classified as clean; other formats, variable frame rate, larger/heavier clips, production usage and fixture regeneration on Windows were not verified. Two real brief synthetic anomalies are still missed by aware policy. Original FFmpeg cloud benchmark retained separately.

## Verification

19/19 Windows tests passed (8 unchanged interval/policy tests plus 11 native integration tests, including actual eight-clip decode, baseline/intent toggles, correct stereo dropout, clean and trailing faults, local HTTP analysis, range seeking, path/origin checks, and regeneration disabled). Original FFmpeg integration tests remain cloud-verified; they cannot be rerun here with the blocked binaries. See WINDOWS_NATIVE_TESTS.txt and windows_native_benchmark.json.
