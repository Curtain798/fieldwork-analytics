"""Publish the three report files as a single generation."""

import hashlib
import json
import os
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path

from .pipeline import numbers_csv
from .report import render_report


FILES = {"report.html", "evidence.json", "numbers.csv"}


def _owned(path):
    if path.is_symlink() or not path.is_dir():
        return False
    entries = list(path.iterdir())
    if not entries:
        return True
    if {p.name for p in entries} != FILES or any(p.is_symlink() or not p.is_file() for p in entries):
        return False
    try:
        data = json.loads((path / "evidence.json").read_text(encoding="utf-8"))
        return isinstance(data, dict) and data.get("schema_version") == "pdf-atlas/1"
    except (OSError, ValueError):
        return False


@contextmanager
def _lock(target):
    directory = Path(tempfile.gettempdir()) / "fieldwork-pdf-atlas-locks"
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
            raise ValueError(f"Another process is writing to {target}.") from exc
        yield


def write_bundle(data, target, language=None):
    target = Path(target)
    if target.is_symlink():
        raise ValueError("Choose a dedicated output directory instead of a symbolic link.")
    target = target.resolve()
    if target == target.parent or target == Path.cwd().resolve():
        raise ValueError("Choose a dedicated report subdirectory.")
    target.parent.mkdir(parents=True, exist_ok=True)
    previous = target.with_name(f".{target.name}.pdf-atlas-previous")
    with _lock(target):
        if target.exists() and not _owned(target):
            raise ValueError(f"Output directory already contains unrelated files: {target}")
        if previous.exists() or previous.is_symlink():
            if not _owned(previous) or not (previous / "evidence.json").is_file():
                raise ValueError(f"Reserved backup path already exists: {previous}")
            if target.exists():
                shutil.rmtree(previous)
            else:
                previous.rename(target)
        with tempfile.TemporaryDirectory(prefix=".pdf-atlas-", dir=target.parent) as tmp:
            stage = Path(tmp) / "new"
            stage.mkdir()
            (stage / "report.html").write_text(render_report(data, language=language), encoding="utf-8")
            (stage / "evidence.json").write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
            (stage / "numbers.csv").write_bytes(numbers_csv(data).encode("utf-8-sig"))
            if target.exists():
                if any(target.iterdir()):
                    target.rename(previous)
                else:
                    target.rmdir()
            try:
                stage.rename(target)
            except OSError:
                if previous.exists() and not target.exists():
                    previous.rename(target)
                raise
            if previous.exists():
                shutil.rmtree(previous)
    return target
