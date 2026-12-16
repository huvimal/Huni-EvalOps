"""Markdown for the pull request and one HTML file for reading the failures."""
from __future__ import annotations

from html import escape

from .suite import Suite

TITLES = {"passed": "Passed", "blocked": "Blocked", "unclear": "Not enough evidence to pass"}


def target_name(run: dict) -> str:
    t = run["target"]
    return t.get("model") or t.get("function", "")


def markdown(result: dict, baseline: dict, candidate: dict, suite: Suite, limit: int = 10) -> str:
    n, (low, high) = result["cases"], result["interval"]
    lines = [f"## {TITLES[result['decision']]}", "", " ".join(result["reasons"]), "",
             "| | Passed | Pass rate |", "|---|---:|---:|", f"| Baseline ({target_name(baseline)}) | {result['baseline_passed']}/{n} | {result['baseline_passed'] / n:.1%} |",
             f"| Candidate ({target_name(candidate)}) | {result['candidate_passed']}/{n} | {result['candidate_passed'] / n:.1%} |", "",
             f"Change: {100 * result['change']:+.1f} points, interval {100 * low:+.1f} to {100 * high:+.1f}. {len(result['lost'])} cases got worse and {len(result['gained'])} got better."]
    if result["lost"]:
        cases = {c.id: c for c in suite.cases}
        lines += ["", "| Case that got worse | Input | Baseline answer | Candidate answer |", "|---|---|---|---|"]

        def cell(text):
            return " ".join(str(text if text is not None else "(no answer)").split()).replace("|", "\\|")[:80]
        for i in result["lost"][:limit]:
            lines.append(f"| {cell(i)} | {cell(cases[i].input)} | {cell(baseline['results'][i]['samples'][0]['answer'])} | {cell(candidate['results'][i]['samples'][0]['answer'])} |")
        if len(result["lost"]) > limit:
            lines += ["", f"{len(result['lost']) - limit} more are in the HTML report."]
    return "\n".join(lines) + "\n"


STYLE = """:root{color-scheme:light dark;--line:light-dark(#dde2e5,#343b40);--soft:light-dark(#59646b,#9ca8af);--bad:light-dark(#a8261c,#ff8f85);--good:light-dark(#176b3a,#6fd39a);--wait:light-dark(#875600,#f0c060)}
body{font:16px/1.5 system-ui,sans-serif;max-width:1040px;margin:40px auto;padding:0 20px;background:light-dark(#fff,#15191c);color:light-dark(#1b2125,#e6eaec)}
h1{font-size:30px;margin:0 0 8px}h2{font-size:19px;margin:40px 0 8px}.blocked{color:var(--bad)}.passed{color:var(--good)}.unclear{color:var(--wait)}p{max-width:70ch}
.wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}th,td{text-align:left;vertical-align:top;padding:10px 16px 10px 0;border-bottom:1px solid var(--line);overflow-wrap:anywhere}
td:first-child{white-space:nowrap}th{font-size:14px;color:var(--soft)}.n{text-align:right}svg{width:100%;max-width:640px;height:auto;display:block;margin:20px 0}svg text{font-size:13px;fill:var(--soft)}"""


def interval_svg(low: float, high: float, change: float, margin: float) -> str:
    """The interval on a line, with zero and the allowed drop marked."""
    reach = max(abs(low), abs(high), margin, 0.01) * 1.15

    def x(value):
        return 320 + 300 * value / reach
    return (f'<svg viewBox="0 0 640 84" role="img" aria-label="Change {100 * change:+.1f} points, interval {100 * low:+.1f} to {100 * high:+.1f}">'
            f'<line x1="20" x2="620" y1="36" y2="36" stroke="var(--line)"/><line x1="320" x2="320" y1="18" y2="54" stroke="var(--soft)"/>'
            f'<line x1="{x(-margin):.1f}" x2="{x(-margin):.1f}" y1="18" y2="54" stroke="var(--bad)" stroke-dasharray="4 3"/>'
            f'<line x1="{x(low):.1f}" x2="{x(high):.1f}" y1="36" y2="36" stroke="currentColor" stroke-width="5" stroke-linecap="round"/><circle cx="{x(change):.1f}" cy="36" r="7" fill="currentColor"/>'
            f'<text x="320" y="74" text-anchor="middle">no change</text><text x="{x(-margin):.1f}" y="12" text-anchor="middle">largest allowed drop</text></svg>')


def html(result: dict, baseline: dict, candidate: dict, suite: Suite, margin: float) -> str:
    cases, n, (low, high) = {c.id: c for c in suite.cases}, result["cases"], result["interval"]

    def table(head, rows, numeric=()):
        def row(tag, cells):
            return "<tr>" + "".join(f'<{tag}{" class=n" if i in numeric else ""}>{escape(str(c))}</{tag}>' for i, c in enumerate(cells)) + "</tr>"
        return f'<div class="wrap"><table><thead>{row("th", head)}</thead><tbody>{"".join(row("td", r) for r in rows)}</tbody></table></div>'

    def answers(ids):
        def first(run, i):
            a = run["results"][i]["samples"][0]["answer"]
            return a if a is not None else "(no answer)"
        return table(["Case", "Input", "Baseline", "Candidate"], [(i + (" (critical)" if cases[i].critical else ""), cases[i].input, first(baseline, i), first(candidate, i)) for i in ids])
    parts = [f'<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Evaluation: {escape(TITLES[result["decision"]])}</title><style>{STYLE}</style>',
             f'<h1 class="{result["decision"]}">{TITLES[result["decision"]]}</h1>', *(f"<p>{escape(r)}</p>" for r in result["reasons"]), interval_svg(low, high, result["change"], margin),
             table(["", "Target", "Passed", "Pass rate"], [("Baseline", target_name(baseline), f"{result['baseline_passed']}/{n}", f"{result['baseline_passed'] / n:.1%}"),
                                                           ("Candidate", target_name(candidate), f"{result['candidate_passed']}/{n}", f"{result['candidate_passed'] / n:.1%}")], (2, 3))]
    if result["lost"]:
        parts += [f"<h2>{len(result['lost'])} cases got worse</h2>", answers(result["lost"])]
    if result["gained"]:
        parts += [f"<h2>{len(result['gained'])} cases got better</h2>", answers(result["gained"])]
    if len(result["groups"]) > 1:
        rows = sorted(result["groups"].items(), key=lambda g: g[1]["candidate"] / g[1]["cases"] - g[1]["baseline"] / g[1]["cases"])
        parts += ["<h2>By group</h2><p>Small groups move a lot by chance. Use this to find what to read, not to decide.</p>",
                  table(["Group", "Cases", "Baseline", "Candidate"], [(g, v["cases"], f"{v['baseline'] / v['cases']:.0%}", f"{v['candidate'] / v['cases']:.0%}") for g, v in rows], (1, 2, 3))]
    return "\n".join(parts) + "</html>\n"
