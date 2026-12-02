import csv
import io
import itertools
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from report import render_report
from seat_risk import INPUT_FIELDS, Scenario, evaluate, publish_results, read_scenarios


HERE = Path(__file__).resolve().parent


def enumerate_outcomes(n, capacity, p):
    risk = bumped = empty = 0.0
    for outcomes in itertools.product([0, 1], repeat=n):
        count = sum(outcomes)
        probability = p ** count * (1 - p) ** (n - count)
        risk += probability * (count > capacity)
        bumped += probability * max(0, count - capacity)
        empty += probability * max(0, capacity - count)
    return risk, bumped, empty


class ModelTests(unittest.TestCase):
    def test_matches_all_outcomes(self):
        for p in [0.0, 0.13, 0.5, 0.91, 1.0]:
            scenario = Scenario("sample", 3, p, 100, 370)
            for candidate in evaluate(scenario, 0.2, 5):
                with self.subTest(p=p, cap=candidate.bookings):
                    risk, bumped, empty = enumerate_outcomes(candidate.bookings, 3, p)
                    self.assertAlmostEqual(candidate.risk, risk, places=12)
                    self.assertAlmostEqual(candidate.expected_bumped, bumped, places=12)
                    self.assertAlmostEqual(candidate.expected_empty, empty, places=12)
                    self.assertAlmostEqual(candidate.contribution, 100 * candidate.bookings - 370 * bumped)

    def test_inclusive_limit_and_zero_limit(self):
        scenario = Scenario("tiny", 1, 0.5, 100, 0)
        self.assertEqual([x.extra for x in evaluate(scenario, 0.25, 5) if x.selected], [1])
        self.assertEqual([x.extra for x in evaluate(scenario, 0, 5) if x.feasible], [0])
        tiny = Scenario("underflow", 2000, 0.1, 1, 0)
        self.assertFalse(evaluate(tiny, 0, 1)[1].feasible)

    def test_underflowed_initial_mass_recovers(self):
        # 0.5 ** 1199 underflows. At n=2399 and p=.5 the central split is .5.
        scenario = Scenario("large", 1199, 0.5, 1, 0)
        candidate = evaluate(scenario, 1, 1200)[-1]
        self.assertAlmostEqual(candidate.risk, 0.5, places=10)

    def test_maximizes_economics_among_feasible_candidates(self):
        scenario = Scenario("penalty", 1, 0.5, 1, 5)
        rows = evaluate(scenario, 1, 6)
        # The first extra booking earns 1 and costs 5 * .25 in expectation.
        self.assertEqual([c.extra for c in rows if c.selected], [0])
        self.assertTrue(all(c.feasible for c in rows))

    def test_ties_and_empty_search_range(self):
        scenario = Scenario("tie", 20, 0, 0, 7)
        self.assertEqual([c.extra for c in evaluate(scenario, 0, 2) if c.selected], [0])
        self.assertTrue(evaluate(scenario, 0, 0)[0].selected)


class InputOutputTests(unittest.TestCase):
    def test_failed_swap_restores_both_prior_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "output"
            publish_results(output, {}, "old report")
            prior_csv = (output / "candidates.csv").read_bytes()
            original_rename = Path.rename

            def interrupt_install(source, destination):
                if source.name == "new" and destination == output:
                    raise OSError("simulated interruption")
                return original_rename(source, destination)

            with patch.object(Path, "rename", interrupt_install), self.assertRaises(OSError):
                publish_results(output, {}, "new report")
            self.assertEqual((output / "report.html").read_text(), "old report")
            self.assertEqual((output / "candidates.csv").read_bytes(), prior_csv)
            publish_results(output, {}, "new report")
            self.assertEqual((output / "report.html").read_text(), "new report")

    def test_hard_stop_recovery_and_unrelated_file_preservation(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            output = directory / "output"
            publish_results(output, {}, "old report")
            journal = directory / ".output.seat-risk-transaction"
            journal.mkdir()
            (journal / "format").write_bytes(b"seat-risk-v1")
            output.rename(journal / "previous")
            with patch("seat_risk.write_results", side_effect=OSError("full disk")):
                with self.assertRaises(OSError):
                    publish_results(output, {}, "new report")
            self.assertEqual((output / "report.html").read_text(), "old report")
            (output / "notes.txt").write_text("keep me")
            with self.assertRaises(ValueError):
                publish_results(output, {}, "new report")
            self.assertEqual((output / "notes.txt").read_text(), "keep me")
            self.assertEqual((output / "report.html").read_text(), "old report")

    def test_duplicate_names_and_nonfinite_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "input.csv"
            header = ",".join(INPUT_FIELDS) + "\n"
            for contents in ["name,1,0.8,5,20\nname,1,0.8,5,20\n",
                             "name,1,nan,5,20\n", "name,1,0.8,inf,20\n",
                             "name,0,0.8,5,20\n", "name,1,0.8,5\n",
                             "name,1,0.8,5,-12\n"]:
                with self.subTest(contents=contents):
                    src.write_text(header + contents, encoding="utf-8")
                    with self.assertRaises(ValueError):
                        read_scenarios(src)

    def test_cli_report_and_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            command = [sys.executable, str(HERE / "seat_risk.py"), str(HERE / "examples/scenarios.csv"),
                       "--out", tmp, "--max-extra", "8", "--risk-limit", "0.01"]
            done = subprocess.run(command, capture_output=True, text=True, check=True)
            self.assertIn("36 candidate(s)", done.stdout)
            path = Path(tmp) / "candidates.csv"
            rows = list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8"))))
            self.assertEqual(len(rows), 36)
            chosen = [r for r in rows if r["selected"] == "True"]
            self.assertEqual(len(chosen), 4)
            self.assertTrue(all(float(r["risk"]) <= .01 for r in chosen))
            self.assertIn("Leisure service", (Path(tmp) / "report.html").read_text(encoding="utf-8"))

    def test_html_escapes_scenario_names(self):
        scenario = Scenario("A <img src=x> & B", 1, 0.5, 1, 5)
        source = render_report([scenario], {scenario.name: evaluate(scenario, 0.1, 2)}, 0.1, 2)
        self.assertNotIn("<img src=x>", source)
        self.assertIn("&lt;img src=x&gt;", source)


if __name__ == "__main__":
    unittest.main()
