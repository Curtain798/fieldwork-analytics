"""Read native PDF evidence and optionally OCR page images. Coordinates use PDF points."""

from collections import defaultdict
from io import BytesIO
from pathlib import Path
import re
import shutil
from subprocess import TimeoutExpired, run as run_tesseract

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfplumber.utils.exceptions import MalformedPDFException, PdfminerException


_BOX_KEYS = ("x0", "top", "x1", "bottom")
_MEASURE = re.compile(
    r"^\(?\s*[+−-]?\s*[$€£¥￥]?\s*[+−-]?\s*(?:\d[\d,.\s]*\d|\d)(?:[eE][+-]?\d+)?"
    r"\s*(?:%|％|pp|bps|USD|EUR|GBP|CNY|AUD|RMB|k|m|bn|kg|km|ms|"
    r"million|billion|千|万|亿|万元|亿元|元|人|个|件|吨|次)?\s*\)?$", re.I
)
_PERIOD = re.compile(r"^(?:FY\s*)?(?:19|20)\d{2}(?:年|[ -]?Q[1-4])?$", re.I)
_BAD_GLYPH = re.compile(r"\(cid:\d+\)|\ufffd")


def _box(values):
    return [round(float(v), 2) for v in values]


def _union(items):
    boxes = [item["bbox"] for item in items]
    return _box((min(b[0] for b in boxes), min(b[1] for b in boxes),
                 max(b[2] for b in boxes), max(b[3] for b in boxes)))


def _inside(inner, outer):
    x = (inner[0] + inner[2]) / 2
    y = (inner[1] + inner[3]) / 2
    return outer[0] - 1 <= x <= outer[2] + 1 and outer[1] - 1 <= y <= outer[3] + 1


def _split(words, gap):
    groups = []
    for word in sorted(words, key=lambda w: w["bbox"][0]):
        if not groups or word["bbox"][0] - groups[-1][-1]["bbox"][2] > gap:
            groups.append([])
        groups[-1].append(word)
    return groups


def _rows(words):
    rows = []
    for word in sorted(words, key=lambda w: (w["bbox"][1], w["bbox"][0])):
        if not rows or abs(word["bbox"][1] - rows[-1][0]["bbox"][1]) > 3:
            rows.append([])
        rows[-1].append(word)
    return rows


def _line(words, source):
    line = {"text": " ".join(w["text"] for w in words), "bbox": _union(words),
            "source": source, "confidence": None}
    if source == "ocr":
        # The weakest word matters when one uncertain digit can change a result.
        line["confidence"] = round(min(w["confidence"] for w in words), 1)
    return line


def _native_words(page):
    words = page.extract_words(x_tolerance=2, y_tolerance=3, use_text_flow=False)
    return [{"text": word["text"], "bbox": _box(word[k] for k in _BOX_KEYS)}
            for word in words if word["text"].strip()]


def _ruled_tables(page, warnings):
    tables = []
    if len(page.edges) > 1500:
        warnings.append("Dense vector geometry: ruled-table detection skipped on this page.")
        return tables
    for table in page.find_tables():
        grid = table.extract()
        if any(_BAD_GLYPH.search(cell or "") for row in grid for cell in row):
            warnings.append("A table with unreadable text encoding was withheld.")
            continue
        populated = [r for r in grid if any((v or "").strip() for v in r)]
        if len(populated) < 2 or max(sum(bool((v or "").strip()) for v in r) for r in populated) < 2:
            continue
        tables.append({"kind": "ruled", "rows": grid, "bbox": _box(table.bbox),
                       "cell_bboxes": [[_box(b) if b else None for b in row.cells] for row in table.rows]})
    return tables


def _aligned_columns(a, b):
    return min(abs(a[0] - b[0]), abs(a[2] - b[2]),
               abs((a[0] + a[2] - b[0] - b[2]) / 2)) <= 9


