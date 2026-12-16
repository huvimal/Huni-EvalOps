"""The statistics behind the gate. Standard library only."""
from __future__ import annotations

import math
import random
from functools import lru_cache
from statistics import NormalDist


def z_value(confidence: float) -> float:
    """One-sided. At 0.95, each end of the interval is wrong at most 5% of the time."""
    return NormalDist().inv_cdf(confidence)


@lru_cache(maxsize=100_000)
def paired_interval(gained: int, lost: int, n: int, confidence: float = 0.95) -> tuple[float, float]:
    """Interval for the change in pass rate when both versions answered the same n cases.

    gained: cases only the candidate passes. lost: cases only the baseline passes.
    Tango's score interval (Statistics in Medicine, 1998). Unlike a bootstrap, it does not collapse
    to zero width when the two versions agree on every case.
    """
    if not (n > 0 and gained >= 0 and lost >= 0 and gained + lost <= n):
        raise ValueError("Counts must be non-negative and fit in n")
    z = z_value(confidence)

    def score(change: float) -> float:
        b = -gained - lost + (2 * n - gained + lost) * change
        c = -lost * change * (1 - change)
        q = (math.sqrt(max(0.0, b * b - 8 * n * c)) - b) / (4 * n)
        variance = n * (2 * q + change * (1 - change))
        top = gained - lost - n * change
        return top / math.sqrt(variance) if variance > 1e-15 else math.copysign(math.inf, top) if top else 0.0

    def edge(goal: float, low: float, high: float) -> float:
        for _ in range(60):  # score() falls as change rises
            middle = (low + high) / 2
            low, high = (middle, high) if score(middle) > goal else (low, middle)
        return (low + high) / 2
    observed = (gained - lost) / n
    return min(observed, edge(z, -1 + 1e-12, observed)), max(observed, edge(-z, observed, 1 - 1e-12))


def cases_needed(margin: float, disagreement: float, confidence: float = 0.95, power: float = 0.9) -> int:
    """Cases needed to pass an unchanged version with the given probability, if the two runs disagree on this share of cases."""
    if not (0 < margin < 1 and 0 < disagreement <= 1):
        raise ValueError("margin and disagreement must be between 0 and 1")
    return math.ceil((z_value(confidence) + z_value(power)) ** 2 * disagreement / margin ** 2)


def kappa(pairs: list[tuple[bool, bool]]) -> float | None:
    """Cohen's kappa: agreement beyond what the two raters' habits would give by chance."""
    n = len(pairs)
    if not n:
        return None
    agree = sum(a == b for a, b in pairs) / n
    a, b = sum(x for x, _ in pairs) / n, sum(y for _, y in pairs) / n
    chance = a * b + (1 - a) * (1 - b)
    return None if chance == 1 else (agree - chance) / (1 - chance)


def kappa_interval(pairs: list[tuple[bool, bool]], rounds: int = 2000, seed: int = 815) -> tuple[float, float] | None:
    """90% bootstrap interval, or None when there is too little variety to say anything."""
    rng = random.Random(seed)
    values = sorted(k for _ in range(rounds) if (k := kappa(rng.choices(pairs, k=len(pairs)))) is not None) if pairs else []
    return (values[int(0.05 * len(values))], values[int(0.95 * len(values)) - 1]) if len(values) > rounds * 0.9 else None
