# Interview walkthrough

**30-second pitch:** CutQC explores a real post-production pain point: spotting rendering or audio glitches before export delivery. It uses FFmpeg to generate candidate intervals, then separates coincident events and applies a duration/declared-intent policy. The local interface makes the timecoded evidence reviewable. In an eight-clip synthetic benchmark, the aware policy reduced false positives from 10 to 1 at the cost of two missed short faults.

- Why not mark every black frame? Creative fades and scene transitions can be intentional. Duration may reduce noise but will miss genuinely short faults; explicit editor metadata is a separate gate, not inferred creative context.
- How identify dropout? Let L and R be intervals of low audio amplitude. Full silence is intersection L ∩ R. Left dropout is L minus that intersection, likewise right. This avoids counting one shared silence three times.
- Why use interval IoU? An overlapping detection may still have incorrect boundaries. IoU compares overlap length to combined span; one-to-one matching prevents repeated flags matching the same truth. Precision/recall measure errors by event, not individual frames.
- Did the aware method always improve? No. Precision rose from 56.52% to 91.67%, recall fell from 100% to 84.62%. Two real 0.32-second defects were dropped, one unannotated intended still remained flagged.
- Is this AI? No. The filters and policies are deterministic signal processing. Model-based semantic context would be a different project requiring data and independent eval.
- What did you test? Unit interval arithmetic, malformed metadata, mono/no audio behavior (no-audio test), terminal silence/freeze, real decoded synthetic clips, HTTP range response and restrictions. Browser visual verification was blocked by unavailable Chromium binary. 
- How would you improve? Annotated consented footage, per-project configurable thresholds, loudness/subjective quality checks, video stream timing drift, robust multi-audio layout detection, nonblocking scan jobs and explicit human review decisions.

The initial code is AI-assisted. Learn the implementation, reproduce the benchmark, adjust a threshold, then explain the actual changes and test results you personally made.
