"""Compare a candidate run with a baseline run and decide."""
from __future__ import annotations

from dataclasses import dataclass

from .stats import cases_needed, paired_interval
from .suite import Suite


class GateError(ValueError):
    pass


@dataclass(frozen=True)
class Policy:
    margin: float = 0.05        # the largest drop you are willing to miss
    confidence: float = 0.95
    allow_unclear: bool = False


def decide(gained: int, lost: int, n: int, policy: Policy) -> str:
    """passed: a drop larger than the margin is ruled out. blocked: the pass rate did fall. unclear: too few cases to tell."""
    low, high = paired_interval(gained, lost, n, policy.confidence)
    if low > -policy.margin:
        return "passed"
    return "blocked" if high < 0 else "unclear"


def compare(suite: Suite, baseline: dict, candidate: dict, policy: Policy) -> dict:
    for name, run in (("baseline", baseline), ("candidate", candidate)):
        if run["suite_sha256"] != suite.sha256:
            raise GateError(f"The {name} run used a different version of the suite. Record it again.")
        if set(run["results"]) != {c.id for c in suite.cases}:
            raise GateError(f"The {name} run does not cover every case.")
    before, after = ({i: r["passed"] for i, r in run["results"].items()} for run in (baseline, candidate))
    gained = [c.id for c in suite.cases if after[c.id] and not before[c.id]]
    lost = [c.id for c in suite.cases if before[c.id] and not after[c.id]]
    n = len(suite.cases)
    critical = [c.id for c in suite.cases if c.critical and c.id in lost]
    statistical = decide(len(gained), len(lost), n, policy)
    low, high = paired_interval(len(gained), len(lost), n, policy.confidence)
    reasons = []
    if critical:
        reasons.append(f"Critical cases now fail: {', '.join(critical)}.")
    if statistical == "blocked":
        reasons.append(f"The pass rate fell. The drop is between {-100 * high:.1f} and {-100 * low:.1f} points.")
    elif statistical == "unclear":
        rate = max((len(gained) + len(lost)) / n, 1 / n)
        reasons.append(f"The suite cannot rule out a drop of more than {100 * policy.margin:g} points (it could be as large as {-100 * low:.1f}). "
                       f"An unchanged version would need about {cases_needed(policy.margin, rate, policy.confidence)} cases at this rate of disagreement.")
    else:
        reasons.append(f"A drop of more than {100 * policy.margin:g} points is ruled out at {100 * policy.confidence:g}% confidence.")
    decision = "blocked" if critical or statistical == "blocked" else "passed" if statistical == "passed" or policy.allow_unclear else "unclear"
    groups = {}
    for c in suite.cases:
        g = groups.setdefault(c.group, {"cases": 0, "baseline": 0, "candidate": 0})
        g["cases"] += 1
        g["baseline"] += before[c.id]
        g["candidate"] += after[c.id]
    return {"decision": decision, "reasons": reasons, "cases": n, "baseline_passed": sum(before.values()), "candidate_passed": sum(after.values()),
            "change": (len(gained) - len(lost)) / n, "interval": [low, high], "gained": gained, "lost": lost, "critical_lost": critical, "groups": groups}
