"""Render the seat-risk analysis as a portable, self-contained HTML report."""

from html import escape
from math import ceil, floor, log10


STYLE = """
:root { color-scheme: light; --ink: #172a36; --muted: #4c6069; --paper: #f3f5f2;
  --line: #cbd5d3; --teal: #006b68; --amber: #965610; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--paper); color: var(--ink);
  font: 16px/1.55 "Atkinson Hyperlegible Next", Arial, sans-serif; }
main { max-width: 1140px; margin: auto; padding: 0 32px 48px; }
header { padding: 36px 0 26px; border-top: 6px solid var(--teal); }
.brand { color: var(--teal); font-size: .83rem; font-weight: 750; letter-spacing: .12em;
  text-transform: uppercase; }
h1, h2, h3, p, figure, dl { margin: 0; }
h1, h2 { font-family: "Source Sans 3", Arial, sans-serif; line-height: 1.12; }
h1 { font-size: clamp(2.35rem, 6vw, 3.9rem); letter-spacing: -.055em; margin: 9px 0 12px; }
header p, .note, figcaption, .model p { color: var(--muted); }
.settings { display: flex; flex-wrap: wrap; gap: 12px 32px; border-block: 1px solid var(--line);
  padding: 12px 0; margin-top: 24px; font-size: .89rem; }
.settings b { margin-right: 5px; }
section { margin: 18px 0 32px; }
h2 { font-size: clamp(1.48rem, 3vw, 2rem); letter-spacing: -.035em; margin-bottom: 13px; }
h3 { font-size: 1rem; margin-bottom: 5px; }
.frame, article { background: white; border: 1px solid var(--line); border-radius: 12px; }
.scroll { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; font-size: .9rem; }
th, td { padding: 11px 15px; white-space: nowrap; text-align: right; }
thead { background: #e9efed; }
th { font-size: .82rem; }
tbody tr + tr { border-top: 1px solid #e2e8e6; }
th:first-child, td:first-child { text-align: left; }
td.name { white-space: normal; overflow-wrap: anywhere; min-width: 9rem; font-weight: 650; }
.note { font-size: .86rem; margin-top: 9px; }
article { margin-top: 14px; padding: 24px; }
article h2 { overflow-wrap: anywhere; }
.metrics { display: grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: 12px;
  border-block: 1px solid var(--line); margin: 16px 0 20px; padding: 16px 0; }
dt { font-size: .82rem; color: var(--muted); font-weight: 650; }
dd { margin: 0; font-weight: 700; font-size: clamp(1.15rem, 2.4vw, 1.65rem);
  font-variant-numeric: tabular-nums; }
.chart { display: block; width: 100%; max-height: 255px; overflow: visible; }
.chart text { font: 12px Arial, sans-serif; fill: var(--muted); }
.legend { display: flex; flex-wrap: wrap; align-items: center; gap: 2px 22px; font-size: .83rem; }
.swatch { display: inline-block; width: 20px; margin-right: 6px; vertical-align: middle; }
.curve { border-top: 3px solid var(--teal); }
.limit { border-top: 2px dashed var(--amber); }
.point { border: 2px solid var(--ink); width: 10px; height: 10px; background: white;
  transform: rotate(45deg); margin-left: 5px; margin-right: 10px; }
details { margin-top: 19px; border-top: 1px solid var(--line); padding-top: 10px; }
summary { cursor: pointer; font-weight: 650; padding: 3px 0; color: var(--teal); }
summary:focus-visible, .scroll:focus-visible { outline: 3px solid var(--amber); outline-offset: 2px; }
details table { margin-top: 10px; }
tr.chosen { background: #e4f2ef; }
.model { border-top: 2px solid var(--line); padding-top: 20px; }
.model p + p { margin-top: 9px; }
@media(max-width: 650px) {
  main { padding: 0 14px 24px; } header { padding-top: 23px; } article { padding: 16px; }
  .metrics { grid-template-columns: repeat(2,minmax(0,1fr)); }
  .chart { min-width: 440px; } th,td { padding: 9px 11px; }
}
@media print {
  body { background: white; font-size: 11pt; } main { max-width: none; padding: 0; }
  article, figure { break-inside: avoid; } summary { color: var(--ink); }
}
"""


