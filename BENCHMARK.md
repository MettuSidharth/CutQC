# Evaluation methodology

All eight clips were generated with FFmpeg's moving test pattern, hard black intervals, static color plates and two independent synthetic sine tones. One intentional clip adds a gradual fade-in following black. Audio defects are inserted by setting one or both tone amplitudes to zero. This deterministic construction sets time boundaries independently of the detector. It approximates a frozen render with a static plate rather than repeating the previous decoded frame; actual encoding errors, natural imagery and speech are not modeled. Files are generated from scratch; no copyrighted client footage, private data or external datasets are included.

## Thresholds

| Candidate | FFmpeg detection | Aware minimum duration |
|---|---|---:|
| Black | blackdetect, 98% black pixels, pix_th 0.10, d=0.18 s | 0.65 s |
| Freeze | freezedetect, n=-55 dB, d=0.18 s | 0.75 s |
| Silence | silencedetect per channel, n=-45 dB, d=0.18 s; intersection for stereo | 0.65 s |
| Left/right dropout | difference of per-channel silence and common silence | 0.55 s |

Merge neighboring candidate intervals within 0.06 s; retain candidates of at least 0.15 s after resolving overlapping black/freeze and common-silence/dropout categories. For context-aware inspection, subtract all matching-kind declared-intent ranges before applying thresholds. Intent is metadata supplied before inspection, not inferred by AI. A declaration suppresses real overlap even if a genuine unexpected defect occurred there; declared metadata should therefore be reviewed and time-bounded.

## Scenarios

| Fixture | Ground truth | Reason |
|---|---:|---|
| Clean export | 0 | No fault |
| Interrupted render | 3 | Black, stereo silence and static plate |
| Audio-channel failure | 3 | Left, right and shared silence |
| Intentional title and fade | 0 | Explicit black/silence/still and brief cuts |
| Mixed creative and export faults | 3 | True flags alongside declared or short editorial cuts |
| Brief but unacceptable glitch | 2 | False negatives under aware policy |
| Undeclared intentional still | 0 | A false positive when intent absent |
| End-of-export interruption | 2 | Freeze and silence through end of clip |

Run `python -B fixtures.py` then `python -B benchmark.py` to regenerate the same scenario. The benchmark uses maximum-cardinality bipartite matching with same category and temporal IoU ≥ 0.5. Micro-aggregate TP/FP/FN; precision=TP/(TP+FP), recall=TP/(TP+FN), F1 harmonic mean. Boundary MAE compares predicted/expected starts and ends for matched intervals only. No true-negative count is invented for continuous timeline space.

## Evidence

See benchmark.json for raw and aware flags, suppressed reasons, labels and per-clip scores. Naive baseline 13 TP, 10 FP, 0 FN. Aware 11 TP, 1 FP, 2 FN. These controlled fixtures establish behavior for these scenarios, not field accuracy. The thresholds were selected for this demonstration, not tuned on a separate training set. More representative evaluation would need a consented labeled diverse corpus with mixed codecs, speech, scene cuts, variable frame rates and annotation agreement.
