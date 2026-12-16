# Huni EvalOps

Checks whether a new prompt or model is worse than the one in use, and fails the pull request if it is. It tells a real drop from random noise, and says so when the test suite is too small to know.

![Report for a blocked change, with the interval and the cases that got worse](docs/report.png)

## Results

**Five changes to a real model.** Baseline: Qwen2.5 1.5B sorting 300 Vietnamese requests into 18 classes. The allowed drop is 5 points:

| Change | Passed | Change in points | Likely range | Decision |
| --- | ---: | ---: | ---: | --- |
| None (baseline run again) | 127/300 | 0.0 | −0.9 to +0.9 | passed |
| Temperature 0.7 | 121/300 | −2.0 | −4.5 to +0.2 | passed |
| Shorter prompt | 135/300 | +2.7 | −1.9 to +7.3 | passed |
| Smaller model, 0.5B | 45/300 | −27.3 | −32.0 to −23.0 | **blocked** |
| Larger model, 3B | 99/300 | −9.3 | −14.2 to −4.6 | **blocked** |

The larger model was the surprise. It often chose the right class but copied the description from the prompt, such as `lists: to-do and shopping lists` where the application expects `lists`. Looking only at the first word it beats the baseline, 161 to 145. Swapping it in without changing the prompt would still have broken the application.

**Compared with a fixed threshold.** A common rule is "block if the pass rate drops by more than 5 points". I simulated 5,000 comparisons per row, where two runs of the same version disagree on 10% of cases:

| Real change | Cases | Fixed threshold lets it through | This gate lets it through |
| --- | ---: | ---: | ---: |
| 8 points worse | 50 | 30.1% | 1.5% |
| 8 points worse | 100 | 26.9% | 0.7% |
| 8 points worse | 400 | 8.0% | 0.1% |
| None | 50 | 87.3% | 24.9% |
| None | 100 | 96.4% | 44.3% |
| None | 400 | 99.9% | 93.3% |

The price is in the lower rows. With 50 or 100 cases, this gate often answers "not enough evidence" for a harmless change. It takes about 350 cases to pass an unchanged version nine times out of ten. `python -m evalops plan` calculates this for your own numbers. All rows are in [reports](reports).

## How it works

```mermaid
flowchart LR
    S[Test suite] --> R[Run the candidate] --> K[Score every answer]
    B[Recorded baseline] --> P[Compare case by case]
    K --> P
    P --> C{Critical case lost?}
    C -->|yes| X[Blocked]
    C -->|no| I{Likely range of the change}
    I -->|no drop beyond the limit| OK[Passed]
    I -->|entirely below zero| X
    I -->|anything else| U[Not enough evidence]
```

- **Cases are compared in pairs.** Both versions answer the same questions, so only the cases where they differ count. The range is Tango's score interval for paired proportions, checked by simulation in the tests.
- **Critical cases block on their own**, whatever the average says.
- **A broken connection is an error, not a regression.** If more than 2% of calls get no answer, the run stops.
- **Runs record their prompt, model, settings and suite fingerprint.** Runs from different suite versions cannot be compared.
- **Model judges must earn their place.** `python -m evalops judge` compares a judge with human labels using Cohen's kappa and advises against it when agreement is too low or too uncertain.

## Run it

No packages are needed, only Python 3.11 or newer:

```bash
python -m evalops run --suite suites/support.jsonl --function examples.support_bot:classify --out runs/support.json
python -m evalops gate --suite suites/support.jsonl --baseline baselines/support.json --candidate runs/support.json
```

This ends with "Not enough evidence to pass", because six cases prove very little. Add `--allow-unclear` to accept that.

For a model, give a prompt file and any OpenAI-compatible address:

```bash
export LLM_MODEL=qwen2.5:1.5b LLM_BASE_URL=http://127.0.0.1:11434/v1
python -m evalops run --suite suites/intent.jsonl --prompt prompts/intent.txt --max-tokens 8 --out runs/candidate.json
python -m evalops gate --suite suites/intent.jsonl --baseline baselines/intent.json --candidate runs/candidate.json --html runs/report.html
```

A suite has one case per line: `{"id": "a1", "input": "...", "checks": {"contains": "hoàn tiền"}, "critical": true}`. The checks are `equals`, `contains`, `not_contains`, `regex`, `json_equals`, `number` and `max_characters`.

**In CI**, the [`quality-gate` job](.github/workflows/checks.yml) starts Qwen2.5 1.5B on the free GitHub runner for every pull request and takes a few minutes. Edit `prompts/intent.txt` in a pull request to see it work. To accept a new baseline, commit its run file as `baselines/intent.json`.

Tests: `python -m unittest discover -s tests`

## Limits

- The baseline passes only 42% of cases. A 1.5B model is used because it is fast enough for every pull request, not because it is good at this.
- The gate sees only what the suite tests. Requests of a kind that is missing from it can get worse unnoticed.
- Blocking starts when a drop is real, even if it may be smaller than the limit. Raise `--confidence` to block less often.
- Repeated attempts on the same pull request raise the chance that a bad version passes by luck.
- I have not evaluated a model judge here, because that needs independent human labels.
- The classes come from [MASSIVE](suites/README.md). Some of its labels are debatable.