def _percent(value):
    if value == 0:
        return "0%"
    if value == 1:
        return "100%"
    amount = 100 * value
    if amount < 0.01:
        return f"{amount:.2g}%"
    rendered = f"{amount:.2f}".rstrip("0").rstrip(".")
    return (">99.99%" if rendered == "100" else rendered + "%")


def _money(value):
    return f"{value:,.2f}"


def _count(value):
    if 0 < abs(value) < 0.001:
        return f"{value:.2g}"
    return f"{value:,.3f}".rstrip("0").rstrip(".")


def _risk_chart(rows, chosen, limit, index):
    """Draw risk on a common linear probability axis within each scenario."""
    width, height = 780, 206
    left, right, top, bottom = 76, width - 27, 15, height - 46
    first, last = rows[0].bookings, rows[-1].bookings
    peak = max(limit, max(row.risk for row in rows))
    ceiling = 0.01
    if peak > 0:
        unit = 10 ** floor(log10(max(peak, 1e-12)))
        ceiling = min(1, next((v * unit for v in (1, 2, 2.5, 5, 10)
                              if v * unit >= peak), 1))

    def x(bookings):
        if first == last:
            return (left + right) / 2
        return left + (right - left) * (bookings - first) / (last - first)

    def y(probability):
        return bottom - (bottom - top) * (probability / ceiling)

    ticks = []
    for stripe in range(5):
        risk = ceiling * stripe / 4
        pos = y(risk)
        ticks.append(f'<line x1="{left}" x2="{right}" y1="{pos:g}" y2="{pos:g}" stroke="#d7dfdc"/>'
                     f'<text x="{left-9}" y="{pos+4:g}" text-anchor="end">{_percent(risk)}</text>')
    tick_step = max(1, ceil((last - first) / 5))
    labels = list(range(first, last + 1, tick_step))
    if labels[-1] != last:
        if len(labels) > 1 and last - labels[-1] < tick_step / 2:
            labels.pop()
        labels.append(last)
    for value in labels:
        pos = x(value)
        ticks.append(f'<text x="{pos:g}" y="{bottom+17}" text-anchor="middle">{value}</text>')
    points = " ".join(f"{x(row.bookings):.2f},{y(row.risk):.2f}" for row in rows)
    cx, cy, ly = x(chosen.bookings), y(chosen.risk), y(limit)
    return f"""
<figure><h3>Chance of denied boarding by booking cap</h3>
<div class="scroll" tabindex="0" role="region" aria-label="Risk chart">
<svg class="chart" viewBox="0 0 {width} {height}" role="img" aria-labelledby="plot-title-{index} plot-desc-{index}">
<title id="plot-title-{index}">Denied-boarding probability by booking cap</title>
<desc id="plot-desc-{index}">The selected cap of {chosen.bookings} has probability {_percent(chosen.risk)}.
The tolerance is {_percent(limit)}. All values are available in the candidate table.</desc>
{''.join(ticks)}
<polyline fill="none" stroke="#006b68" stroke-width="3" points="{points}"/>
<line x1="{left}" x2="{right}" y1="{ly:g}" y2="{ly:g}" stroke="#965610" stroke-width="2" stroke-dasharray="6 5"/>
<path d="M {cx:g} {cy-6:g} l 6 6 -6 6 -6 -6 z" fill="white" stroke="#172a36" stroke-width="2.5"/>
<text x="{(left+right)/2:g}" y="{height-3}" text-anchor="middle">Booking cap (tickets)</text>
</svg></div>
<figcaption class="legend"><span><i class="swatch curve"></i>Flight risk</span>
<span><i class="swatch limit"></i>Risk tolerance</span>
<span><i class="swatch point"></i>Selected cap</span></figcaption></figure>"""


