import unittest

from pdfatlas.outline import document_outline


def page(n, entries):
    lines = []
    for i, entry in enumerate(entries, 1):
        text, y, height, *metadata = entry
        lines.append({"id": f"p{n}-l{i}", "text": text, "bbox": [34, y, 240, y + height],
                      **(metadata[0] if metadata else {})})
    return {"number": n, "height": 800, "lines": lines}


class OutlineTests(unittest.TestCase):
    def test_grounded_hierarchy_with_sections_and_missing_ancestors(self):
        pages = [
            page(1, [("Part I — Research", 92, 20), ("Chapter 2: Survey", 130, 18),
                     ("Section 2.1 — Sample", 160, 14), ("Responses came from two sites.", 190, 10),
                     ("2.1.1 Follow-up", 220, 14), ("More text about the sample.", 240, 10)]),
            page(3, [("Section 7.1 Limits", 92, 17), ("Limitations apply.", 120, 10),
                     ("Appendix A", 165, 17)]),
        ]
        links = [(h["source_id"], h["parent_source_id"], h["level"]) for h in document_outline(pages)]
        self.assertEqual(links, [("p1-l1", None, 1), ("p1-l2", "p1-l1", 2),
                                 ("p1-l3", "p1-l2", 3), ("p1-l5", "p1-l3", 4),
                                 ("p3-l1", None, 2), ("p3-l3", None, 1)])

    def test_flat_numbered_headings_supported_by_sequence_and_text(self):
        p = page(1, [("1 Introduction", 100, 10), ("A short background.", 120, 10),
                     ("1.1 Design", 150, 10), ("Participants completed a survey.", 170, 10),
                     ("1.2 Scope", 200, 10), ("The study spans two periods.", 220, 10),
                     ("2 Results", 260, 10)])
        outline = document_outline([p])
        self.assertEqual([h["label"] for h in outline], ["1 Introduction", "1.1 Design", "1.2 Scope", "2 Results"])
        self.assertEqual([h["parent_source_id"] for h in outline], [None, "p1-l1", "p1-l1", None])

    def test_chinese_sections_and_chinese_numbering(self):
        p = page(3, [("第一章 研究方法", 90, 18), ("第一节 数据来源", 120, 14),
                     ("样本来自两座城市。", 140, 10), ("一、回访样本", 160, 10),
                     ("本次调查采用问卷。", 180, 10), ("二、新样本", 210, 10),
                     ("第二章 结果", 250, 18), ("附录 A 变量表", 290, 14)])
        outline = document_outline([p])
        self.assertEqual([h["parent_source_id"] for h in outline],
                         [None, "p3-l1", "p3-l2", "p3-l2", None, None])
        self.assertEqual(outline[0]["label"], "第一章 研究方法")

    def test_no_outline_for_bullets_dates_measures_or_references(self):
        lines = ["1. Install the program", "2. Click submit", "1) Name", "2) Email",
                 "3.4 million households", "1.2 kg", "2025.03.18 Forecast", "Chapter 1 describes earlier work.",
                 "Section 4 of this report", "第一章指出相关性较高。", "3.14", "2. 举例。", "Water usage"]
        self.assertEqual(document_outline([page(1, [(s, 90 + i*20, 11) for i, s in enumerate(lines)])]), [])

    def test_contents_headers_tables_and_uncertain_ocr(self):
        pages = [page(1, [("Contents", 95, 19), ("Chapter 1 Overview", 120, 13)]),
                 page(2, [("Chapter 1 Overview", 12, 11), ("Section 1.1 Claims .... 14", 95, 11),
                          ("Chapter 3: In a table", 120, 12, {"table_id": "p2-t1"}),
                          ("Section 3.1 Unreadable", 150, 14, {"confidence": 61}),
                          ("Chapter 1 Overview", 180, 19)]),
                 page(3, [("Chapter 1 Overview", 12, 11), ("Section 1.1 Methods", 120, 14)])]
        result = document_outline(pages)
        self.assertEqual([r["source_id"] for r in result], ["p2-l5", "p3-l2"])
        self.assertEqual(result[1]["parent_source_id"], result[0]["source_id"])
        self.assertEqual(document_outline([]), [])

    def test_unadorned_list_does_not_create_headings(self):
        p = page(1, [("1. Apples", 100, 10), ("2. Pears", 120, 10), ("3. Plums", 140, 10)])
        self.assertEqual(document_outline([p]), [])

    def test_manual_prose_references_list_labels_and_footnotes(self):
        p = page(7, [("Chapter 4 [Relational databases], page 14. Importing data is discussed", 110, 11),
                     ("1.1.1 Encodings", 140, 14), ("Text files can use different encodings.", 165, 11),
                     ("1. Precision", 195, 11), ("The functions use full precision.", 221, 11),
                     ("2. Header line", 247, 11), ("A header can include unit labels.", 273, 11),
                     ("1. Make a new directory", 309, 11), ("2. Start the program", 335, 11),
                     ("1 the distinction is subtle, https://example.org", 680, 11.4),
                     ("2 Note however that length(object) has another meaning", 702, 11.4),
                     ("Section 13.3 [Namespaces], page 75): these are included below", 727, 11)])
        self.assertEqual([h["label"] for h in document_outline([p])], ["1.1.1 Encodings"])

    def test_prominent_dot_numbered_heading_is_retained(self):
        p = page(1, [("1. Background", 100, 17), ("This study includes two sites.", 140, 10),
                     ("The second site opened later.", 160, 10)])
        self.assertEqual([h["label"] for h in document_outline([p])], ["1. Background"])


if __name__ == "__main__":
    unittest.main()
