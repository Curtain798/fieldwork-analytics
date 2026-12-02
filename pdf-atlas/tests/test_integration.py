"""Run the public CLI on real text, encrypted, empty and scanned PDFs."""

import csv
import io
import json
from html.parser import HTMLParser
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import pypdfium2
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "quarterly-brief.pdf"


class Anchors(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.targets = set()

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if "id" in attributes:
            self.ids.add(attributes["id"])
        if tag == "a" and attributes.get("href", "").startswith("#"):
            self.targets.add(attributes["href"][1:])


def mixed_pdf(path, include_hybrid=False):
    """Create native and image-only pages, optionally adding one hybrid page."""
    source = io.BytesIO()
    intermediate = Canvas(source, pagesize=(480, 180), invariant=1)
    intermediate.setFont("Helvetica", 23)
    intermediate.drawString(25, 100, "Warehouse stock reached 420 units.")
    intermediate.showPage()
    intermediate.save()
    with pypdfium2.PdfDocument(source.getvalue()) as document:
        page = document[0]
        try:
            bitmap = page.render(scale=2.8)
            try:
                # Copy before releasing PDFium's backing buffer.
                scan = bitmap.to_pil().convert("RGB").copy()
            finally:
                bitmap.close()
        finally:
            page.close()
    pdf = Canvas(str(path), pagesize=(480, 180), invariant=1)
    pdf.drawString(25, 100, "Inventory review and warehouse notes.")
    pdf.showPage()
    pdf.drawImage(ImageReader(scan), 0, 0, width=480, height=180)
    pdf.showPage()
    if include_hybrid:
        pdf.setFont("Helvetica-Bold", 18)
        pdf.drawString(25, 145, "Operations appendix")
        pdf.drawImage(ImageReader(scan), 0, 0, width=460, height=125)
        pdf.showPage()
    pdf.save()


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.work = Path(directory.name)

    def run_cli(self, path, *options):
        target = self.work / "result"
        process = subprocess.run(
            [sys.executable, "-m", "pdfatlas", str(path), "--out", str(target), *options],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120,
        )
        self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
        return json.loads((target / "evidence.json").read_text(encoding="utf-8")), target

    def test_bilingual_demo_reconstructs_numbers_and_explains_logic(self):
        report, folder = self.run_cli(EXAMPLE, "--ocr", "off")
        self.assertEqual(report["page_count"], 2)
        charts = report["charts"]
        expected = ([120000, 150000, 132000], [2000, 2400, 2100], [4, 3])
        for series in expected:
            self.assertTrue(any([point["value"] for point in chart["points"]] == series
                                for chart in charts), (series, charts))
        for chart in charts:
            self.assertFalse({7, 18}.issubset({p["value"] for p in chart["points"]}))
        supporting_ids = {line["id"] for page in report["pages"] for line in page["lines"]}
        for page in report["pages"]:
            for table in page["tables"]:
                for row_index, row in enumerate(table["rows"], start=1):
                    for col_index in range(1, len(row) + 1):
                        supporting_ids.add(f"{table['id']}-r{row_index}-c{col_index}")
        links = Anchors()
        links.feed((folder / "report.html").read_text(encoding="utf-8"))
        self.assertTrue(links.targets <= links.ids, links.targets - links.ids)
        for chart in charts:
            for point in chart["points"]:
                self.assertIn(point["source_id"], supporting_ids)
                self.assertIn(point["source_id"], links.ids)
        causes = [relation for relation in report["relations"] if relation["kind"] == "cause"]
        self.assertTrue(any("freight" in relation["quote"].lower() for relation in causes))
        self.assertTrue(any("运费" in relation["quote"] for relation in causes))
        self.assertTrue(any("Q2 2025" in relation["quote"] and "revenue" in relation["quote"]
                            for relation in causes))
        for relation in report["relations"]:
            self.assertTrue(relation["source_ids"])
            self.assertTrue(set(relation["source_ids"]) <= supporting_ids)
        self.assertEqual(len(report["connections"]), 1)
        connection = report["connections"][0]
        self.assertEqual((connection["metric"], connection["unit"]), ("Revenue", "USD"))
        self.assertEqual((connection["previous_value"], connection["point_value"]), (120000, 150000))
        self.assertEqual((connection["previous_source_id"], connection["point_source_id"]),
                         ("p1-t1-r2-c2", "p1-t1-r3-c2"))
        claim = next(r for r in causes if r["id"] == connection["relation_id"])
        self.assertIn("Because demand recovered in Q2 2025, revenue increased.", claim["quote"])
        self.assertEqual(claim["source_ids"], connection["relation_source_ids"])
        with (folder / "numbers.csv").open(encoding="utf-8-sig", newline="") as stream:
            self.assertEqual(len(list(csv.DictReader(stream))), len(report["facts"]))

    def test_page_limit_is_disclosed(self):
        report, _ = self.run_cli(EXAMPLE, "--max-pages", "1", "--ocr", "off")
        self.assertEqual(report["page_count"], 2)
        self.assertEqual([p["number"] for p in report["pages"]], [1])
        self.assertTrue(report["warnings"])

    def test_empty_document_has_no_charts(self):
        path = self.work / "empty.pdf"
        pdf = Canvas(str(path))
        pdf.showPage()
        pdf.save()
        report, _ = self.run_cli(path, "--ocr", "off")
        self.assertEqual(report["charts"], [])
        self.assertEqual(report["relations"], [])

    def test_encryption_requires_the_right_password(self):
        from pdfatlas.reader import read_pdf

        path = self.work / "protected.pdf"
        pdf = Canvas(str(path), encrypt="demo-only")
        pdf.drawString(30, 500, "Operations volume reached 220 units.")
        pdf.showPage()
        pdf.save()
        unlocked = read_pdf(path, password="demo-only", ocr="off")
        self.assertIn("220", " ".join(line["text"] for line in unlocked["pages"][0]["lines"]))
        failed = subprocess.run(
            [sys.executable, "-m", "pdfatlas", str(path), "--out", str(self.work / "locked"),
             "--ocr", "off"], cwd=ROOT, capture_output=True, timeout=30,
        )
        self.assertNotEqual(failed.returncode, 0)
        self.assertFalse((self.work / "locked/report.html").exists())

    def test_scanned_page_is_reported_when_ocr_is_off(self):
        path = self.work / "mixed.pdf"
        mixed_pdf(path)
        report, _ = self.run_cli(path, "--ocr", "off")
        self.assertEqual([page["method"] for page in report["pages"]], ["text", "unreadable"])
        self.assertTrue(report["pages"][1]["warnings"])
        self.assertEqual(report["pages"][1]["lines"], [])

    @unittest.skipUnless(shutil.which("tesseract"), "requires local Tesseract with English language data")
    def test_real_ocr_recovers_number_and_page(self):
        path = self.work / "mixed.pdf"
        mixed_pdf(path, include_hybrid=True)
        report, _ = self.run_cli(path, "--ocr", "auto", "--ocr-lang", "eng")
        self.assertEqual([page["method"] for page in report["pages"]], ["text", "ocr", "mixed"])
        for page_number in (2, 3):
            self.assertTrue(any(fact["value"] == 420 and fact["page"] == page_number
                                for fact in report["facts"]), report["facts"])
        titles = [line for line in report["pages"][2]["lines"]
                  if "operations appendix" in line["text"].lower()]
        self.assertEqual(len(titles), 1)


if __name__ == "__main__":
    unittest.main()
