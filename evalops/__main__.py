"""Command line: python -m evalops {run,gate,plan,judge} --help

Exit codes of gate: 0 passed, 1 blocked or not enough evidence, 2 the input could not be used.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import report
from .gate import GateError, Policy, compare
from .run import Chat, Function, TargetError, collect, save
from .stats import cases_needed, kappa, kappa_interval
from .suite import SuiteError, load


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def run(args):
    suite = load(args.suite)
    if args.function:
        target = Function(args.function)
    else:
        if not args.model or not args.prompt:
            sys.exit("Give --function, or --prompt and --model (or LLM_MODEL).")
        target = Chat(args.model, args.base_url, os.environ.get("LLM_API_KEY") or "none", Path(args.prompt).read_text(encoding="utf-8").strip(), args.temperature, args.max_tokens)
    result = collect(suite, target, args.samples, args.workers)
    save(result, args.out)
    passed = sum(r["passed"] for r in result["results"].values())
    print(f"{passed}/{len(suite.cases)} cases passed. Saved to {args.out}")
    return 0


def gate(args):
    suite, baseline, candidate = load(args.suite), read(args.baseline), read(args.candidate)
    policy = Policy(args.margin / 100, args.confidence / 100, args.allow_unclear)
    result = compare(suite, baseline, candidate, policy)
    text = report.markdown(result, baseline, candidate, suite)
    print(text)
    if args.html:
        Path(args.html).parent.mkdir(parents=True, exist_ok=True)
        Path(args.html).write_text(report.html(result, baseline, candidate, suite, policy.margin), encoding="utf-8")
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as file:
            file.write(text)
    return int(result["decision"] != "passed")


def plan(args):
    print(f"About {cases_needed(args.margin / 100, args.disagreement / 100)} cases to pass an unchanged version 9 times in 10, "
          f"if two runs disagree on {args.disagreement:g}% of cases and the allowed drop is {args.margin:g} points.")
    return 0


def judge(args):
    """Each line of the labels file: {"id": ..., "human": true, "judge": false}"""
    rows = [json.loads(line) for line in Path(args.labels).read_text(encoding="utf-8").splitlines() if line.strip()]
    pairs = [(r["human"], r["judge"]) for r in rows]
    if not pairs or any(type(v) is not bool for p in pairs for v in p):
        raise ValueError("human and judge must be true or false on every line")
    value, interval = kappa(pairs), kappa_interval(pairs)
    print(f"{len(pairs)} labels, {sum(a == b for a, b in pairs) / len(pairs):.0%} agreement. Passed by the judge but not by a person: {sum(b and not a for a, b in pairs)}. The other way round: {sum(a and not b for a, b in pairs)}.")
    if value is None or interval is None:
        print("Too few labels, or too little variety in them, to measure agreement beyond chance.")
        return 1
    print(f"Cohen's kappa {value:.2f}, 90% interval {interval[0]:.2f} to {interval[1]:.2f}.")
    good = interval[0] >= args.min_kappa
    print("The judge may be used in a gate." if good else f"Do not let this judge block a release: the interval reaches below {args.min_kappa}.")
    return int(not good)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="evalops", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(required=True)
    p = commands.add_parser("run", help="collect answers for a suite")
    p.add_argument("--suite", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--function", help="module:function to test instead of a model")
    p.add_argument("--prompt", help="text file with the system prompt")
    p.add_argument("--model", default=os.environ.get("LLM_MODEL"))
    p.add_argument("--base-url", default=os.environ.get("LLM_BASE_URL") or "https://api.groq.com/openai/v1")
    p.add_argument("--temperature", type=float, default=0)
    p.add_argument("--max-tokens", type=int, default=300)
    p.add_argument("--samples", type=int, default=1)
    p.add_argument("--workers", type=int, default=1)
    p.set_defaults(call=run)
    p = commands.add_parser("gate", help="compare a candidate with a baseline")
    for name in ("suite", "baseline", "candidate"):
        p.add_argument(f"--{name}", required=True)
    p.add_argument("--margin", type=float, default=5, help="largest allowed drop in percentage points")
    p.add_argument("--confidence", type=float, default=95)
    p.add_argument("--allow-unclear", action="store_true", help="pass when the evidence is not enough either way")
    p.add_argument("--html")
    p.set_defaults(call=gate)
    p = commands.add_parser("plan", help="how many cases a suite needs")
    p.add_argument("--margin", type=float, default=5)
    p.add_argument("--disagreement", type=float, default=10)
    p.set_defaults(call=plan)
    p = commands.add_parser("judge", help="check an automatic judge against human labels")
    p.add_argument("--labels", required=True)
    p.add_argument("--min-kappa", type=float, default=0.6)
    p.set_defaults(call=judge)
    args = parser.parse_args(argv)
    try:
        return args.call(args)
    except (SuiteError, GateError, TargetError, OSError, ValueError, KeyError, TypeError) as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
