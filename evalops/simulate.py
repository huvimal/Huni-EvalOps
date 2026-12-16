"""How often does each gate make the wrong call? python -m evalops.simulate

The fixed-threshold gate blocks when the measured pass rate falls by more than 5 points.
The statistical gate is evalops.gate.decide. Both see the same simulated runs.
"""
from __future__ import annotations

import random
from pathlib import Path

from .gate import Policy, decide

ROUNDS, NOISE, POLICY = 5000, 0.10, Policy()


def trial(rng, n, drop):
    """NOISE: share of cases that change between two runs of the same version. A real drop is added on top."""
    gained = lost = 0
    for _ in range(n):
        r = rng.random()
        if r < NOISE / 2:
            gained += 1
        elif r < NOISE + drop:
            lost += 1
    return gained, lost


def measure(n, drop, rounds=ROUNDS, seed=815):
    rng = random.Random(f"{seed}-{n}-{drop}")
    out = {"fixed_blocked": 0, "passed": 0, "unclear": 0, "blocked": 0}
    for _ in range(rounds):
        gained, lost = trial(rng, n, drop)
        out["fixed_blocked"] += (lost - gained) / n > POLICY.margin
        out[decide(gained, lost, n, POLICY)] += 1
    return {k: v / rounds for k, v in out.items()}


def main():
    lines = ["# Wrong decisions by gate", "", f"{ROUNDS} simulated comparisons per row. Two runs of the same version disagree on {NOISE:.0%} of cases. Allowed drop: {100 * POLICY.margin:g} points.", "",
             "| Real change | Cases | Fixed threshold: passed | Fixed threshold: blocked | Statistical: passed | Statistical: unclear | Statistical: blocked |", "|---|---:|---:|---:|---:|---:|---:|"]
    for drop, name in ((0, "none"), (0.08, "8 points worse")):
        for n in (50, 100, 200, 400, 1000):
            r = measure(n, drop)
            lines.append(f"| {name} | {n} | {1 - r['fixed_blocked']:.1%} | {r['fixed_blocked']:.1%} | {r['passed']:.1%} | {r['unclear']:.1%} | {r['blocked']:.1%} |")
    text = "\n".join(lines)
    Path("reports").mkdir(exist_ok=True)
    Path("reports/gates.md").write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
