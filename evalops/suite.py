"""Test cases and the checks that score an answer."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path


class SuiteError(ValueError):
    pass


@dataclass(frozen=True)
class Case:
    id: str
    input: str
    checks: tuple
    critical: bool = False
    group: str = ""


@dataclass(frozen=True)
class Suite:
    cases: tuple[Case, ...]
    sha256: str


def fold(text: str) -> str:
    return " ".join(str(text).casefold().split())


def json_in(answer: str):
    """The JSON value in an answer, with or without a code fence. None if there is not exactly one readable value."""
    found = re.search(r"```(?:json)?\s*(.*?)```", answer, re.S)
    try:
        return json.loads(found[1] if found else answer)
    except ValueError:
        return None


def number_in(answer: str) -> float | None:
    """The only number in the answer. Reads 1.250.000 and 1,250,000 as thousands, 2.5 and 2,5 as decimals."""
    found = re.findall(r"-?\d+(?:[.,]\d+)*", answer)
    if len(found) != 1:
        return None
    text = found[0]
    if re.fullmatch(r"-?\d{1,3}([.,])\d{3}(?:\1\d{3})*", text):
        return float(re.sub(r"[.,]", "", text))
    return float(text.replace(",", ".")) if len(re.findall(r"[.,]", text)) <= 1 else None


# Each check gets the answer and the expected value from the suite file.
CHECKS = {
    "equals": lambda answer, want: fold(answer).strip(" .\"'`") == fold(want),
    "contains": lambda answer, want: all(fold(w) in fold(answer) for w in ([want] if isinstance(want, str) else want)),
    "not_contains": lambda answer, want: not any(fold(w) in fold(answer) for w in ([want] if isinstance(want, str) else want)),
    "regex": lambda answer, want: bool(re.search(want, answer, re.I | re.S)),
    "json_equals": lambda answer, want: (got := json_in(answer)) == want and json.dumps(got, sort_keys=True) == json.dumps(want, sort_keys=True),
    "number": lambda answer, want: (got := number_in(answer)) is not None and abs(got - want) <= 1e-9 * max(1, abs(want)),
    "max_characters": lambda answer, want: len(answer.strip()) <= want,
}


def score(case: Case, answer: str | None) -> list[str]:
    """Names of the checks that failed. An empty list means the case passed."""
    if answer is None:
        return ["no_answer"]
    return [name for name, want in case.checks if not CHECKS[name](answer, want)]


def load(path: str | Path) -> Suite:
    raw, cases, seen = Path(path).read_bytes(), [], set()
    for number, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            unknown = set(row) - {"id", "input", "checks", "critical", "group"}
            if unknown or row["id"] in seen or not row["checks"] or not set(row["checks"]) <= set(CHECKS) or type(row.get("critical", False)) is not bool:
                raise SuiteError("unknown field or check, repeated id, or no check")
            if "regex" in row["checks"]:
                re.compile(row["checks"]["regex"])
            seen.add(row["id"])
            cases.append(Case(row["id"], row["input"], tuple(row["checks"].items()), row.get("critical", False), row.get("group", "")))
        except (ValueError, KeyError, TypeError, re.error) as error:
            raise SuiteError(f"{path}, line {number}: {error}") from None
    if not cases:
        raise SuiteError(f"{path} has no cases")
    return Suite(tuple(cases), hashlib.sha256(raw).hexdigest())
