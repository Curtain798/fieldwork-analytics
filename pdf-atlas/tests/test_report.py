import re
import unittest
from html.parser import HTMLParser

from pdfatlas.report import render_report


class Markup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.targets = []
        self.tags = []
        self.attributes = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attributes.extend(k for k, _ in attrs)
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "a":
            self.targets.append(attrs["href"])


def sample():
    return {
        "title": "Retail review", "filename": "retail.pdf", "page_count": 1, "sha256": "abc",
        "pages": [{"number": 1, "method": "text", "warnings": [],
                   "lines": [{"id": "p1-l1", "text": "If demand rises, staffing increases."}],
                   "tables": [{"id": "p1-t1", "rows": [["Period", "Margin"], ["2022", "-2"], ["2025", "9"]]}]}],
        "facts": [{"raw": "-2", "unit": "%", "role": "measure", "value": -2, "page": 1,
                   "source_id": "p1-t1-r2-c2", "quote": "2022 | Margin | -2"}],
        "charts": [{"type": "bar", "title": "Margin", "unit": "%", "explanation": "Two observations.",
                    "points": [{"label": "2022", "value": -2, "source_id": "p1-t1-r2-c2", "page": 1},
                               {"label": "2025", "value": 9, "source_id": "p1-t1-r3-c2", "page": 1}]}],
        "relations": [{"kind": "condition", "source": "demand rises", "target": "staffing increases",
                       "quote": "If demand rises, staffing increases.", "source_ids": ["p1-l1"], "page": 1}],
        "warnings": [],
    }


