---
name: eval-accuracy
description: Measure hushcap's word error rate, memory and latency on accented English and compare with the recorded baseline. Use after any change to engine.py, text.py, model choice or engine defaults, and before releases.
---

# Accuracy / resource benchmark

```bash
python tools/eval_wer.py                 # first run downloads EDACC Indian-English clips into eval-data/
python tools/eval_wer.py --wav my.wav --ref my.txt   # any recording + reference transcript
```

It replays the audio **in real time** (~4 minutes), so run it in the background and wait for the
notification instead of polling. Output: WER, settle lag, decode time, display updates/s, RAM
(needs `psutil`, included in `.[dev]`).

## Baseline (keep or beat)

| Metric | Value |
|---|---|
| WER | ≈ 11.2 % (569 words) |
| RAM while running | ≈ 340 MB avg, ≤ ~360 MB max (target: below ~380 MB) |
| Settle lag | ≈ 0.96 s avg, p90 ≈ 1.3 s |
| Display updates | ≈ 2.7 / s |

Numbers come from an Intel i7-10750H; other CPUs differ, so compare against a baseline run on the
same machine (check out `main`, run, then your branch). The sample is small (3 speakers): treat
differences under ~1 percentage point as noise. Many "errors" are normalization (e.g. "gonna" vs
"going to", digits) — inspect the diff before concluding.

Never publish comparisons against commercial products in the repo.