def _aligned_tables(row_words, ruled, width, *, source="text", warnings=None):
    """Require a header and at least two nearby rows of column-aligned measures."""
    rows = []
    for words in row_words:
        if any(_inside(_union(words), table["bbox"]) for table in ruled):
            rows.append([])
            continue
        rows.append([_line(group, source) for group in _split(words, max(13, width * 0.022))])
    tables = []
    i = 0
    while i + 2 < len(rows):
        header = rows[i]
        i += 1
        if not 2 <= len(header) <= 12 or _MEASURE.fullmatch(header[0]["text"]):
            continue
        if any(_MEASURE.fullmatch(cell["text"]) and not _PERIOD.fullmatch(cell["text"])
               for cell in header[1:]):
            continue
        group = [header]
        uncertain_tail = False
        for row in rows[i:]:
            if not row:
                break
            prev = group[-1]
            gap = row[0]["bbox"][1] - prev[0]["bbox"][3]
            gap_limit = max(18, 2 * (prev[0]["bbox"][3] - prev[0]["bbox"][1]))
            if gap > (max(32, gap_limit) if source == "ocr" else gap_limit):
                break
            aligned = len(row) == len(header) and all(_aligned_columns(a["bbox"], b["bbox"])
                                                       for a, b in zip(row, header))
            if not aligned or not all(_MEASURE.fullmatch(c["text"]) for c in row[1:]):
                if source == "ocr" and len(group) >= 2:
                    # A damaged or partly missing row can end an otherwise valid prefix.
                    # Keep it as text instead of presenting the prefix as a complete table.
                    matching = [c for c in row if any(_aligned_columns(c["bbox"], h["bbox"]) for h in header)]
                    uncertain_tail = (len(matching) >= 2 or
                                      any(c["confidence"] < 85 or _MEASURE.fullmatch(c["text"])
                                          for c in matching))
                break
            group.append(row)
        if len(group) >= 3:
            i += len(group) - 1
            table = {"kind": "aligned", "rows": [[c["text"] for c in r] for r in group],
                     "bbox": _union([c for r in group for c in r]),
                     "cell_bboxes": [[c["bbox"] for c in r] for r in group]}
            if source == "ocr":
                cells = [c for r in group for c in r]
                pitch = [b[0]["bbox"][1] - a[0]["bbox"][1] for a, b in zip(group, group[1:])]
                labels = [r[0]["text"].casefold() for r in group[1:]]
                clear_header = all(any(ch.isalpha() for ch in h["text"]) or _PERIOD.fullmatch(h["text"])
                                   for h in header)
                confidence = min(c["confidence"] for c in cells)
                if (uncertain_tail or confidence < 85 or not clear_header or len(set(labels)) != len(labels)
                        or max(pitch) > 1.55 * min(pitch)):
                    if warnings is not None:
                        warnings.append("An OCR table candidate was kept as text due to uncertain cells or row alignment.")
                    continue
                table.update(source="ocr", method="ocr", confidence=confidence,
                             cell_confidences=[[c["confidence"] for c in r] for r in group])
            tables.append(table)
    return tables


def _ocr(page, exe, language, native, warnings):
    if not exe:
        warnings.append("OCR unavailable: install Tesseract and the requested language data.")
        return [], []
    if min(page.width, page.height) <= 0:
        warnings.append("OCR unavailable: invalid page dimensions.")
        return [], []
    # Bound raster size even for oversized engineering drawings.
    dpi = min(220, 72 * 3200 / max(page.width, page.height))
    raster = page.to_image(resolution=dpi)
    image = raster.original
    origin_x, origin_y, right, bottom = raster.bbox
    sx, sy = (right - origin_x) / image.width, (bottom - origin_y) / image.height
    with BytesIO() as buffer:
        image.save(buffer, format="PNG")
        result = run_tesseract(
            [exe, "stdin", "stdout", "-l", language, "tsv"], input=buffer.getvalue(),
            capture_output=True, timeout=60, check=False,
        )
    if result.returncode:
        warnings.append(f"OCR failed (exit {result.returncode}). Check Tesseract language data for {language}.")
        return [], []
    grouped = defaultdict(list)
    for raw in result.stdout.decode("utf-8", "replace").splitlines()[1:]:
        parts = raw.split("\t", 11)
        if len(parts) != 12 or parts[0] != "5" or not parts[11].strip():
            continue
        x, y, w, h = map(int, parts[6:10])
        bbox = _box((origin_x + x * sx, origin_y + y * sy,
                     origin_x + (x + w) * sx, origin_y + (y + h) * sy))
        if any(_inside(bbox, ln["bbox"]) for ln in native):
            continue
        grouped[tuple(parts[1:5])].append({"bbox": bbox, "text": parts[11].strip(),
                                           "confidence": max(0.0, float(parts[10]))})
    lines = [_line(group, "ocr") for words in grouped.values()
             for group in _split(words, max(28, page.width * 0.045))]
    if any(ln["confidence"] < 70 for ln in lines):
        warnings.append("Low-confidence OCR words present. Verify numbers against the PDF.")
    return lines, [w for words in grouped.values() for w in words]


def _reading_order(lines, left, width):
    """Keep separate text columns separate; full-width lines divide column blocks."""
    lines = sorted(lines, key=lambda line: (round(line["bbox"][1], 1), line["bbox"][0]))
    middle = left + width / 2
    ordered, group = [], []

    def emit():
        first = [ln for ln in group if ln["bbox"][2] <= middle]
        second = [ln for ln in group if ln["bbox"][0] >= middle]
        if (len(first) >= 2 and len(second) >= 2
                and min(ln["bbox"][0] for ln in second) - max(ln["bbox"][2] for ln in first) >= 18
                and max(first[0]["bbox"][1], second[0]["bbox"][1]) <
                    min(first[-1]["bbox"][3], second[-1]["bbox"][3])):
            ordered.extend(first + second)
        else:
            ordered.extend(group)
        group.clear()

    for line in lines:
        if line.get("table_id") or line["bbox"][0] < middle < line["bbox"][2]:
            emit()
            ordered.append(line)
        else:
            group.append(line)
    emit()
    return ordered


