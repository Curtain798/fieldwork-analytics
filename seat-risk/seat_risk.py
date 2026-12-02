"""Compare booking limits under an independent-passenger binomial show-up model."""

import argparse
import csv
import hashlib
import math
import os
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path


@dataclass(frozen=True)
class Scenario:
    name: str
    capacity: int
    show_probability: float
    ticket_revenue: float
    bump_cost: float


@dataclass(frozen=True)
class Candidate:
    bookings: int
    extra: int
    risk: float
    expected_bumped: float
    expected_empty: float
    contribution: float
    feasible: bool
    selected: bool = False


INPUT_FIELDS = ("scenario", "capacity", "show_probability", "ticket_revenue", "bump_cost")
OUTPUT_FIELDS = ("scenario", "bookings", "extra", "risk", "expected_bumped", "expected_empty",
                 "contribution", "feasible", "selected")


def read_scenarios(path):
    scenarios = []
    names = set()
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        missing = [field for field in INPUT_FIELDS if field not in fields]
        if missing:
            raise ValueError(f"CSV needs column(s) {', '.join(missing)}")
        if len(set(fields)) != len(fields):
            raise ValueError("CSV has duplicate column headers")
        for row in reader:
            try:
                if None in row or any(row[key] is None for key in INPUT_FIELDS):
                    raise ValueError("row length does not match the header")
                name = row["scenario"].strip()
                if not name or name in names:
                    raise ValueError("scenario names must be nonempty and unique")
                scenario = Scenario(name, int(row["capacity"]), float(row["show_probability"]),
                                    float(row["ticket_revenue"]), float(row["bump_cost"]))
                if scenario.capacity < 1:
                    raise ValueError("capacity must be a positive integer")
                if not 0 <= scenario.show_probability <= 1:
                    raise ValueError("show_probability must lie between 0 and 1")
                for key in ("ticket_revenue", "bump_cost"):
                    value = getattr(scenario, key)
                    if not math.isfinite(value) or value < 0:
                        raise ValueError(f"{key} must be finite and nonnegative")
                scenarios.append(scenario)
                names.add(name)
            except ValueError as exc:
                raise ValueError(f"CSV line {reader.line_num}: {exc}") from exc
    if not scenarios:
        raise ValueError("CSV needs at least one scenario")
    return scenarios


def evaluate(scenario, risk_limit, max_extra):
    """Evaluate C through C+max_extra, adding one Bernoulli booking at a time."""
    capacity = scenario.capacity
    probability = scenario.show_probability
    # Track log Pr(X_n = C) so a tiny initial mass may later recover from underflow.
    log_mass = capacity * math.log(probability) if probability > 0 else -math.inf
    risk = bumped = 0.0
    candidates = []
    for extra in range(max_extra + 1):
        bookings = capacity + extra
        contribution = bookings * scenario.ticket_revenue - bumped * scenario.bump_cost
        if not math.isfinite(contribution):
            raise ValueError(f"monetary values exceed numeric range for {scenario.name!r}")
        feasible = risk <= risk_limit or math.isclose(risk, risk_limit, rel_tol=1e-13)
        if risk_limit == 0 and extra > 0 and probability > 0:
            feasible = False
        # E[empty] = C - E[X_n] + E[(X_n-C)+].
        empty = max(0.0, capacity - bookings * probability + bumped)
        candidates.append(Candidate(bookings, extra, risk, bumped, empty, contribution, feasible))
        if extra == max_extra:
            break
        mass = min(1.0, math.exp(log_mass))
        # A show-up bumps someone when the plane is already full. It creates a
        # new denial event only when the previous show-up count equals capacity.
        bumped += probability * min(1.0, risk + mass)
        risk = min(1.0, risk + probability * mass)
        if probability < 1:
            log_mass += math.log((bookings + 1) / (extra + 1)) + math.log1p(-probability)
        else:
            log_mass = -math.inf
    # max() preserves the first (smallest) booking cap in an exact tie.
    best = max((c for c in candidates if c.feasible), key=lambda c: c.contribution)
    candidates[best.extra] = replace(best, selected=True)
    return candidates


def write_results(path, results):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=OUTPUT_FIELDS)
        writer.writeheader()
        for name, rows in results.items():
            for entry in rows:
                writer.writerow({"scenario": name, **vars(entry)})