class ReportTests(unittest.TestCase):
    def test_references_resolve_and_bars_span_zero(self):
        result = render_report(sample())
        html = Markup()
        html.feed(result)
        self.assertEqual(len(html.ids), len(set(html.ids)))
        self.assertTrue(all(target.startswith("#") and target[1:] in html.ids for target in html.targets))
        self.assertIn("#p1-t1-r2-c2", html.targets)
        self.assertIn("#p1-l1", html.targets)
        self.assertIn('class="neg"', result)
        self.assertIn('class="pos"', result)
        self.assertIn('class="zero"', result)
        self.assertIn('role="img"', result)

    def test_text_is_inert_and_filename_does_not_expose_a_path(self):
        record = sample()
        payload = '"><img src=x onerror=alert(1)><script>alert(2)</script>'
        record["filename"] = "D:\\private\\report.pdf"
        record["pages"][0]["lines"][0]["text"] = payload
        record["pages"][0]["tables"][0]["rows"][1][0] = payload
        record["charts"][0]["points"][0]["label"] = payload
        record["relations"][0]["quote"] = payload
        record["warnings"] = [payload]
        result = render_report(record)
        html = Markup()
        html.feed(result)
        self.assertNotIn("private", result)
        self.assertNotIn("img", html.tags)
        self.assertNotIn("script", html.tags)
        self.assertNotIn("onerror", html.attributes)
        self.assertIn("&lt;script&gt;", result)
        self.assertIn("Content-Security-Policy", result)

    def test_connection_combines_distinct_value_and_claim_citations(self):
        record = sample()
        record["charts"][0]["id"] = "chart-1"
        record["relations"][0]["id"] = "relation-1"
        record["connections"] = [{"chart_id": "chart-1", "relation_id": "relation-1", "point_label": "2025",
                                  "point_value": 9, "previous_label": "2022", "previous_value": -2, "unit": "%",
                                  "point_source_id": "p1-t1-r3-c2", "previous_source_id": "p1-t1-r2-c2",
                                  "relation_source_ids": ["p1-l1"], "page": 1, "metric": "Margin"}]
        html = render_report(record)
        connection = html.split('<div class="connection">', 1)[1].split("<details", 1)[0]
        for token in ('href="#p1-t1-r2-c2"', 'href="#p1-t1-r3-c2"', 'href="#p1-l1"', "-2 %", "9 %",
                      "If demand rises, staffing increases.", "author’s claim"):
            self.assertIn(token, connection)

    def test_calendar_spacing_and_line_chart(self):
        chart = sample()["charts"][0]
        chart["type"] = "line"
        chart["points"] = [{"label": str(year), "value": value} for year, value in [(2017, 0), (2018, 3), (2022, 2)]]
        html = render_report({"charts": [chart]})
        coords = [float(value) for value in re.findall(r'<circle class="dot" cx="([\d.]+)"', html)]
        self.assertEqual(len(coords), 3)
        self.assertAlmostEqual((coords[1] - coords[0]) / (coords[2] - coords[0]), 1 / 5)
        self.assertIn('class="series"', html)

    def test_empty_analyzed_pages_and_chinese_ui(self):
        record = {"pages": [{"number": 1, "method": "ocr", "lines": [{"id": "p1-l1", "text": "报告记录整体变化。",
                                                                       "confidence": 48.5}],
                              "tables": [], "warnings": ["Review OCR"]}], "page_count": 3}
        result = render_report(record)
        self.assertIn('lang="zh-CN"', result)
        self.assertIn("未识别出可直接比较的数列", result)
        self.assertIn("Review OCR", result)
        self.assertIn("1 / 3", result)
        self.assertIn("OCR 48.5/100", result)
        self.assertIn('lang="en"', render_report(record, language="en"))

    def test_scaled_source_heading_and_normalized_units_are_distinct(self):
        record = sample()
        chart = record["charts"][0]
        chart.update(title="Sales", source_header="Sales (USD thousands)", unit="USD")
        chart["points"][0].update(value=120000, scale=1000, raw="120")
        html = render_report(record)
        self.assertIn("<h3>Sales</h3>", html)
        self.assertIn("Axis unit USD", html)
        self.assertIn("“120” represents 120,000 USD", html)
        self.assertIn("Source heading “Sales (USD thousands)”", html)

    def test_document_outline_links_to_grounded_nested_headings(self):
        record = sample()
        record["charts"] = []
        record["pages"][0]["lines"].append({"id": "p1-l2", "text": "1.1 Scope"})
        record["outline"] = [{"label": "1 Overview", "level": 1, "page": 1, "source_id": "p1-l1", "parent_source_id": None},
                             {"label": "1.1 Scope", "level": 2, "page": 1, "source_id": "p1-l2", "parent_source_id": "p1-l1"},
                             {"label": "untraceable", "source_id": "invented"}]
        out = render_report(record)
        outline = out.split('<details class="outline" open>', 1)[1].split('</details>', 1)[0]
        self.assertIn('href="#p1-l1">1 Overview', outline)
        self.assertIn('<ul><li><a href="#p1-l2">1.1 Scope', outline)
        self.assertNotIn("untraceable", outline)

    def test_chinese_explanation_and_ordered_header_citations(self):
        record = sample()
        chart, fact = record["charts"][0], record["facts"][0]
        headers = ["p1-t1-r1-c1", "p1-t1-r1-c2"]
        chart["type"] = "line"
        chart["explanation"] = "2 cited observations of Margin on page 1."
        chart["points"][0]["header_source_ids"] = headers
        chart["points"][1]["fact_id"] = "f1"
        fact.update(id="f1", header_source_ids=headers)
        out = render_report(record, language="zh")
        heading_note = out.split("原文表头 · ", 1)[1].split("</div>", 1)[0]
        self.assertEqual(re.findall(r'href="#([^"]+)"', heading_note), headers)
        self.assertIn("“Margin”共 2 个观测值，见原文第 1 页。折线按原文报告的时期排序。", out)
        self.assertNotIn(chart["explanation"], out)
        self.assertIn(record["relations"][0]["quote"], out)
        self.assertIn(chart["explanation"], render_report(record, language="en"))


if __name__ == "__main__":
    unittest.main()
