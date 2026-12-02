"""Explain a two-period conversion change and export a replayable SQLite evidence pack."""

import argparse
import csv
import hashlib
import json
import math
import sqlite3
import tempfile
from fractions import Fraction
from pathlib import Path

from report import render_report


RECHECK = Path(__file__).with_name("recheck.sql")
FIELDS = {"row_id", "period", "segment", "visitors", "conversions"}
EFFECTS = ("within_pp", "mix_pp", "entry_exit_pp")
FILES = {"recheck.sql", "audit.sqlite", "segments.csv", "evidence.json", "report.html"}
VERSION = "funnel-audit/1"


def load_csv(db, path):
    digest = hashlib.sha256()

    def lines(source):
        for index, raw in enumerate(source):
            digest.update(raw)
            yield raw.decode("utf-8-sig" if index == 0 else "utf-8")

    db.execute("""CREATE TABLE observations (
        row_id TEXT PRIMARY KEY, period TEXT NOT NULL, segment TEXT NOT NULL,
        visitors INTEGER NOT NULL, conversions INTEGER NOT NULL, source_record INTEGER NOT NULL
    )""")
    with path.open("rb") as source:
        reader = csv.DictReader(lines(source), strict=True)
        if len(reader.fieldnames or []) != len(FIELDS) or set(reader.fieldnames) != FIELDS:
            raise ValueError("CSV headers must be row_id, period, segment, visitors, conversions (in any order)")
        count = 0
        for count, row in enumerate(reader, 1):
            if None in row or any(value is None or not value.strip() for value in row.values()):
                raise ValueError(f"CSV record {count}: empty or unexpected field")
            row = {key: value.strip() for key, value in row.items()}
            if not all(row[key].isascii() and row[key].isdecimal() for key in ("visitors", "conversions")):
                raise ValueError(f"CSV record {count}: counts must be non-negative integers")
            visitors, conversions = int(row["visitors"]), int(row["conversions"])
            if conversions > visitors or visitors > 2**63 - 1:
                raise ValueError(f"CSV record {count}: require 0 <= conversions <= visitors <= 2^63-1")
            try:
                db.execute("INSERT INTO observations VALUES (?, ?, ?, ?, ?, ?)",
                           (row["row_id"], row["period"], row["segment"], visitors, conversions, count))
            except sqlite3.IntegrityError as exc:
                raise ValueError(f"CSV record {count}: duplicate row_id {row['row_id']!r}") from exc
    return {"sha256": digest.hexdigest(), "input_rows": count}


def create_evidence(db, source, baseline, comparison, sql):
    if baseline == comparison:
        raise ValueError("Choose two distinct period labels")
    db.execute("CREATE TABLE periods (side TEXT PRIMARY KEY, label TEXT UNIQUE NOT NULL)")
    periods = {}
    for side, label in (("baseline", baseline), ("comparison", comparison)):
        db.execute("INSERT INTO periods VALUES (?, ?)", (side, label))
        n, visitors, conversions = db.execute(
            "SELECT COUNT(*), SUM(visitors), SUM(conversions) FROM observations WHERE period = ?", (label,)
        ).fetchone()
        if not n:
            raise ValueError(f"Period {label!r} has no input records")
        if not visitors:
            raise ValueError(f"Period {label!r} has zero total visitors; its conversion rate is undefined")
        periods[side] = {"label": label, "rows": n, "visitors": visitors, "conversions": conversions,
                         "rate": conversions / visitors}

    base, comp = periods["baseline"], periods["comparison"]
    change = 100 * (Fraction(comp["conversions"], comp["visitors"])
                    - Fraction(base["conversions"], base["visitors"]))
    totals = {key: Fraction(0) for key in EFFECTS}
    segments = []
    directions = []
    for sql_row in db.execute(sql):
        row = dict(sql_row)
        bv, cv = row["base_visitors"], row["comp_visitors"]
        br = Fraction(row["base_conversions"], bv) if bv else None
        cr = Fraction(row["comp_conversions"], cv) if cv else None
        bw, cw = Fraction(bv, base["visitors"]), Fraction(cv, comp["visitors"])
        within = mix = entry_exit = Fraction(0)
        if bv and cv:
            status = "continuing"
            within = 50 * (bw + cw) * (cr - br)
            mix = 50 * (br + cr) * (cw - bw)
            directions.append((cr > br) - (cr < br))
        elif cv:
            status, entry_exit = "entered", 100 * cw * cr
        elif bv:
            status, entry_exit = "exited", -100 * bw * br
        else:
            status = "inactive"
        terms = dict(zip(EFFECTS, (within, mix, entry_exit)))
        checks = dict(terms, change_pp=sum(terms.values()))
        for key, exact in checks.items():
            if not math.isclose(row[key], float(exact), abs_tol=1e-10, rel_tol=1e-12):
                raise ArithmeticError(f"SQL and exact calculation disagree for {row['segment']!r}, {key}")
            row[key] = float(exact)
        for key in EFFECTS:
            totals[key] += terms[key]
        row["status"] = status
        segments.append(row)
    if sum(totals.values()) != change:
        raise ArithmeticError("Segment contributions do not reconcile to the observed change")
    strict_reversal = len(directions) >= 2 and len(directions) == sum(
        row["status"] != "inactive" for row in segments
    ) and ((change < 0 and all(d == 1 for d in directions)) or
           (change > 0 and all(d == -1 for d in directions)))
    return {
        "schema_version": VERSION,
        "source": source,
        "periods": periods,
        "effects": {**{key: float(value) for key, value in totals.items()}, "change_pp": float(change)},
        "checks": {"exact_reconciliation": True, "sql_replay_agrees": True, "strict_simpson_reversal": strict_reversal},
        "units": {"rate_and_weight": "fraction", "effects": "percentage points"},
        "segments": segments,
    }


