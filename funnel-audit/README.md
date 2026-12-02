# Funnel Audit

Did conversion fall because people converted less often, or because a larger share of visitors came from a lower-converting segment? Compare two periods of funnel counts and get a self-contained report, a machine-readable explanation and a SQLite database for replay.

## Run the example

Run this command from the repository root with Python 3.10+ and its standard library.

```sh
python funnel-audit/funnel_audit.py funnel-audit/examples/funnel.csv --baseline before --compare after --out build/funnel-audit
```

Open `build/funnel-audit/report.html` in a browser. A [completed example](demo/report.html) is included for offline viewing. On the synthetic data, overall conversion drops from 45% to 21% even though both visitor segments improve.

| Segment | Before | After | Traffic share before → after |
|---|---:|---:|---:|
| New | 10/100 = 10% | 24/180 ≈ 13.33% | 50% → 90% |
| Returning | 80/100 = 80% | 18/20 = 90% | 50% → 10% |

At the average traffic weights, within-segment improvements contribute **+5.33 percentage points**. The shift in traffic mix contributes **−29.33 points**, giving an overall change of **−24 points**.

## Bring your own counts

Provide one UTF-8 CSV with the following five headers in any order. Each row should represent a distinct batch of eligible visitors and their conversions. Within each period, use mutually exclusive segments and the same eligibility and conversion definitions.

| Column | Meaning |
|---|---|
| `row_id` | Unique source record ID across the file. Repeated IDs stop the run. |
| `period` | Period label. Pass the two selected labels to the CLI. |
| `segment` | Stable, case-sensitive segment label across periods. |
| `visitors` | Non-negative integer count of eligible visitors. |
| `conversions` | Non-negative integer count of visitors who converted, up to `visitors`. |

Distinct row IDs for the same segment and period are added. The input owner must ensure that these batches do not count the same visitors twice. Missing periods and zero total visitors stop the run. An absent segment has zero *observed* traffic. Confirm that source coverage is complete before interpreting an entry or exit. In `segments.csv`, the row counts distinguish a recorded zero from an absent observation. An undefined conversion rate appears as a blank CSV cell or JSON `null`.

## Reproduce a finding

| Output | Use |
|---|---|
| `report.html` | Standalone browser report with total and segment-level counts. |
| `evidence.json` | An agent or dashboard can read `periods`, `effects`, `segments`, `checks` and the input file’s SHA-256. |
| `segments.csv` | Per-segment counts, weights, rates and contributions. Rates and weights are fractions. Each `_pp` column uses percentage points. |
| `audit.sqlite`, `recheck.sql` | All input records and the exact aggregation and decomposition query executed by the CLI. The database retains records from unselected periods too. |

The optional SQLite command-line program can replay the query from the output directory.

```sh
sqlite3 -header -column audit.sqlite ".read recheck.sql"
```

This query traces the “Returning” segment back to its source record IDs.

```sql
SELECT row_id, source_record, period, visitors, conversions
FROM observations
WHERE segment = 'Returning'
ORDER BY source_record;
```

For a continuing segment, let `w₀, w₁` be its shares of visitors and `r₀, r₁` its conversion rates. The within-segment contribution in percentage points is `50 × (w₀ + w₁) × (r₁ − r₀)`. The traffic-mix contribution is `50 × (r₀ + r₁) × (w₁ − w₀)`. For an entering segment the whole contribution is `100 × w₁ × r₁`, and for an exiting segment it is `−100 × w₀ × r₀`. Inactive segments contribute zero. The CLI rechecks SQL results using exact integer fractions and verifies that all terms sum to the observed change before publishing the report.

The strict Simpson reversal flag requires at least two continuing segments, a strict change in the same direction for every active segment, and an overall change in the opposite direction. This is descriptive evidence. A campaign attribution or causal claim needs additional data.

## 中文速读

当总转化率下跌时，这个工具帮你分清是各客群自身表现变化，还是流量更多地流向了低转化客群。使用上面的命令即可运行。示例中，新客和回访客转化率都上升，但新客流量占比从 50% 升到 90%，总转化率因此从 45% 降到 21%。

替换 CSV 后，用 `--baseline` 和 `--compare` 指定两个时期。网页报告适合阅读，`evidence.json` 可交给分析 Agent，`audit.sqlite` 与 `recheck.sql` 用来核对每项数值。新出现或退出的客群单独列入 `entry_exit_pp`。缺少整期数据或整期访客数为零时，程序会指出原因并停止。

## Tests

```sh
python -m unittest discover -s funnel-audit -p "test_*.py"
```
