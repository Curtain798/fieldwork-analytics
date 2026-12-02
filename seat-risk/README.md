# Seat Risk

How many bookings can a flight accept within a chosen probability of denied boarding? Compare a range of booking caps across multiple flight scenarios and inspect the economics behind each result. Runs offline with Python 3.10+ and its standard library.

## Run the example

From the **repository root**, run

```sh
python seat-risk/seat_risk.py seat-risk/examples/scenarios.csv --out build/seat-risk
```

Open `build/seat-risk/report.html` in a browser. Expand the tables under each chart to see all tested caps. Import `build/seat-risk/candidates.csv` into Excel, pandas or R. Choose a dedicated output directory. A rerun replaces both results together and rejects directories that also contain other files. A [sample report](demo/report.html) and its [84 candidate rows](demo/candidates.csv) are checked in for offline inspection.

The synthetic example tests 0–20 extra tickets per service and allows at most a 1% chance of any denied boarding. At 91.5% turnout the 152-seat flight selects 158 bookings. Raising turnout to 95% reduces the selected cap to 154. In a separate 74-seat example, raising the cost of disrupting one passenger reduces the cap from 77 to 76 even though both caps satisfy the risk limit.

Change the limit and search range for your own CSV using

```sh
python seat-risk/seat_risk.py my-flights.csv --risk-limit 0.005 --max-extra 12 --out build/stress-test
```

## Input contract

Supply a UTF-8 CSV with a header and one row per scenario. Two scenarios can represent the same flight under different assumptions. Give each a unique name. All money values within a scenario must use the same currency.

| Column | Meaning |
| --- | --- |
| `scenario` | Unique, nonempty label |
| `capacity` | Positive integer count of available passenger seats |
| `show_probability` | Probability that a ticket holder arrives, from 0 to 1 |
| `ticket_revenue` | Nonnegative ticket revenue retained for each booking, including no-shows |
| `bump_cost` | Nonnegative incremental cost per passenger denied boarding, including refunds, compensation and reaccommodation |

## How to read the result

For a cap of `n` sold tickets, the number of arriving passengers `X` follows a binomial distribution with common show probability `p`. Passenger arrivals are independent. With `C` seats, the flight incurs a denial when `X > C`. If a flight has 3 seats and 4 bookings, all four passengers must arrive for a denial to occur. At a show probability of 0.5, the flight risk is 6.25%.

| Output column | Calculation or interpretation |
| --- | --- |
| `bookings`, `extra` | Total accepted bookings and bookings above seat capacity |
| `risk` | Probability that at least one passenger is denied boarding |
| `expected_bumped` | Mean of `max(X − C, 0)` over repeated flights |
| `expected_empty` | Mean of `max(C − X, 0)` over repeated flights |
| `contribution` | `bookings × ticket_revenue − expected_bumped × bump_cost` |
| `feasible`, `selected` | Whether the cap meets the limit and whether the optimizer picked it |

The model assumes every booking up to the tested cap sells. Additional demand, alternative fare classes, correlated group arrivals and other operating costs fall outside the calculation. Flight risk and passenger-level risk use different denominators. The optimizer chooses the feasible cap with the largest expected contribution in the specified range and breaks an exact tie toward fewer bookings. A selected cap at the top of the range is a reason to test a larger range.

The implementation evaluates the binomial recurrence directly in floating point, without simulation. The tests compare its results with an exhaustive enumeration of all boarding outcomes for small flights, including certain arrival and certain no-show.

```sh
python -m unittest discover -s seat-risk -p "test_*.py" -v
```

## 中文速用

在仓库根目录运行上方第一条命令，然后打开生成的 `report.html`。每一行输入代表一种航班情景，`show_probability=0.915` 表示每位已订票乘客有 91.5% 的概率到场。`--risk-limit 0.01` 表示允许单个航班出现至少一人被拒载的概率最高为 1%。报告列出符合条件的各个订座上限，并选出预期收益贡献最高的一项。示例数据均为合成情景，可替换为自己的估计值。