def _candidate_table(rows):
    data = []
    for row in rows:
        label = "Selected" if row.selected else ("Within tolerance" if row.feasible else "Above tolerance")
        cls = ' class="chosen"' if row.selected else ""
        data.append(
            f"<tr{cls}><td>{row.bookings:,}</td><td>{row.extra:,}</td><td>{_percent(row.risk)}</td>"
            f"<td>{_count(row.expected_bumped)}</td><td>{_count(row.expected_empty)}</td>"
            f"<td>{_money(row.contribution)}</td><td>{label}</td></tr>"
        )
    return f"""
<details><summary>Inspect all {len(rows):,} candidate caps</summary>
<div class="scroll" tabindex="0" role="region" aria-label="Candidate results">
<table><thead><tr><th>Booking cap</th><th>Extra tickets</th><th>Flight risk</th>
<th>Expected bumped</th><th>Expected empty seats</th><th>Contribution</th><th>Status</th></tr></thead>
<tbody>{''.join(data)}</tbody></table></div></details>"""


def render_report(scenarios, candidates, risk_limit, max_extra):
    """Return an offline report for one or more flight scenarios."""
    comparison, sections = [], []
    for index, scenario in enumerate(scenarios):
        rows = candidates[scenario.name]
        chosen = next(row for row in rows if row.selected)
        base = rows[0]
        gain = chosen.contribution - base.contribution
        name = escape(scenario.name)
        comparison.append(
            f'<tr><td class="name">{name}</td><td>{scenario.capacity:,}</td>'
            f"<td>{_percent(scenario.show_probability)}</td><td><b>{chosen.bookings:,}</b></td>"
            f"<td>{chosen.extra:,}</td><td>{_percent(chosen.risk)}</td><td>{_money(gain)}</td></tr>"
        )
        sections.append(f"""
<article><h2>{name}</h2>
<p class="note">{scenario.capacity:,} seats &middot; {_percent(scenario.show_probability)} show probability
&middot; {_money(scenario.ticket_revenue)} revenue per ticket &middot; {_money(scenario.bump_cost)} cost per bumped passenger</p>
<dl class="metrics">
<div><dt>Selected booking cap</dt><dd>{chosen.bookings:,}</dd></div>
<div><dt>Denied-boarding risk</dt><dd>{_percent(chosen.risk)}</dd></div>
<div><dt>Expected empty seats</dt><dd>{_count(chosen.expected_empty)}</dd></div>
<div><dt>Expected contribution</dt><dd>{_money(chosen.contribution)}</dd></div>
</dl>{_risk_chart(rows, chosen, risk_limit, index)}{_candidate_table(rows)}</article>""")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Booking cap analysis | Seat Risk</title><style>{STYLE}</style></head><body><main>
<header><div class="brand">Seat Risk</div><h1>Booking cap analysis</h1>
<p>Compare the contribution of extra ticket sales with the chance that more passengers arrive than seats are available.</p>
<div class="settings"><span><b>Scenarios</b> {len(scenarios):,}</span><span><b>Risk tolerance</b> {_percent(risk_limit)}</span>
<span><b>Extra tickets tested</b> 0&ndash;{max_extra:,}</span></div></header>
<section><h2>Selected booking caps</h2>
<div class="frame scroll" tabindex="0" role="region" aria-label="Selected booking caps by scenario">
<table><thead><tr><th>Scenario</th><th>Seats</th><th>Show rate</th><th>Booking cap</th><th>Extra tickets</th>
<th>Flight risk</th><th>Contribution gain</th></tr></thead><tbody>{''.join(comparison)}</tbody></table></div>
<p class="note">Gain compares the selected cap with selling exactly one ticket per seat. All monetary values use the input currency.</p>
</section>{''.join(sections)}
<section class="model"><h2>Model assumptions</h2>
<p>The model assumes that every ticket up to the booking cap sells. Each passenger independently shows up with the scenario’s specified probability.
Flight risk measures the chance of bumping at least one passenger. Expected bumped passengers and empty seats are averages across repeated flights.</p>
<p>Contribution equals bookings multiplied by retained ticket revenue, less expected bumped passengers multiplied by the cost per bump.
The bump cost includes any refunds, rebooking and compensation. Other operating costs are excluded.</p>
<p>The model selects the highest expected contribution among the tested caps that meet the risk tolerance.
Ties favor the smaller booking cap. Figures use rounded values for display.</p></section></main></body></html>"""
