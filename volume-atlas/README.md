# Volume Atlas

Turn one instrument's daily close and trading volume into a rolling, six-tier map of price moves. The offline HTML report shows which price–volume groups had larger moves, how much data supports each cell, and how the volume–move correlation changed over time.

## Run the example

Use base R 4.1 or newer. From the repository root, run

```sh
Rscript volume-atlas/run.R --out build/volume
```

Open `build/volume/index.html` in a browser. A [prebuilt HTML report](examples/report.html) and the [synthetic example data](examples/market.csv) are included. The example has 361 prices, 360 daily returns and 19 complete 90-observation windows at a 15-observation step. Its prices, volumes and calendar are illustrative.

## Bring a CSV

```sh
Rscript volume-atlas/run.R --input my-market.csv --out build/my-market --window 90 --step 15
```

Supply one instrument per file, one row per observation. Use a consistent volume unit and a comparable close series throughout, with appropriate adjustments for splits or other corporate actions. The reader sorts dates and rejects duplicate dates, missing values or invalid required columns. Extra columns are ignored. Read input as UTF-8.

| Column | Format |
| --- | --- |
| `date` | Unique ISO date, for example `2024-04-02` |
| `close` | Finite price greater than zero |
| `volume` | Finite nonnegative trading volume |

The first price provides the previous close for the first return. A full window of 90 returns needs at least 91 prices. Consecutive rows define the return interval, so gaps can make an interval span several sessions. The window and step count observations. Trailing incomplete windows are omitted.

## Read the map

1. For each observation ending on day *t*, calculate the signed log return in percent as `100 × (log(close[t]) − log(close[t−1]))`. Its absolute value measures the size of that move.
2. Within each window, take five empirical sextile cutoffs of the previous closes and two tertile cutoffs of current-day volume. Classify each observation on both axes. All cutoffs use R's type-7 quantile. Values exactly on a cutoff enter the lower group, keeping ties together. Relative tiers can cover different price ranges from window to window.
3. For each of the 18 cells, record its count and median absolute return. Suppress the median if fewer than three observations fall in that cell. Across windows, display the median of the available cell medians. Each eligible window contributes one vote. The HTML table shows the number of eligible windows alongside every estimate.
4. Within each window and price tier, compute Pearson correlations of `log(1 + volume)` with both signed and absolute returns. Positive absolute-return correlation means larger moves tended to coincide with higher volume. Fewer than three observations or a constant variable yields a blank coefficient. Overlapping windows share observations. These descriptive associations support neither causal conclusions nor forecasts.

| Output | Contents |
| --- | --- |
| `index.html` | Self-contained heatmap, rolling correlation chart and sample coverage |
| `windows.csv` | Time bounds, price and volume cutoffs, full-window correlations |
| `tiers.csv` | Within-tier sample sizes and signed/absolute return correlations |
| `cells.csv` | Counts and median absolute returns for each window, tier and volume group |
| `summary.csv` | Median of eligible window medians and coverage for each heatmap cell |

Use a dedicated output folder. Rerunning the command replaces a previous Volume Atlas report in that folder. The CLI stops if it encounters unrelated files. Missing statistics in CSVs are empty fields.

## Verify

```sh
Rscript volume-atlas/tests.R
Rscript volume-atlas/examples/generate.R
```

The first command checks sample counts, cutoffs and ties, known correlations, window boundaries, sparse cells, invalid input and report regeneration. The second reconstructs the bundled CSV from deterministic formulas.

## 中文速读

这个项目把一只股票的日收盘价和成交量转为可复现的分层报告。运行上面的第一条命令，然后打开 `build/volume/index.html`。要换成自己的数据，只需提供 `date,close,volume` 三列。

默认每 90 个日收益构成一个窗口，每次向前移动 15 个观测。在每个窗口内，用前一日收盘价划分六个价阶，再用当日成交量的两个分位数划分低、中、高三档。热图中的百分数是各有效窗口内绝对日对数收益中位数的中位数，下面的分数显示有多少个窗口达到至少三个观测的要求。时间线展示成交量与涨跌幅度的同期相关性。演示行情为合成数据。
