import unittest

from pdfatlas.connections import connect_evidence
from pdfatlas.relations import analyze_relations


def series(title="Revenue (USD thousands)", labels=("Q1 2025", "Q2 2025"),
           values=(108_000, 126_000), unit="USD", chart_id="chart-1"):
    return {"id": chart_id, "title": title, "unit": unit, "type": "line", "points": [
        {"label": label, "value": value, "source_id": f"p1-t1-r{index + 1}-c2", "unit": unit, "page": 1}
        for index, (label, value) in enumerate(zip(labels, values), 1)
    ]}


def claims(sentence):
    return analyze_relations([{"number": 2, "lines": [{"id": "p2-l1", "text": sentence, "bbox": None}]}])


class EvidenceConnectionsTests(unittest.TestCase):
    def test_complete_citations_from_explanation_and_both_observations(self):
        sentence = "Because demand recovered in Q2 2025, revenue increased."
        item, = connect_evidence([series()], claims(sentence))
        self.assertEqual(item, {
            "chart_id": "chart-1", "relation_id": "relation-1", "metric": "Revenue", "unit": "USD",
            "point_label": "Q2 2025", "point_value": 126_000, "point_source_id": "p1-t1-r3-c2",
            "previous_label": "Q1 2025", "previous_value": 108_000, "previous_source_id": "p1-t1-r2-c2",
            "relation_source_ids": ["p2-l1"], "page": 2,
        })

    def test_chinese_metric_units_and_english_quarter_labels(self):
        chart = series("配送成本（万元）", values=(90_000, 80_000), unit="元")
        reason = claims("由于线路缩短，配送成本在2025年第二季度显著下降。")
        item, = connect_evidence([chart], reason)
        self.assertEqual(("配送成本", "Q2 2025", 80_000), (item["metric"], item["point_label"], item["point_value"]))
        cross_year = series("Net revenue, USD", ("Q1 2025", "Q4 2024"), (8, 9))
        item, = connect_evidence([cross_year], claims("Because returns grew, the net revenue fell in 2025-Q1."))
        self.assertEqual(("Q4 2024", "Q1 2025"), (item["previous_label"], item["point_label"]))

    def test_only_direct_subject_comparison_and_present_period(self):
        for sentence in (
            "Because demand recovered, revenue increased.",
            "Because demand recovered in Q2 2025, cost of revenue increased.",
            "Because demand recovered in Q2 2025, revenue growth increased.",
            "Because revenue increased in Q2 2025, margins improved.",
            "Because demand recovered in Q2 2025, revenue fell.",
            "Because demand recovered in Q1 2025, revenue increased.",
            "Because demand recovered in Q2 2025, revenue increased later.",
            "Because demand recovered in Q2 2025, revenue increased by 90%.",
            "Because demand recovered in Q2 2025, revenue increased year-on-year.",
            "Because demand recovered in Q1 2025, revenue increased in Q2 2025.",
            "If demand recovers in Q2 2025, revenue increases.",
            "Demand recovered in Q2 2025. Revenue increased.",
        ):
            with self.subTest(sentence=sentence):
                self.assertEqual([], connect_evidence([series()], claims(sentence)))
        self.assertEqual([], connect_evidence([series("收入（万元）")], claims("由于运费下降，非主营收入在2025年第二季度增加。")))

    def test_ambiguity_is_checked_before_direction(self):
        sx = [series(), series("Revenue (USD)", values=(200_000, 100_000), chart_id="chart-2")]
        self.assertEqual([], connect_evidence(sx, claims("Because demand recovered in Q2 2025, revenue increased.")))

    def test_invalid_period_unequal_grain_and_missing_predecessor(self):
        for labels, sentence in (
            (("2024", "2025"), "Because demand recovered in Q5 2025, revenue increased."),
            (("2024", "2025"), "Because demand recovered in 2025-02-30, revenue increased."),
            (("2024", "2025"), "Because the order 2025 was refunded, revenue increased."),
            (("H2 2025", "H3 2025"), "Because demand recovered in H3 2025, revenue increased."),
            (("Q4 2024", "Q2 2025"), "Because demand recovered in Q2 2025, revenue increased."),
            (("2025-02", "Q2 2025"), "Because demand recovered in Q2 2025, revenue increased."),
            (("Q2", "Q3"), "Because demand recovered in Q3, revenue increased."),
        ):
            with self.subTest(labels=labels, sentence=sentence):
                self.assertEqual([], connect_evidence([series(labels=labels)], claims(sentence)))

    def test_annual_and_monthly_units_withheld_flat_or_invalid_data(self):
        for labels, mention in ((("2024", "2025"), "2025"), (("2025-01", "2025-02"), "2025-02")):
            sentence = f"Because deliveries resumed in {mention}, revenue increased."
            self.assertEqual(1, len(connect_evidence([series(labels=labels)], claims(sentence))))
            for values in ((100, 100), (100, float("nan")), (101, 100)):
                self.assertEqual([], connect_evidence([series(labels=labels, values=values)], claims(sentence)))


if __name__ == "__main__":
    unittest.main()
