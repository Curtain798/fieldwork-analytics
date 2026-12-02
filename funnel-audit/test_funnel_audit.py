import csv
import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from funnel_audit import FILES, build_bundle


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.output = self.root / "out"
        self.example = Path(__file__).with_name("examples") / "funnel.csv"

    def source(self, records):
        path = self.root / "input.csv"
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["row_id", "period", "segment", "visitors", "conversions"])
            writer.writerows(records)
        return path

    def audit(self, file):
        return build_bundle(file, "before", "after", self.output)

    def test_reversal_matches_hand_calculation_and_sql(self):
        evidence = self.audit(self.example)
        self.assertEqual(evidence["periods"]["baseline"]["rate"], .45)
        self.assertEqual(evidence["periods"]["comparison"]["rate"], .21)
        self.assertAlmostEqual(evidence["effects"]["within_pp"], 16 / 3)
        self.assertAlmostEqual(evidence["effects"]["mix_pp"], -88 / 3)
        self.assertEqual(evidence["effects"]["change_pp"], -24)
        self.assertTrue(evidence["checks"]["strict_simpson_reversal"])
        self.assertEqual(evidence["source"]["sha256"], hashlib.sha256(self.example.read_bytes()).hexdigest())
        self.assertEqual({p.name for p in self.output.iterdir()}, FILES)
        db = sqlite3.connect(self.output / "audit.sqlite")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        sql = (self.output / "recheck.sql").read_text(encoding="utf-8")
        rows = db.execute(sql).fetchall()
        self.assertEqual([row["base_rows"] for row in rows], [1, 2])
        self.assertAlmostEqual(sum(row["change_pp"] for row in rows), -24)
        self.assertEqual([row[0] for row in db.execute("SELECT row_id FROM observations WHERE segment='New' ORDER BY row_id")],
                         ["a02", "a03", "b03"])

    def test_entry_exit_no_fabricated_rate(self):
        evidence = self.audit(self.source([
            ("1", "before", "steady", 40, 20), ("2", "after", "steady", 40, 30),
            ("3", "before", "exiting", 60, 30), ("4", "after", "exiting", 0, 0),
            ("5", "after", "entering", 60, 6), ("6", "before", "inactive", 0, 0),
        ]))
        self.assertEqual(evidence["effects"], {"within_pp": 10, "mix_pp": 0, "entry_exit_pp": -24, "change_pp": -14})
        rows = {r["segment"]: r for r in evidence["segments"]}
        self.assertEqual(rows["entering"]["entry_exit_pp"], 6)
        self.assertEqual(rows["exiting"]["entry_exit_pp"], -30)
        self.assertIsNone(rows["entering"]["base_rate"])
        self.assertIsNone(rows["exiting"]["comp_rate"])
        self.assertEqual(rows["entering"]["base_rows"], 0)
        self.assertEqual(rows["exiting"]["comp_rows"], 1)
        self.assertEqual(rows["inactive"]["status"], "inactive")
        self.assertFalse(evidence["checks"]["strict_simpson_reversal"])

    def test_reverse_periods_negates_contributions(self):
        forward = self.audit(self.example)
        reverse = build_bundle(self.example, "after", "before", self.output)
        for key, value in forward["effects"].items():
            self.assertEqual(reverse["effects"][key], -value)
        self.assertEqual(json.loads((self.output / "evidence.json").read_text(encoding="utf-8")), reverse)

    def test_missing_period_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "has no input records"):
            self.audit(self.source([("a", "before", "A", 10, 1)]))
        self.assertFalse(self.output.exists())

    def test_zero_period_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "zero total visitors"):
            self.audit(self.source([("a", "before", "A", 0, 0), ("b", "after", "A", 1, 1)]))

    def test_duplicate_ids_rejected_previous_output_intact(self):
        self.audit(self.example)
        report = (self.output / "evidence.json").read_bytes()
        with self.assertRaisesRegex(ValueError, "duplicate row_id"):
            self.audit(self.source([("a", "before", "A", 10, 1), ("a", "before", "A", 10, 1)]))
        self.assertEqual((self.output / "evidence.json").read_bytes(), report)

    def test_invalid_counts(self):
        for n, c in ((0, 1), (-1, 0), (1.5, 1), (2, "NA"), (2**63, 0)):
            with self.subTest(n=n, c=c), self.assertRaises(ValueError):
                self.audit(self.source([("a", "before", "A", n, c)]))

    def test_html_escapes_labels_and_ignores_unselected_period(self):
        evidence = self.audit(self.source([
            ("a", "before", "<tag>", 10, 2), ("b", "after", "<tag>", 10, 2),
            ("c", "extra", "ignored", 1000, 1000),
        ]))
        html = (self.output / "report.html").read_text(encoding="utf-8")
        self.assertIn("&lt;tag&gt;", html)
        self.assertNotIn("<tag>", html)
        self.assertEqual(evidence["source"]["input_rows"], 3)
        self.assertEqual(evidence["effects"]["change_pp"], 0)
        self.assertFalse(evidence["checks"]["strict_simpson_reversal"])

    def test_unrelated_output_preserved(self):
        self.output.mkdir()
        memo = self.output / "memo.txt"
        memo.write_text("keep", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "empty output directory"):
            self.audit(self.example)
        self.assertEqual(memo.read_text(encoding="utf-8"), "keep")


if __name__ == "__main__":
    unittest.main()
