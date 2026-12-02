"""Coordinate document reading, analysis, citation checks and data export."""

import csv
import hashlib
import io
import math
import tempfile
from pathlib import Path

from . import __version__
from .connections import connect_evidence
from .outline import document_outline
from .numbers import analyze_numbers
from .reader import read_pdf
from .relations import analyze_relations


def _source_index(pages):
    index = {}
    for page in pages:
        number = page["number"]
        for line in page["lines"]:
            index[line["id"]] = (number, line.get("confidence"))
        for table in page["tables"]:
            index[table["id"]] = (number, table.get("confidence"))
            for r, row in enumerate(table["rows"], 1):
                for c in range(1, len(row) + 1):
                    index[f"{table['id']}-r{r}-c{c}"] = (number, table.get("confidence"))
    return index


def _review(pages, numbers, relations):
    sources = _source_index(pages)
    warnings = list(numbers.get("warnings", []))

    def traceable(key, page, require_confidence=False):
        location = sources.get(key)
        if location is None or location[0] != page:
            return False
        confidence = location[1]
        return not require_confidence or confidence is None or confidence >= 70

    facts = [f for f in numbers["facts"] if traceable(f["source_id"], f["page"])]
    if len(facts) < len(numbers["facts"]):
        warnings.append("Some numeric candidates lacked a resolvable source and were omitted.")
    charts = []
    by_id = {f["id"]: f for f in facts}

    def verified_point(point, unit):
        fact = by_id.get(point.get("fact_id"))
        value = point["value"]
        return (fact is not None and isinstance(value, (int, float)) and math.isfinite(value)
                and fact["value"] == value and fact["unit"] == unit
                and fact["source_id"] == point["source_id"] and fact["page"] == point["page"]
                and all(traceable(point[k], point["page"], True)
                        for k in ("header_source_id", "label_source_id", "unit_source_id") if point.get(k))
                and all(traceable(key, point["page"], True) for key in point.get("header_source_ids", ()))
                and traceable(point["source_id"], point["page"], True))

    for chart in numbers["charts"]:
        points = chart["points"]
        if len(points) >= 2 and all(verified_point(p, chart["unit"]) for p in points):
            charts.append(chart)
        else:
            warnings.append(f"Chart withheld after evidence or OCR confidence checks: {chart['title']}")
    accepted = [r for r in relations if r["source_ids"] and all(
        traceable(key, r["page"], True) for key in r["source_ids"])]
    if len(accepted) != len(relations):
        warnings.append("Some text relationships were withheld after citation or OCR confidence checks.")
    return facts, charts, accepted, warnings


def analyze_pdf(path, *, ocr="auto", ocr_lang="eng", max_pages=None, password=None, display_name=None):
    """Analyze a private snapshot so the fingerprint and evidence describe the same bytes."""
    path = Path(path)
    name = Path(str(display_name or path.name).replace("\\", "/")).name
    digest = hashlib.sha256()
    with tempfile.TemporaryDirectory(prefix="pdf-atlas-input-") as tmp:
        snapshot = Path(tmp) / "input.pdf"
        with path.open("rb") as source, snapshot.open("wb") as dest:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                dest.write(block)
                digest.update(block)
        readout = read_pdf(snapshot, password=password, ocr=ocr, ocr_lang=ocr_lang, max_pages=max_pages)
    pages = readout["pages"]
    numbers = analyze_numbers(pages)
    facts, charts, relations, warnings = _review(pages, numbers, analyze_relations(pages))
    return {
        "schema_version": "pdf-atlas/1",
        "agent_version": __version__,
        "title": Path(name).stem,
        "filename": name,
        "sha256": digest.hexdigest(),
        "settings": {"ocr": ocr, "ocr_lang": ocr_lang, "max_pages": max_pages},
        "page_count": readout["page_count"],
        "pages": pages,
        "facts": facts,
        "charts": charts,
        "relations": relations,
        "connections": connect_evidence(charts, relations),
        "outline": document_outline(pages),
        "warnings": list(dict.fromkeys(readout.get("warnings", []) + warnings)),
    }


def numbers_csv(data):
    """Export values with full-text evidence, guarding text cells opened in spreadsheets."""
    out = io.StringIO(newline="")
    fields = ("id", "page", "source_id", "raw", "value", "unit", "role", "quote")
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    for fact in data["facts"]:
        row = {key: fact.get(key, "") for key in fields}
        for key, value in row.items():
            if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
                row[key] = "'" + value
        writer.writerow(row)
    return out.getvalue()
