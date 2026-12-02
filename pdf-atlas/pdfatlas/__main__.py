"""Analyze a PDF or start the local browser interface."""

import argparse
import getpass
import sys
from pathlib import Path


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "serve":
        parser = argparse.ArgumentParser(prog="pdf-atlas serve", description="Open a local PDF analysis service.")
        parser.add_argument("--port", type=int, default=8765)
        parser.add_argument("--open", action="store_true", help="Open the upload page in the default browser")
        args = parser.parse_args(argv[1:])
        if not 1 <= args.port <= 65535:
            parser.error("Port must be between 1 and 65535.")
        from .web import serve
        try:
            serve(port=args.port, open_browser=args.open)
        except OSError as exc:
            parser.exit(2, f"PDF Atlas: {exc}\n")
        return
    parser = argparse.ArgumentParser(prog="pdf-atlas", description="Build charts and text relationship maps from a PDF.",
                                     epilog="For a local upload interface run: pdf-atlas serve")
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--out", type=Path, help="Report directory (default: <input-stem>-atlas under the current directory)")
    parser.add_argument("--ocr", choices=("auto", "off", "always"), default="auto")
    parser.add_argument("--ocr-lang", default="eng", help="Installed Tesseract language codes, e.g. chi_sim+eng")
    parser.add_argument("--max-pages", type=int, help="Analyze only the first N pages (default: all)")
    parser.add_argument("--ask-password", action="store_true", help="Prompt privately for the PDF's opening password")
    parser.add_argument("--language", choices=("en", "zh"), help="Report interface language (default: automatic)")
    args = parser.parse_args(argv)
    if args.max_pages is not None and args.max_pages < 1:
        parser.error("--max-pages must be a positive integer.")
    if not args.pdf.is_file():
        parser.error(f"PDF file not found: {args.pdf}")
    from .pipeline import analyze_pdf
    from .output import write_bundle
    password = getpass.getpass("PDF password: ") if args.ask_password else None
    try:
        data = analyze_pdf(args.pdf, ocr=args.ocr, ocr_lang=args.ocr_lang, max_pages=args.max_pages, password=password)
        out = write_bundle(data, args.out or Path(f"{args.pdf.stem}-atlas"), language=args.language)
    except (ValueError, OSError, RuntimeError) as exc:
        parser.exit(2, f"PDF Atlas: {exc}\n")
    print(f"{len(data['pages'])}/{data['page_count']} pages, {len(data['facts'])} numeric records, "
          f"{len(data['charts'])} charts, {len(data['relations'])} text relationships.")
    print(f"Report: {out / 'report.html'}")


if __name__ == "__main__":
    main()
