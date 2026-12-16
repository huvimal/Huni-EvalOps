# Real model changes

300 Vietnamese requests from MASSIVE, 18 classes, exact answer required. Baseline: Qwen2.5 1.5B with prompts/intent.txt at temperature 0. Allowed drop: 5 points.

| Change | Passed | Change in pass rate | Interval | Worse / better cases | Decision |
|---|---:|---:|---:|---:|---|
| None, second run | 127/300 | +0.0 | -0.9 to +0.9 | 0 / 0 | passed |
| Temperature 0.7 | 121/300 | -2.0 | -4.5 to +0.2 | 11 / 5 | passed |
| Shorter prompt without descriptions | 135/300 | +2.7 | -1.9 to +7.3 | 31 / 39 | passed |
| Qwen2.5 0.5B | 45/300 | -27.3 | -32.0 to -23.0 | 86 / 4 | blocked |
| Qwen2.5 3B | 99/300 | -9.3 | -14.2 to -4.6 | 53 / 25 | blocked |
