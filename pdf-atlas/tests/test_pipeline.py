import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pdfatlas.output import write_bundle
from pdfatlas.pipeline import _review, numbers_csv


class PublicationChecks(unittest.TestCase):
    def test_point_value_must_agree_with_the_cited_numeric_record(self):
        lines = [{"id": "p1-l1"}, {"id": "p1-l2"}]
        pages = [{"number": 1, "lines": lines, "tables": []}]
        facts = [{"id": "f1", "source_id": "p1-l1", "page": 1, "value": 8, "unit": "%"},
                 {"id": "f2", "source_id": "p1-l2", "page": 1, "value": 9, "unit": "%"}]
        points = [{"fact_id": f["id"], "source_id": f["source_id"], "page": 1, "value": f["value"]} for f in facts]
        chart = {"title": "Rate", "unit": "%", "points": points}
        candidates = {"facts": facts, "charts": [chart]}
        self.assertEqual(_review(pages, candidates, [])[1], [chart])
        points[0]["value"] = 80
        self.assertEqual(_review(pages, candidates, [])[1], [])
        points[0]["value"] = 8
        points[0]["unit_source_id"] = "p1-missing"
        self.assertEqual(_review(pages, candidates, [])[1], [])

    def test_csv_exports_numeric_value_and_neutralizes_text_formulas(self):
        data = {"facts": [{"raw": "-2", "value": -2, "quote": "=SUM(A1:A4)"}]}
        row = next(csv.DictReader(io.StringIO(numbers_csv(data))))
        self.assertEqual(row["value"], "-2")
        self.assertEqual(row["quote"], "'=SUM(A1:A4)")

    def test_previous_bundle_survives_failed_render_and_unrelated_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "report"
            data = {"schema_version": "pdf-atlas/1", "facts": [], "title": "first"}
            with patch("pdfatlas.output.render_report", return_value="<h1>First</h1>"):
                write_bundle(data, path)
            with patch("pdfatlas.output.render_report", side_effect=ValueError("format")):
                with self.assertRaises(ValueError):
                    write_bundle(dict(data, title="second"), path)
            self.assertEqual(json.loads((path / "evidence.json").read_text(encoding="utf-8"))["title"], "first")
            (path / "notes.txt").write_text("user notes", encoding="utf-8")
            with self.assertRaises(ValueError):
                write_bundle(data, path)
            self.assertEqual((path / "notes.txt").read_text(encoding="utf-8"), "user notes")


if __name__ == "__main__":
    unittest.main()
