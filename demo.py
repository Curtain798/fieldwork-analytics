"""Reproduce the Fieldwork Analytics examples using only the standard library."""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PROJECTS = ("funnel-audit", "seat-risk", "volume-atlas")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", choices=(*PROJECTS, "all"), nargs="?", default="funnel-audit")
    parser.add_argument("--out", type=Path, default=Path("build"), help="Parent directory for project outputs")
    parser.add_argument("--rscript", default=os.environ.get("RSCRIPT", "Rscript"), help="Path to the Rscript executable")
    parser.add_argument("--risk-limit", type=float, help="Set the risk limit for all seat scenarios, e.g. 0.01")
    args = parser.parse_args()
    selected = PROJECTS if args.project == "all" else (args.project,)
    if args.risk_limit is not None:
        if "seat-risk" not in selected:
            parser.error("--risk-limit applies to seat-risk or all")
        if not 0 <= args.risk_limit <= 1:
            parser.error("--risk-limit must be a fraction between 0 and 1")
    if "volume-atlas" in selected and not shutil.which(args.rscript):
        parser.error("Volume Atlas requires R. Add Rscript to PATH or pass --rscript with its full path.")

    for project in selected:
        folder = ROOT / project
        out = args.out.resolve() / project
        if project == "funnel-audit":
            command = [sys.executable, folder / "funnel_audit.py", folder / "examples/funnel.csv",
                       "--baseline", "before", "--compare", "after"]
            report = "report.html"
        elif project == "seat-risk":
            command = [sys.executable, folder / "seat_risk.py", folder / "examples/scenarios.csv"]
            if args.risk_limit is not None:
                command.extend(["--risk-limit", str(args.risk_limit)])
            report = "report.html"
        else:
            command = [args.rscript, folder / "run.R", "--input", folder / "examples/market.csv"]
            report = "index.html"

        subprocess.run([*command, "--out", out], check=True)
        report_path = out / report
        if not report_path.is_file():
            raise SystemExit(f"Expected report missing: {report_path}")
        print(f"Open {report_path}", flush=True)


if __name__ == "__main__":
    main()