def build_bundle(source, baseline, comparison, output):
    """Generate and verify every artifact before replacing a prior complete run."""
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    lock = output.with_name(f".{output.name}.funnel-lock")
    try:
        lock.mkdir()
    except FileExistsError as exc:
        raise ValueError(f"A writer holds {lock}. If a previous run stopped, verify it has exited before removing that empty lock directory.") from exc
    try:
        with tempfile.TemporaryDirectory(prefix=".funnel-build-", dir=output.parent) as temporary:
            stage = Path(temporary) / "new"
            stage.mkdir()
            sql = RECHECK.read_text(encoding="utf-8")
            db = sqlite3.connect(stage / "audit.sqlite")
            db.row_factory = sqlite3.Row
            try:
                with db:
                    source_info = load_csv(db, Path(source))
                    evidence = create_evidence(db, source_info, baseline, comparison, sql)
            finally:
                db.close()
            (stage / "recheck.sql").write_text(sql, encoding="utf-8")
            (stage / "evidence.json").write_text(
                json.dumps(evidence, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
            )
            with (stage / "segments.csv").open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(file, fieldnames=evidence["segments"][0].keys())
                writer.writeheader()
                writer.writerows(evidence["segments"])
            (stage / "report.html").write_text(render_report(evidence), encoding="utf-8")
            previous = Path(temporary) / "previous"
            if output.exists():
                if not output.is_dir():
                    raise ValueError(f"Output path is a file: {output}")
                entries = {item.name for item in output.iterdir()}
                if entries:
                    message = "Choose an empty output directory or a previous complete Funnel Audit output"
                    if entries != FILES or not all((output / name).is_file() for name in FILES):
                        raise ValueError(message)
                    old_evidence = json.loads((output / "evidence.json").read_text(encoding="utf-8"))
                    if not isinstance(old_evidence, dict) or old_evidence.get("schema_version") != VERSION:
                        raise ValueError(message)
                output.rename(previous)
            try:
                stage.rename(output)
            except OSError:
                if previous.exists():
                    previous.rename(output)
                raise
        return evidence
    finally:
        lock.rmdir()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path, help="UTF-8 funnel counts CSV")
    parser.add_argument("--baseline", required=True, help="exact baseline period label")
    parser.add_argument("--compare", required=True, help="exact comparison period label")
    parser.add_argument("--out", type=Path, required=True, help="report directory")
    args = parser.parse_args()
    try:
        result = build_bundle(args.csv, args.baseline, args.compare, args.out)
    except (ValueError, OSError, sqlite3.Error, ArithmeticError, csv.Error) as error:
        parser.exit(2, f"Funnel Audit: {error}\n")
    print(f"Conversion change {result['effects']['change_pp']:+.2f} pp | {args.out / 'report.html'}")


if __name__ == "__main__":
    main()
