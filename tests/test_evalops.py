import contextlib
import io
import json
import random
import tempfile
import unittest
from pathlib import Path

from evalops.__main__ import main
from evalops.gate import GateError, Policy, compare, decide
from evalops.report import html, markdown
from evalops.run import Chat, TargetError, collect
from evalops.simulate import measure
from evalops.stats import cases_needed, kappa, paired_interval, z_value
from evalops.suite import CHECKS, Case, Suite, SuiteError, load, score


def suite(n=200, critical=()):
    return Suite(tuple(Case(f"c{i}", f"question {i}", (("equals", "yes"),), i in critical, "odd" if i % 2 else "even") for i in range(n)), "sha")


def run(s, wrong=(), **extra):
    return collect(s, type("T", (), {"__call__": lambda self, text, sample: "no" if int(text.split()[1]) in wrong else "yes", "describe": lambda self: {"model": "m"}})()) | extra


class StatisticsTests(unittest.TestCase):
    def test_interval_matches_the_closed_form_when_nothing_differs(self):
        z = z_value(0.975)
        low, high = paired_interval(0, 0, 50, 0.975)
        self.assertAlmostEqual(high, z * z / (50 + z * z), 6)
        self.assertAlmostEqual(low, -high, 6)

    def test_interval_is_symmetric_and_contains_the_estimate(self):
        for gained, lost, n in ((1, 11, 100), (0, 5, 40), (30, 2, 60), (0, 10, 10)):
            low, high = paired_interval(gained, lost, n)
            self.assertTrue(-1 <= low <= (gained - lost) / n <= high <= 1)
            other = paired_interval(lost, gained, n)
            self.assertAlmostEqual(low, -other[1], 6)

    def test_interval_is_wrong_about_as_often_as_it_says(self):
        rng, missed = random.Random(1), 0
        for _ in range(3000):
            draws = [rng.random() for _ in range(80)]
            low, _ = paired_interval(sum(d < 0.05 for d in draws), sum(0.05 <= d < 0.2 for d in draws), 80)
            missed += low > -0.1
        self.assertTrue(0.03 < missed / 3000 < 0.07, missed / 3000)

    def test_case_planning_agrees_with_simulation(self):
        n = cases_needed(0.05, 0.10)
        self.assertAlmostEqual(measure(n, 0, rounds=1500)["passed"], 0.9, delta=0.04)

    def test_kappa(self):
        self.assertEqual(kappa([(True, True), (False, False)]), 1)
        self.assertEqual(kappa([(True, True), (True, False), (False, True), (False, False)]), 0)
        self.assertIsNone(kappa([(True, True)]))


class CheckTests(unittest.TestCase):
    def test_checks(self):
        for name, answer, want, result in (
                ("equals", " Weather. ", "weather", True), ("equals", "weather now", "weather", False), ("contains", "Hoàn TIỀN trong 7 ngày", ["hoàn tiền", "7"], True),
                ("not_contains", "xin lỗi", "mật khẩu", True), ("json_equals", '```json\n{"b":1,"a":true}\n```', {"a": True, "b": 1}, True), ("json_equals", '{"a":1}', {"a": True}, False),
                ("json_equals", "not json", {}, False), ("number", "Tổng là 1.250.000 đồng", 1250000, True), ("number", "2,5 kg", 2.5, True), ("number", "3 hoặc 4", 3, False), ("max_characters", "abc", 2, False)):
            with self.subTest(name=name, answer=answer):
                self.assertEqual(CHECKS[name](answer, want), result)
        self.assertEqual(score(Case("a", "", (("equals", "x"),)), None), ["no_answer"])

    def test_bad_suites_are_refused(self):
        good = '{"id":"a","input":"x","checks":{"equals":"y"}}'
        for text in ("", good + "\n" + good, good.replace("equals", "equal"), good.replace('"y"}', '"y"},"critcal":true'), '{"id":"a","input":"x","checks":{}}', "{", good.replace('"equals":"y"', '"regex":"("')):
            with tempfile.TemporaryDirectory() as folder, self.subTest(text):
                path = Path(folder) / "s.jsonl"
                path.write_text(text)
                with self.assertRaises(SuiteError):
                    load(path)


