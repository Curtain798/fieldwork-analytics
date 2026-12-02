# PDF Atlas

[中文使用指南](README.zh-CN.md) · [Example PDF](examples/quarterly-brief.pdf) · [Verification runs](https://github.com/Curtain798/fieldwork-analytics/actions/workflows/pdf-atlas.yml)

Drop a PDF into a local browser window to turn its tables, numbers and written explanations into a report. Click a plotted value to see its original cell or sentence. When a stated explanation names the same metric and period as a chart and its direction agrees with the values, the report puts the claim beside the measured change.

![PDF Atlas example with a quarterly series and linked evidence](examples/preview.png)

To inspect an actual report without installing anything, extract the project ZIP and open `pdf-atlas/examples/quarterly-report.zh.html` locally. The CLI can regenerate the same report in English with `--language en`.

## Try it

Download and extract the [project ZIP](https://github.com/Curtain798/fieldwork-analytics/archive/refs/heads/main.zip). On Windows with Python 3.10+ installed, double-click **start-windows.cmd** in the **pdf-atlas** directory. The first launch installs the parser in a dedicated virtual environment. Select **quarterly-brief.pdf** from **examples** to try it.

On macOS, Linux or Windows, run these commands from the **pdf-atlas** directory in your Python environment:

```sh
python -m pip install .
python -m pdfatlas serve --open
```

The interface runs at `http://127.0.0.1:8765`. It accepts one document at a time and offers HTML, CSV and JSON downloads. The browser defaults to the first 100 pages and allows up to 1,000 pages and 32 MiB per upload. The CLI reads all pages by default. Installation downloads the dependencies. Analysis runs locally without an API key. Saved reports and JSON include extracted source text.

## Run it from a script

```sh
python -m pdfatlas examples/quarterly-brief.pdf --out build/example
python -m pdfatlas "your report.pdf" --out build/my-report --language zh
python -m pdfatlas "scanned report.pdf" --out build/scan --ocr auto --ocr-lang chi_sim+eng
python -m pdfatlas "encrypted report.pdf" --ask-password --out build/private
```

Use `--max-pages 20` for an explicitly limited review, `--ocr off` to read only native text, or `--ocr always` to request OCR even on pages with native text. OCR requires the **Tesseract** executable on your PATH and the language data selected in the command. Check your installed models with `tesseract --list-langs`. Text PDFs work without Tesseract. [Tesseract installation and language data](https://tesseract-ocr.github.io/tessdoc/Installation.html)

| Output | What it contains |
| --- | --- |
| `report.html` | Offline charts, text relationship diagrams, evidence links and page-level limitations. Open directly in a browser. |
| `numbers.csv` | Extracted numeric records, their roles and units, original notation, page and quoted context. |
| `evidence.json` | Input SHA-256, analysis settings, page text, bounding boxes, table cells, numeric facts, chart points, author claims and links between claims and measurements. |

## How to read the example

The first page reports quarterly revenue in **USD thousands**. The source cells are **120, 150 and 132**. PDF Atlas retains those raw entries and plots **120,000, 150,000 and 132,000 USD**. The report connects the Q2 increase to the author's demand explanation and links to the two cells and the sentence. The figures verify the increase. Establishing its cause would require additional evidence. A separate chart tracks orders, and Chinese prose on page 2 supplies the complaint rate for two years.

## What becomes a chart

- The reader looks for native text and ruled tables, checks repeated alignment for borderless tables, and can turn to OCR on image content. It can resolve two-level headers from cell bounds and high-confidence aligned scans from OCR geometry. Every page reports the reading method and any limitations.
- The number analysis distinguishes reported measures from periods, identifiers and other numeric mentions. It checks units, currencies, scales and labels before plotting a series. Unresolved candidates stay visible for review.
- The text analysis looks for explicit causal, conditional, contrast and sequence constructions in English and Chinese. It retains the original phrasing and page references. Recognizable numbered headings also form a navigable outline for qualitative documents.
- Before export, each plotted point must resolve to the same value, unit, numeric record and source location. A combined explanation also needs a compatible metric, period and numerical direction.

Handwriting, unconventional layouts, complex merged tables and image-only figures can produce partial evidence. OCR labels in a chart image do not recover the underlying series. The report can legitimately contain zero charts. Review flagged pages against the original PDF.

## Verify or contribute

```sh
python -m pip install '.[test]'
python -m unittest discover -s tests -v
```

The [workflow](../.github/workflows/pdf-atlas.yml) exercises a real OCR engine on synthetic scans, runs the document and interface tests, then uploads a rebuilt example. The repository includes the [reproducible fixture generator](examples/make_example.py). [MIT license](../LICENSE)