def _read_page(page, mode, exe, language):
    warnings = []
    number = page.page_number
    tables, native, recognized = [], [], []
    area = page.width * page.height
    visual_content = False
    image_boxes = []
    try:
        image_boxes = [_box(obj[key] for key in _BOX_KEYS) for obj in page.images]
        visual_content = any((b[2] - b[0]) * (b[3] - b[1]) >= 0.045 * area for b in image_boxes)
        words = _native_words(page)
        clean_words = [w for w in words if not _BAD_GLYPH.search(w["text"])]
        damaged_mapping = len(clean_words) != len(words)
        if damaged_mapping:
            # CID placeholders are glyph identifiers, not numbers printed in the document.
            warnings.append("Unmapped font glyphs were removed from the native text.")
        words = clean_words
        visual_content |= damaged_mapping or (len(words) < 12 and len(page.curves) >= 30)
        if len(words) > 40000:
            words = words[:40000]
            warnings.append("Dense page: only the first 40,000 extracted words were retained.")
        word_rows = _rows(words)
        native = [_line(g, "text") for row in word_rows for g in _split(row, max(28, page.width * 0.045))]
        if words:
            tables = _ruled_tables(page, warnings)
            tables.extend(_aligned_tables(word_rows, tables, page.width))
    except (PdfminerException, ValueError, OverflowError, RecursionError) as exc:
        warnings.append(f"Native extraction was incomplete ({type(exc).__name__}).")
    if mode != "off" and (mode == "always" or not native or visual_content):
        try:
            recognized, ocr_words = _ocr(page, exe, language, native, warnings)
            if image_boxes and ocr_words:
                candidates = _aligned_tables(_rows(ocr_words), tables, page.width, source="ocr", warnings=warnings)
                for table in candidates:
                    x, y, r, b = table["bbox"]
                    if (any(ix <= x and iy <= y and ir >= r and ib >= b for ix, iy, ir, ib in image_boxes)
                            and not any(_inside(line["bbox"], table["bbox"]) for line in native)):
                        tables.append(table)
        except (MalformedPDFException, OSError, TimeoutExpired, ValueError, OverflowError) as exc:
            warnings.append(f"OCR could not read this page ({type(exc).__name__}).")
        if not recognized and not native and not warnings:
            warnings.append("OCR returned no readable text.")
    elif mode == "off" and (visual_content or not native):
        warnings.append("OCR is off. Image content was not transcribed.")
    for index, table in enumerate(tables, 1):
        table["id"] = f"p{number}-t{index}"
    for line in native + recognized:
        for table in tables:
            if line["source"] == table.get("source", "text") and _inside(line["bbox"], table["bbox"]):
                line["table_id"] = table["id"]
                break
    lines = _reading_order(native + recognized, page.bbox[0], page.width)
    for index, line in enumerate(lines, 1):
        line["id"] = f"p{number}-l{index}"
    method = "mixed" if native and recognized else "text" if native else "ocr" if recognized else "unreadable"
    if not lines:
        warnings.append("No readable text on this page.")
    return {"number": number, "width": round(page.width, 2), "height": round(page.height, 2),
            "method": method, "lines": lines, "tables": tables, "warnings": warnings}


def read_pdf(path, *, password=None, ocr="auto", ocr_lang="eng", max_pages=None):
    """Read one PDF using one-based physical page numbers and top-left PDF coordinates."""
    if ocr == "force":
        ocr = "always"
    if ocr not in {"auto", "always", "off"}:
        raise ValueError("OCR mode must be auto, always or off.")
    if not re.fullmatch(r"[\w.-]+(?:\+[\w.-]+)*", ocr_lang) or ocr_lang.startswith("-"):
        raise ValueError("Invalid OCR language. Use a Tesseract language such as eng or chi_sim+eng.")
    if max_pages is not None and (type(max_pages) is not int or max_pages < 1):
        raise ValueError("max_pages must be a positive integer.")
    exe = shutil.which("tesseract") if ocr != "off" else None
    warnings = []
    try:
        with pdfplumber.open(Path(path), password=password, unicode_norm="NFC") as document:
            count = len(document.pages)
            if count == 0:
                warnings.append("The PDF contains no pages.")
            limit = min(count, max_pages) if max_pages is not None else count
            if limit < count:
                warnings.append(f"Read {limit} of {count} pages. Pages {limit + 1}–{count} were omitted.")
            pages = []
            for page in document.pages[:limit]:
                try:
                    pages.append(_read_page(page, ocr, exe, ocr_lang))
                except (PdfminerException, MalformedPDFException, ValueError, OverflowError, RecursionError) as exc:
                    pages.append({"number": page.page_number, "width": None, "height": None,
                                  "method": "unreadable", "lines": [], "tables": [],
                                  "warnings": [f"This page could not be decoded ({type(exc).__name__})."]})
                finally:
                    page.close()
    except PdfminerException as exc:
        if exc.args and isinstance(exc.args[0], PDFPasswordIncorrect):
            raise ValueError("Encrypted PDF: supply the correct password.") from exc
        raise ValueError("This PDF could not be parsed. It may be damaged or use unsupported encryption.") from exc
    return {"pages": pages, "page_count": count, "warnings": warnings}
