"""Real PDF fixtures and a TSV stub isolate the optional system OCR engine."""

from io import BytesIO
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from reportlab.lib.pdfencrypt import StandardEncryption
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from pdfatlas.reader import read_pdf


class ReaderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "fixture.pdf"

    def canvas(self, **options):
        return Canvas(str(self.path), pagesize=(360, 480), **options)

    def table_pdf(self, ruled):
        c = self.canvas()
        rows = [("Quarter", "Revenue (USD)", "Orders"),
                ("Q1", "1200", "14"), ("Q2", "1400", "18")]
        for i, row in enumerate(rows):
            for x, text in zip((25, 124, 244), row):
                c.drawString(x, 398 - 28 * i, text)
        if ruled:
            for x in (20, 120, 240, 333):
                c.line(x, 330, x, 414)
            for y in (330, 358, 386, 414):
                c.line(20, y, 333, y)
        c.save()

    def test_native_ruled_and_borderless_table_evidence(self):
        for ruled in (False, True):
            with self.subTest(ruled=ruled):
                self.table_pdf(ruled)
                page = read_pdf(self.path, ocr="off")["pages"][0]
                self.assertEqual(page["method"], "text")
                self.assertEqual(len(page["tables"]), 1)
                table = page["tables"][0]
                self.assertEqual(table["rows"][1], ["Q1", "1200", "14"])
                self.assertEqual(table["kind"], "ruled" if ruled else "aligned")
                self.assertTrue(all(ln.get("table_id") == table["id"] for ln in page["lines"]))
                self.assertEqual(len(table["cell_bboxes"][1][1]), 4)
                json.dumps(page, allow_nan=False)

    def test_two_columns_do_not_form_false_sentences_or_tables(self):
        c = self.canvas()
        for i in range(3):
            c.drawString(20, 430 - i * 20, f"Source left {i}.")
            c.drawString(210, 430 - i * 20, f"Source right {i}.")
        c.save()
        page = read_pdf(self.path, ocr="off")["pages"][0]
        self.assertEqual(page["tables"], [])
        self.assertEqual([ln["text"] for ln in page["lines"]],
                         [f"Source {side} {i}." for side in ("left", "right") for i in range(3)])
        self.assertEqual(len({ln["id"] for ln in page["lines"]}), 6)

    def test_encryption_and_wrong_password(self):
        c = self.canvas(encrypt=StandardEncryption("bilingual"))
        c.drawString(20, 430, "Verified with password")
        c.save()
        for wrong in (None, "incorrect"):
            with self.assertRaisesRegex(ValueError, "password"):
                read_pdf(self.path, password=wrong)
        self.assertEqual(read_pdf(self.path, password="bilingual")["pages"][0]["lines"][0]["text"],
                         "Verified with password")

    def test_limit_and_unreadable_page_are_explained(self):
        c = self.canvas()
        c.showPage()
        c.drawString(25, 450, "Second page")
        c.save()
        doc = read_pdf(self.path, ocr="off", max_pages=1)
        self.assertEqual(doc["page_count"], 2)
        self.assertEqual(len(doc["pages"]), 1)
        self.assertIn("omitted", " ".join(doc["warnings"]))
        self.assertEqual(doc["pages"][0]["method"], "unreadable")
        self.assertTrue(doc["pages"][0]["warnings"])

    def test_malformed_pdf_and_invalid_options(self):
        self.path.write_bytes(b"ordinary text")
        with self.assertRaisesRegex(ValueError, "parsed"):
            read_pdf(self.path)
        for options in ({"max_pages": 0}, {"ocr": "unsupported"}, {"ocr_lang": "-bad"}):
            with self.assertRaises(ValueError):
                read_pdf(self.path, **options)

    def test_bad_page_preserves_later_pages(self):
        c = self.canvas()
        c.drawString(20, 430, "First page")
        c.showPage()
        c.drawString(20, 430, "Second page")
        c.save()
        from pdfatlas.reader import _read_page

        def fail_first(page, *args):
            if page.page_number == 1:
                raise ValueError("unreadable content stream")
            return _read_page(page, *args)

        with patch("pdfatlas.reader._read_page", side_effect=fail_first):
            pages = read_pdf(self.path, ocr="off")["pages"]
        self.assertEqual([p["method"] for p in pages], ["unreadable", "text"])
        self.assertTrue(pages[0]["warnings"])
        self.assertEqual(pages[1]["lines"][0]["text"], "Second page")

    def image_pdf(self, title=True):
        c = self.canvas()
        if title:
            c.drawString(20, 430, "Original")
        image = Image.new("RGB", (90, 60), "white")
        c.drawImage(ImageReader(image), 20, 100, width=300, height=200)
        c.save()

    def test_unavailable_ocr_and_missing_language(self):
        self.image_pdf(title=False)
        with patch("pdfatlas.reader.shutil.which", return_value=None):
            page = read_pdf(self.path)["pages"][0]
        self.assertIn("OCR unavailable", " ".join(page["warnings"]))
        with patch("pdfatlas.reader.shutil.which", return_value="tesseract"), patch(
                "pdfatlas.reader.run_tesseract", return_value=subprocess.CompletedProcess([], 1, b"", b"")):
            page = read_pdf(self.path, ocr_lang="chi_sim+eng")["pages"][0]
        self.assertIn("chi_sim+eng", " ".join(page["warnings"]))

    def test_mixed_page_deduplication_coordinates_and_confidence(self):
        self.image_pdf()

        def tsv_stub(command, **options):
            with Image.open(BytesIO(options["input"])) as im:
                scale = im.width / 360
            header = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"
            data = [header]
            for n, (x, y, width, confidence, word) in enumerate([
                    (21, 41, 32, 97, "Original"), (20, 190, 30, 60, "1200")], 1):
                data.append("\t".join(map(str, [5, 1, n, 1, 1, 1, round(x*scale), round(y*scale),
                                                round(width*scale), round(8*scale), confidence, word])))
            return subprocess.CompletedProcess(command, 0, "\n".join(data).encode(), b"")

        with patch("pdfatlas.reader.shutil.which", return_value="tesseract"), patch(
                "pdfatlas.reader.run_tesseract", side_effect=tsv_stub):
            page = read_pdf(self.path)["pages"][0]
        self.assertEqual(page["method"], "mixed")
        self.assertEqual([ln["text"] for ln in page["lines"]], ["Original", "1200"])
        self.assertEqual(page["lines"][1]["confidence"], 60)
        self.assertAlmostEqual(page["lines"][1]["bbox"][1], 190, delta=0.5)
        self.assertIn("Low-confidence", " ".join(page["warnings"]))

    def scanned_table(self, changed=None, y_positions=None):
        self.image_pdf(title=False)
        grid = [("Period", "Revenue (USD)"), ("2023", "120"), ("2024", "150"), ("2025", "160")]
        y_positions = y_positions or (200, 215, 230, 245)

        def tsv(command, **options):
            with Image.open(BytesIO(options["input"])) as im:
                scale = im.width / 360
            lines = ["level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"]
            for r, row in enumerate(grid):
                for c, original in enumerate(row):
                    token, conf = (changed or {}).get((r, c), (original, 96))
                    if token is None:
                        continue
                    box = (28 if c == 0 else 150, y_positions[r], len(token) * 4, 8)
                    fields = [5, 1, 1, 1, r+1, c+1, *(round(v * scale) for v in box), conf, token]
                    lines.append("\t".join(map(str, fields)))
            return subprocess.CompletedProcess(command, 0, "\n".join(lines).encode(), b"")

        with patch("pdfatlas.reader.shutil.which", return_value="tesseract"), patch(
                "pdfatlas.reader.run_tesseract", side_effect=tsv):
            return read_pdf(self.path)["pages"][0]

    def test_high_confidence_scan_table_citations_and_chart(self):
        from pdfatlas.numbers import analyze_numbers
        p = self.scanned_table()
        table, = p["tables"]
        self.assertEqual((table["source"], table["method"], table["confidence"]), ("ocr", "ocr", 96))
        self.assertEqual(len(table["cell_bboxes"]), 4)
        self.assertTrue(all(ln.get("table_id") == table["id"] for ln in p["lines"]))
        result = analyze_numbers([p])
        chart, = result["charts"]
        self.assertEqual([point["value"] for point in chart["points"]], [120, 150, 160])
        self.assertTrue(all(point["source_id"].startswith(table["id"] + "-r") for point in chart["points"]))
        self.assertFalse(any(f["source_id"].startswith("p1-l") for f in result["facts"]))

    def test_uncertain_or_broken_scan_table_stays_as_text(self):
        from pdfatlas.numbers import analyze_numbers
        variants = [
            ({(0, 1): ("Revenue (USD)", 81)}, None),
            ({(2, 1): ("150", 73)}, None),
            ({(3, 1): ("I6O", 59)}, None),
            ({(3, 0): (None, 0)}, None),
            (None, (200, 215, 230, 260)),
        ]
        for change, positions in variants:
            with self.subTest(change=change, positions=positions):
                p = self.scanned_table(change, positions)
                self.assertTrue(p["lines"])
                self.assertEqual(p["tables"], [])
                self.assertEqual(analyze_numbers([p])["charts"], [])
                self.assertFalse(any("table_id" in ln for ln in p["lines"]))


if __name__ == "__main__":
    unittest.main()
