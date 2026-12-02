# Fieldwork Analytics

[中文指南](README.zh-CN.md)

Explore PDFs, conversion funnels, flight booking risk and stock price–volume relationships using local, reproducible tools.

**[PDF Atlas](pdf-atlas/) turns a PDF into source-linked charts and explanations.** Open its local upload page, select a report and follow a plotted value back to its original cell or sentence. [中文使用指南](pdf-atlas/README.zh-CN.md)

Why did conversion fall from **45% to 21%** when both customer segments improved? The six-row Funnel Audit example below lets you check the answer against the underlying SQL.

![Example outputs showing conversion-rate decomposition, stock price and volume analysis, and airline booking risk](docs/preview.png)

**See the reports without installing anything.** [Download the project ZIP](https://github.com/Curtain798/fieldwork-analytics/archive/refs/heads/main.zip), extract it, and open `funnel-audit/demo/report.html`, `seat-risk/demo/report.html`, or `volume-atlas/examples/report.html` in your browser.

## Try the conversion audit

From the project directory, with Python 3.10 or newer:

```sh
python demo.py
```

Open `build/funnel-audit/report.html`. Returning visitors converted at 80% before and 90% after, but their share of traffic dropped from 50% to 10%. The report attributes **+5.33 percentage points** to changes within segments and **−29.33 points** to the traffic mix. Together they explain the 24-point decline.

## Choose a project

| Tool | Question | What you get |
| --- | --- | --- |
| [PDF Atlas](pdf-atlas/) · Python | Which numbers in a PDF can be compared, and how does its author explain the changes? | A local upload app, source-linked charts, an author-claim map, numeric CSV and JSON evidence |
| [Funnel Audit](funnel-audit/) · Python + SQLite | Which segments explain a change in conversion? | A contribution table, a report, JSON evidence for an analyst or agent, and SQL to rerun against the saved database |
| [Seat Risk](seat-risk/) · Python | How many bookings maximize expected contribution under a limit on the chance of denying boarding? | A comparison of feasible booking limits, the chance of any denial, expected passengers bumped, and the effect of changing costs |
| [Volume Atlas](volume-atlas/) · R | How does the relationship between trading volume and daily returns change across price levels and time? | Rolling correlations, six price tiers, three volume bands, a heatmap and four CSV tables |

## Reproduce the other examples

```sh
python demo.py seat-risk --risk-limit 0.01
python demo.py volume-atlas
```

The Python tools use the standard library. Volume Atlas uses base R and can also run directly via `Rscript volume-atlas/run.R --out build/volume-atlas`. With both runtimes installed, `python demo.py all` rebuilds all three. On a machine where R is outside the system path, add `--rscript "path/to/Rscript"`. Use `--out` to select a different parent directory for the demo runner.

To use your own CSV, follow the input schema and column units in the individual project guide. The bundled examples use synthetic counts, flight scenarios and prices. The measured quantities and assumptions are documented alongside each result.

## Automated reports

The [workflow](.github/workflows/reports.yml) tests the three tools and rebuilds their examples on pushes and pull requests. In **Actions → Build analysis reports → Run workflow**, you can also enter a different denied-boarding probability limit, such as `0.005`. Download the **fieldwork-reports** artifact from the finished run to get the HTML reports and their underlying tables.

To run the same calculation tests locally:

```sh
python -m unittest discover -s funnel-audit -p "test_*.py"
python -m unittest discover -s seat-risk -p "test_*.py"
Rscript volume-atlas/tests.R
```

[MIT license](LICENSE)