FILES = ("candidates.csv", "report.html")


def check_result_directory(path):
    if path.is_symlink() or not path.is_dir():
        raise ValueError(f"expected a dedicated result directory: {path}")
    for entry in path.iterdir():
        if entry.name not in FILES or entry.is_symlink() or not entry.is_file():
            raise ValueError(f"output directory contains an unrelated item: {entry}")


@contextmanager
def publish_lock(target):
    # Closing the file releases the OS lock, including after abrupt termination.
    directory = Path(tempfile.gettempdir()) / "fieldwork-seat-risk-locks"
    directory.mkdir(exist_ok=True)
    key = hashlib.sha256(os.fsencode(os.path.normcase(str(target)))).hexdigest()
    with (directory / key).open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError(f"another process may be publishing to {target}") from exc
        yield


def publish_results(target, results, html):
    if target.is_symlink():
        raise ValueError("choose a dedicated output directory instead of a symbolic link")
    target = target.resolve()
    target.parent.mkdir(parents=True, exist_ok=True)
    # A directory rename installs both files together. A fixed backup also lets
    # the next invocation recover if the process died between the two renames.
    transaction = target.with_name(f".{target.name}.seat-risk-transaction")
    with publish_lock(target):
        if target.exists():
            check_result_directory(target)
        with tempfile.TemporaryDirectory(prefix=".seat-risk-", dir=target.parent) as tmp:
            if transaction.exists() or transaction.is_symlink():
                finish_transaction(target, transaction, Path(tmp) / "recovered")
            staged = Path(tmp) / "new"
            staged.mkdir()
            write_results(staged / FILES[0], results)
            (staged / FILES[1]).write_text(html, encoding="utf-8")
            if not target.exists():
                staged.rename(target)
                return
            prepared = Path(tmp) / "transaction"
            prepared.mkdir()
            (prepared / "format").write_bytes(b"seat-risk-v1")
            prepared.rename(transaction)
            try:
                target.rename(transaction / "previous")
                staged.rename(target)
            finally:
                finish_transaction(target, transaction, Path(tmp) / "finished")


def finish_transaction(target, transaction, discarded):
    marker = transaction / "format"
    if (transaction.is_symlink() or not transaction.is_dir() or marker.is_symlink()
            or not marker.is_file() or marker.read_bytes() != b"seat-risk-v1"
            or any(p.name not in {"format", "previous"} for p in transaction.iterdir())):
        raise ValueError(f"reserved transaction location is already in use: {transaction}")
    previous = transaction / "previous"
    if previous.exists() or previous.is_symlink():
        check_result_directory(previous)
        if not target.exists():
            previous.rename(target)
    transaction.rename(discarded)


def main():
    from report import render_report

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="UTF-8 scenario CSV")
    parser.add_argument("--out", type=Path, default=Path("seat-risk-output"),
                        help="output directory (default: seat-risk-output)")
    parser.add_argument("--risk-limit", type=float, default=0.01,
                        help="maximum probability of any denial (default: 0.01)")
    parser.add_argument("--max-extra", type=int, default=20,
                        help="maximum extra bookings to examine (default: 20)")
    args = parser.parse_args()
    if not 0 <= args.risk_limit <= 1:
        parser.error("--risk-limit must lie between 0 and 1")
    if args.max_extra < 0:
        parser.error("--max-extra must be nonnegative")
    try:
        scenarios = read_scenarios(args.input)
        results = {s.name: evaluate(s, args.risk_limit, args.max_extra) for s in scenarios}
        outputs = [args.out / filename for filename in FILES]
        if args.input.resolve() in [path.resolve() for path in outputs]:
            raise ValueError("choose an output directory that does not overwrite the input file")
        html = render_report(scenarios, results, args.risk_limit, args.max_extra)
        publish_results(args.out, results, html)
    except (csv.Error, OSError, ValueError, OverflowError) as exc:
        parser.exit(2, f"seat-risk: {exc}\n")
    print(f"{len(scenarios)} scenario(s), {sum(map(len, results.values()))} candidate(s).")
    print(f"Report: {outputs[1]}\nData:   {outputs[0]}")


if __name__ == "__main__":
    main()
