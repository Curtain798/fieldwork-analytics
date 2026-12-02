import unittest

from pdfatlas.numbers import analyze_numbers


def analyze(rows=None, lines=(), **table_options):
    table = {"id": "p1-t1", "rows": rows, **table_options}
    page = {"number": 1, "tables": [table] if rows else [], "lines": [
        {"id": f"p1-l{i}", "text": entry} if isinstance(entry, str) else entry
        for i, entry in enumerate(lines, 1)
    ]}
    return analyze_numbers([page])


class NumberTests(unittest.TestCase):
    def test_vertical_source_scale_and_points(self):
        result = analyze([["Quarter", "Revenue (USD thousands)", "Orders"],
                          ["Q3 2025", "132", "2,100"], ["Q1 2025", "120", "2,000"], ["Q2 2025", "150", "2,400"]])
        revenue, orders = result["charts"]
        self.assertEqual((revenue["unit"], revenue["type"]), ("USD", "line"))
        self.assertEqual([p["value"] for p in revenue["points"]], [120000, 150000, 132000])
        self.assertEqual(revenue["points"][0]["source_id"], "p1-t1-r3-c2")
        self.assertEqual(revenue["points"][0]["raw"], "120")
        self.assertEqual([p["value"] for p in orders["points"]], [2000, 2400, 2100])

    def test_horizontal_and_accounting(self):
        chart, = analyze([["Metric", "2023", "2024"], ["Profit (EUR)", "(2,500)", "200"]])["charts"]
        self.assertEqual([p["value"] for p in chart["points"]], [-2500, 200])
        self.assertEqual(chart["points"][1]["source_id"], "p1-t1-r2-c3")

    def test_category_missing_and_total(self):
        chart, = analyze([["Quarter", "Orders"], ["Q1 2024", "10"], ["Q2 2024", ""],
                          ["Q3 2024", "25"], ["Total", "35"]])["charts"]
        self.assertEqual(chart["type"], "bar")
        self.assertEqual([p["value"] for p in chart["points"]], [10, 25])
        self.assertEqual(analyze([["Region", "Orders"], ["West", "0"], ["East", "1"]])["charts"][0]["type"], "bar")

    def test_incompatible_or_qualified_cells(self):
        examples = [
            [["Region", "Revenue"], ["A", "$7"], ["B", "€8"]],
            [["Period", "Change"], ["2023", "4%"], ["2024", "5 pp"]],
            [["Year", "Revenue", "Currency"], ["2023", "2", "USD"], ["2024", "3", "EUR"]],
            [["Year", "Orders"], ["2023", "3"], ["2024", "3–9"], ["2025", "7"]],
            [["Year", "Revenue (USD)"], ["2023", "USD 7"], ["2024", "€8"]],
            [["Region", "Revenue (USD/share)"], ["A", "2"], ["B", "3"]],
            [["Region", "Conversion rate"], ["A", "0.8"], ["B", "2"]],
            [["Region", "Revenue (USD 000s)"], ["A", "2"], ["B", "3"]],
            [["Year", "Orders"], ["2023", "2"], ["2023", "3"]],
            [["Metric", "Value"], ["Discount", "2%"], ["Conversion", "5%"]],
            [["Region", "Customer group", "Orders"], ["A", "New", "5"], ["B", "Returning", "7"]],
            [["Date", "Orders"], ["2024-01-05", "3"], ["2024-17-66", "6"]],
        ]
        for rows in examples:
            with self.subTest(rows=rows):
                self.assertFalse(analyze(rows)["charts"])

    def test_currency_and_percent_units(self):
        result = analyze([["Period", "Sales", "Lift", "投诉率"], ["2023", "人民币3.5万元", ".5 pp", "5％"],
                          ["2024", "人民币1百万元", "2 percentage points", "3%"]])
        self.assertEqual([(c["unit"], [p["value"] for p in c["points"]]) for c in result["charts"]],
                         [("CNY", [35000, 1000000]), ("pp", [0.5, 2]), ("%", [5, 3])])

    def test_source_unit_cell(self):
        chart, = analyze([["Year", "Revenue", "Unit"], ["2023", "4", "GBP millions"], ["2024", "6", "GBP millions"]])["charts"]
        self.assertEqual(chart["unit"], "GBP")
        self.assertEqual([p["value"] for p in chart["points"]], [4_000_000, 6_000_000])
        self.assertIn("GBP millions", chart["points"][0]["quote"])

    def test_source_unit_caption(self):
        rows = [["Year", "Revenue", "Orders"], ["2023", "2", "3"], ["2024", "4", "5"]]
        notes = [{"id": "p1-l1", "text": "Unit: USD thousands", "bbox": [10, 15, 95, 23]}]
        charts = analyze(rows, notes, bbox=[10, 27, 400, 100])["charts"]
        self.assertEqual([p["value"] for p in charts[0]["points"]], [2000, 4000])
        self.assertEqual(charts[0]["points"][0]["unit_source_id"], "p1-l1")
        self.assertEqual([p["value"] for p in charts[1]["points"]], [3, 5])

    def test_narrative_zh_and_evidence_dedup(self):
        result = analyze(lines=["2024年投诉率为4%，2025年投诉率为3%。"])
        chart, = result["charts"]
        self.assertEqual([p["value"] for p in chart["points"]], [4, 3])
        self.assertEqual([p["label"] for p in chart["points"]], ["2024年", "2025年"])
        self.assertEqual(len(result["facts"]), 4)
        self.assertEqual(chart["points"][0]["source_id"], "p1-l1")

    def test_narrative_en_and_repeated_equal_values(self):
        result = analyze(lines=["In 2024, revenue was USD 2 million. In 2025, revenue was USD 2 million."])
        chart, = result["charts"]
        self.assertEqual([p["value"] for p in chart["points"]], [2000000, 2000000])
        self.assertNotEqual(chart["points"][0]["fact_id"], chart["points"][1]["fact_id"])
        result = analyze(lines=["Q1 2025: Orders were 2,000; Q2 2025: Orders were 2,400."])
        self.assertEqual(len(result["facts"]), 4)
        self.assertEqual(result["charts"][0]["points"][1]["value"], 2400)

    def test_independent_sentences_and_sections(self):
        for lines in [
            ["Suppliers waited 7 days and hired 18 people."],
            ["In 2023, cost was USD 10.", "Another country", "In 2024, cost was USD 20."],
            ["In 2023, retention was 10%. In 2024, satisfaction was 12%."],
            ["In 2023, retention was 10%. In 2024, retention was approximately 12%."],
        ]:
            self.assertFalse(analyze(lines=lines)["charts"])

    def test_identifiers_dates_and_ranges(self):
        facts = analyze(lines=["SKU-0032 was logged on 2024-12-14; allow 3-7 days or between 8 and 12 hours."])["facts"]
        self.assertIn(("SKU-0032", "identifier", None), [(f["raw"], f["role"], f["value"]) for f in facts])
        self.assertIn(("2024-12-14", "period", None), [(f["raw"], f["role"], f["value"]) for f in facts])
        self.assertEqual([f["value"] for f in facts if f["role"] == "range_bound"], [3, 7, 8, 12])

    def test_ocr_abstention_and_ruled_line_dedup(self):
        sentence = "In 2023, cost was USD 9. In 2024, cost was USD 10."
        low = {"id": "p1-l1", "text": sentence, "source": "ocr", "confidence": 65}
        self.assertFalse(analyze(lines=[low])["charts"])
        self.assertTrue(analyze(lines=[{**low, "confidence": 95}])["charts"])
        self.assertFalse(analyze(lines=[{**low, "table_id": "p1-t1"}])["facts"])

    def test_query_keywords_and_sheet_references_are_not_units(self):
        facts = analyze(lines=["SELECT item FROM stock WHERE x > 30 ORDER BY item",
                               'SELECT * FROM [Sheet1$]',
                               "We received 1 order by courier and paid $12."])["facts"]
        values = [(f["raw"], f["role"], f["unit"]) for f in facts]
        self.assertIn(("30", "number", ""), values)
        self.assertIn(("Sheet1$", "identifier", ""), values)
        self.assertIn(("1 order", "measure", "orders"), values)
        self.assertIn(("$12", "measure", "$"), values)
        self.assertFalse(any(f["value"] == 30 and f["unit"] == "orders" for f in facts))

    def test_merged_group_and_row_spans_preserve_cell_coordinates(self):
        rows = [["Store", "Orders", "Conversion (%)", None], [None, None, "Mobile", "Web"],
                ["2024_1", "20", "10%", "15%"], ["2023_2", "25", "20%", "8%"]]
        boxes = [
            [(0, 0, 10, 20), (10, 0, 20, 20), (20, 0, 40, 10), None],
            [None, None, (20, 10, 30, 20), (30, 10, 40, 20)],
            [(10*j, 20, 10*j+10, 30) for j in range(4)],
            [(10*j, 30, 10*j+10, 40) for j in range(4)],
        ]
        result = analyze(rows, kind="ruled", cell_bboxes=boxes)
        orders, mobile, web = result["charts"]
        self.assertEqual(orders["points"][0]["header_source_ids"], ["p1-t1-r1-c2"])
        self.assertEqual((web["type"], web["unit"]), ("bar", "%"))
        self.assertEqual([p["value"] for p in mobile["points"]], [10, 20])
        self.assertEqual([p["label"] for p in web["points"]], ["2024_1", "2023_2"])
        self.assertEqual(web["points"][1]["header_source_ids"], ["p1-t1-r1-c3", "p1-t1-r2-c4"])
        self.assertEqual(web["points"][1]["header_source_id"], "p1-t1-r2-c4")
        self.assertEqual(web["points"][1]["source_id"], "p1-t1-r4-c4")
        self.assertEqual(web["points"][1]["label_source_id"], "p1-t1-r4-c1")
        self.assertTrue(any(f["raw"] == "2024_1" and f["role"] == "identifier" for f in result["facts"]))
        for kind, cells in [("aligned", boxes), ("ruled", []),
                            ("ruled", [boxes[0], [None, None, (20, 10, 35, 20), (35, 10, 40, 20)], *boxes[2:]]),
                            ("ruled", [boxes[0], boxes[1], [*boxes[2][:2], (20, 20, 40, 30), None], boxes[3]])]:
            with self.subTest(kind=kind, cells=cells):
                uncertain = analyze(rows, kind=kind, cell_bboxes=cells)
                self.assertTrue(uncertain["facts"])
                self.assertFalse(uncertain["charts"])


if __name__ == "__main__":
    unittest.main()