class RunTests(unittest.TestCase):
    def test_majority_of_samples_decides(self):
        s = Suite((Case("a", "q", (("equals", "yes"),)),), "sha")

        class Flaky:
            def __call__(self, text, sample):
                return "yes" if sample < 2 else "no"

            def describe(self):
                return {}
        self.assertTrue(collect(s, Flaky(), 3)["results"]["a"]["passed"])
        self.assertFalse(collect(s, Flaky(), 4)["results"]["a"]["passed"])

    def test_broken_connection_is_an_error_and_not_a_regression(self):
        def down(request, timeout):
            raise OSError
        with self.assertRaisesRegex(TargetError, "would not measure quality"):
            collect(suite(5), Chat("m", "http://x", "SECRET", "p", retries=0, opener=down))

    def test_prompt_and_settings_are_recorded_but_the_key_is_not(self):
        chat = Chat("m", "http://x", "SECRET", "Classify.", opener=lambda *a, **k: io.BytesIO(json.dumps({"choices": [{"message": {"content": "yes"}}]}).encode()))
        record = collect(suite(2), chat)
        self.assertEqual(record["target"]["prompt"], "Classify.")
        self.assertNotIn("SECRET", json.dumps(record))


class GateTests(unittest.TestCase):
    def test_three_outcomes(self):
        self.assertEqual(decide(0, 0, 200, Policy()), "passed")
        self.assertEqual(decide(2, 30, 200, Policy()), "blocked")
        self.assertEqual(decide(0, 0, 20, Policy()), "unclear")

    def test_one_critical_case_blocks_even_when_the_rate_is_fine(self):
        s = suite(critical={7})
        result = compare(s, run(s), run(s, {7}), Policy())
        self.assertEqual((result["decision"], result["critical_lost"]), ("blocked", ["c7"]))
        self.assertEqual(compare(s, run(s), run(s, {8}), Policy())["decision"], "passed")

    def test_allow_unclear_never_lets_a_regression_through(self):
        s = suite(40)
        self.assertEqual(compare(s, run(s), run(s, {1, 2}), Policy(allow_unclear=True))["decision"], "passed")
        self.assertEqual(compare(s, run(s), run(s, set(range(12))), Policy(allow_unclear=True))["decision"], "blocked")

    def test_runs_from_another_suite_version_are_refused(self):
        s = suite(5)
        with self.assertRaises(GateError):
            compare(s, run(s, suite_sha256="old"), run(s), Policy())
        with self.assertRaises(GateError):
            compare(s, run(suite(4)), run(s), Policy())

    def test_fixed_threshold_misses_regressions_that_the_gate_does_not_pass(self):
        r = measure(100, 0.08, rounds=1000)
        self.assertGreater(1 - r["fixed_blocked"], 0.2)
        self.assertLess(r["passed"], 0.03)


class OutputTests(unittest.TestCase):
    def test_reports_escape_model_output(self):
        s = suite(3)
        bad = run(s, {0, 1})
        bad["results"]["c0"]["samples"][0]["answer"] = "<script>alert(1)</script> | x\ny"
        result = compare(s, run(s), bad, Policy())
        page = html(result, run(s), bad, s, 0.05)
        self.assertNotIn("<script>", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("\\| x y", markdown(result, run(s), bad, s))

    def test_command_line_exit_codes(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            mine = str(Path(folder) / "run.json")
            common = ["--suite", "suites/support.jsonl"]
            self.assertEqual(main(["run", *common, "--function", "examples.support_bot:classify", "--out", mine]), 0)
            gate = ["gate", *common, "--baseline", "baselines/support.json", "--candidate", mine]
            self.assertEqual(main(gate), 1)  # six cases cannot rule out a 5 point drop
            self.assertEqual(main([*gate, "--allow-unclear", "--html", str(Path(folder) / "r.html")]), 0)
            data = json.loads(Path(mine).read_text())
            data["results"]["account-02"]["passed"] = False
            Path(mine).write_text(json.dumps(data))
            self.assertEqual(main([*gate, "--allow-unclear"]), 1)
            self.assertEqual(main(["gate", "--suite", "missing", "--baseline", mine, "--candidate", mine]), 2)
            labels = Path(folder) / "l.jsonl"
            labels.write_text("".join(json.dumps({"human": i % 2 == 0, "judge": i % 2 == 0}) + "\n" for i in range(40)))
            self.assertEqual(main(["judge", "--labels", str(labels)]), 0)
            labels.write_text("".join(json.dumps({"human": i % 2 == 0, "judge": i % 3 == 0}) + "\n" for i in range(40)))
            self.assertEqual(main(["judge", "--labels", str(labels)]), 1)
        self.assertIn("Critical cases now fail: account-02", out.getvalue())


if __name__ == "__main__":
    unittest.main()
