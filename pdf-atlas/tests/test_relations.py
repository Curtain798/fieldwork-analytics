import unittest

from pdfatlas.relations import analyze_relations


def line(text, number=1, bbox=None, **fields):
    return dict(id=f"p1-l{number}", text=text, bbox=bbox, **fields)


def analyze(*lines):
    return analyze_relations([{"number": 1, "lines": list(lines)}])


class RelationsTests(unittest.TestCase):
    def test_explicit_author_claim_in_both_languages(self):
        examples = [
            ("Because freight costs rose, delivery margins narrowed.", "freight costs rose", "delivery margins narrowed"),
            ("Delivery margins narrowed because freight costs rose.", "freight costs rose", "Delivery margins narrowed"),
            ("Shipping delays were caused by port congestion.", "port congestion", "Shipping delays"),
            ("Port congestion led to shipping delays.", "Port congestion", "shipping delays"),
            ("由于运费上涨，配送利润率下降。", "运费上涨", "配送利润率下降"),
            ("配送利润率下降是因为运费上涨。", "运费上涨", "配送利润率下降"),
            ("运费上涨导致配送利润率下降。", "运费上涨", "配送利润率下降"),
        ]
        for text, source, target in examples:
            with self.subTest(text=text):
                edge, = analyze(line(text))
                self.assertEqual(("cause", source, target), (edge["kind"], edge["source"], edge["target"]))
                self.assertEqual((1, ["p1-l1"], text), (edge["page"], edge["source_ids"], edge["quote"]))

    def test_condition_contrast_and_sequence(self):
        examples = [
            ("If stock falls below the reorder point, the team replenishes inventory.", "condition", "stock falls below the reorder point", "the team replenishes inventory"),
            ("If volumes exceed 1,000 units, release the next batch.", "condition", "volumes exceed 1,000 units", "release the next batch"),
            ("如果库存低于补货点，团队就会补货。", "condition", "库存低于补货点", "团队就会补货"),
            ("当库存归零时，暂停发货。", "condition", "库存归零", "暂停发货"),
            ("如果库存归零就暂停发货。", "condition", "库存归零", "暂停发货"),
            ("Although revenue grew, margins fell.", "contrast", "revenue grew", "margins fell"),
            ("Revenue grew, whereas expenses fell.", "contrast", "Revenue grew", "expenses fell"),
            ("虽然收入增长，但是利润下降。", "contrast", "收入增长", "利润下降"),
            ("First validate the input, then publish the report.", "sequence", "validate the input", "publish the report"),
            ("Before publishing the report, validate the input.", "sequence", "validate the input", "publishing the report"),
            ("首先校验数据，然后生成报告。", "sequence", "校验数据", "生成报告"),
        ]
        for text, kind, source, target in examples:
            with self.subTest(text=text):
                edge, = analyze(line(text))
                self.assertEqual((kind, source, target), (edge["kind"], edge["source"], edge["target"]))

    def test_noncausal_text_and_uncertain_claim_are_not_causal_edges(self):
        for text in [
            "Demand rose by 4%. Capacity rose by 2%.", "There was no evidence that delays caused cancellations.",
            "Port congestion might cause delays.", "Port congestion can cause delays.", "Did port congestion cause delays?",
            "Port congestion did not cause the delays.", "The pilot failed to cause material changes.",
            "A possible cause of delay remains unknown.", "Demand fell while prices rose.",
            "We checked if prices fell.", "We know only if the order shipped.",
            "运费上涨可能导致利润下降。", "拥堵可导致延误。", "运费上涨并未导致利润下降。", "产量下降是否源于库存不足？",
            "Not only did sales increase, but costs also fell.",
        ]:
            with self.subTest(text=text):
                self.assertEqual([], analyze(line(text)))

    def test_wrapping_and_sentence_level_citations(self):
        lines = [
            line("Lead time fell. Because freight costs rose,", 1, [20, 20, 250, 30]),
            line("delivery margins narrowed. A new section follows.", 2, [20, 32, 260, 42]),
        ]
        edge, = analyze(*lines)
        self.assertEqual(["p1-l1", "p1-l2"], edge["source_ids"])
        self.assertEqual("Because freight costs rose, delivery margins narrowed.", edge["quote"])
        cross = analyze(line("Demand rose. However, spare capacity fell."))
        self.assertEqual(1, len(cross))
        self.assertEqual(("contrast", "Demand rose", "spare capacity fell"),
                         (cross[0]["kind"], cross[0]["source"], cross[0]["target"]))

    def test_manual_headings_additive_but_and_prefaced_conditions(self):
        self.assertEqual([], analyze(line("Exporting results from a database takes time.")))
        self.assertEqual([], analyze(line("The report contains not just charts but also tables.")))
        edge, = analyze(line("Shipping delays resulted from port congestion."))
        self.assertEqual(("cause", "port congestion", "Shipping delays"),
                         (edge["kind"], edge["source"], edge["target"]))
        for preface in ("Also, ", "First, ", "For example, ", "Note that "):
            with self.subTest(preface=preface):
                text = preface + "if demand exceeds capacity, then the queue grows."
                edge, = analyze(line(text))
                self.assertEqual(("condition", "demand exceeds capacity", "the queue grows", text),
                                 (edge["kind"], edge["source"], edge["target"], edge["quote"]))

    def test_no_cross_column_page_or_table_edges(self):
        first = line("Because freight costs rose,", 1, [10, 20, 220, 30])
        next_column = line("delivery margins narrowed.", 2, [300, 32, 500, 42])
        self.assertEqual([], analyze(first, next_column))
        self.assertEqual([], analyze(line(first["text"]), line(next_column["text"], 2)))
        self.assertEqual([], analyze(line("High traffic caused delays.", table_id="p1-t1")))
        self.assertEqual([], analyze(line("High traffic caused delays.", confidence=45)))
        self.assertEqual([], analyze_relations([
            {"number": 1, "lines": [line("Demand rose.")]},
            {"number": 2, "lines": [line("Therefore, waiting times increased.")]},
        ]))

    def test_citations_only_include_matching_lines_and_page(self):
        page = {"number": 5, "lines": [
            {"id": "p5-l8", "bbox": [30, 15, 240, 26], "text": "Revenue grew."},
            {"id": "p5-l9", "bbox": [30, 29, 270, 40], "text": "However, costs grew faster."},
        ]}
        edge, = analyze_relations([page])
        self.assertEqual((5, ["p5-l8", "p5-l9"]), (edge["page"], edge["source_ids"]))
        self.assertEqual("Revenue grew. However, costs grew faster.", edge["quote"])


if __name__ == "__main__":
    unittest.main()
