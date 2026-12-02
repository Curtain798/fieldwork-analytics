"""Self-contained HTML rendering for a verified evidence pack."""

from html import escape


CSS = """
:root{color-scheme:light;--ink:#182e32;--muted:#506367;--stroke:#c9d2cf;--teal:#00695c;--rust:#a64026}
*{box-sizing:border-box}body{margin:0;background:#f5f4ec;color:var(--ink);font:16px/1.5 system-ui,sans-serif}
main{max-width:1080px;margin:auto;padding:36px clamp(18px,4vw,58px) 48px}
header{border-top:5px solid var(--teal);border-bottom:1px solid var(--stroke);padding:20px 0 25px}
.eyebrow{font:700 12px ui-monospace,monospace;letter-spacing:.13em;text-transform:uppercase;color:var(--teal)}
h1,h2{font-family:Georgia,serif;font-weight:500;line-height:1.12;margin:12px 0}h1{font-size:clamp(38px,6vw,65px);letter-spacing:-.04em}
h2{font-size:28px}p{max-width:74ch}.muted,small{color:var(--muted)}.metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));margin:18px 0 0;gap:18px}
.metric{border-left:2px solid var(--stroke);padding-left:14px;overflow-wrap:anywhere}.metric b{font-size:clamp(24px,4vw,43px);display:block;font-variant-numeric:tabular-nums;line-height:1.25}
section{margin-top:32px}.fx{display:grid;grid-template-columns:140px 1fr 94px;align-items:center;gap:12px;margin:13px 0;font-size:15px}
.axis{display:flex;align-items:center;height:20px;background:linear-gradient(90deg,transparent calc(50% - 1px),#788c88 calc(50% - 1px),#788c88 calc(50% + 1px),transparent calc(50% + 1px))}
.bar{height:11px}.negative{background:var(--rust)}.positive{background:var(--teal)}.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.finding{background:#e0eee6;border-left:4px solid var(--teal);padding:12px 16px}.scroll{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}th,td{padding:10px 8px;border-bottom:1px solid var(--stroke)}th{text-align:left;font-size:12px;color:var(--muted)}
td:first-child{font-weight:600}code{font-size:.9em}.digest{overflow-wrap:anywhere}footer{margin-top:32px;border-top:1px solid var(--stroke);padding-top:12px}
@media(max-width:600px){.metrics{gap:7px}.metric{padding-left:7px}.fx{grid-template-columns:91px 1fr 76px;gap:6px}.metric small{font-size:11px}}
"""


def percent(rate):
    return "—" if rate is None else f"{100 * rate:.2f}%"


def points(value):
    return "0.00" if value == 0 else f"{value:+.2f}"


def render_report(evidence):
    base = evidence["periods"]["baseline"]
    comp = evidence["periods"]["comparison"]
    effects, checks = evidence["effects"], evidence["checks"]
    before, after = escape(base["label"]), escape(comp["label"])
    scale = max(abs(value) for value in effects.values()) or 1
    bars = []
    labels = {"within_pp": "Within segments", "mix_pp": "Traffic mix", "entry_exit_pp": "Entry / exit"}
    for key, label in labels.items():
        value = effects[key]
        width = 50 * abs(value) / scale
        left = 50 - width if value < 0 else 50
        color = "negative" if value < 0 else "positive"
        bars.append(f'<div class="fx"><span>{label}</span><div class="axis" aria-hidden="true">'
                    f'<div class="bar {color}" style="margin-left:{left:.5f}%;width:{width:.5f}%"></div></div>'
                    f'<b class="num">{points(value)} pp</b></div>')

    finding = ""
    if checks["strict_simpson_reversal"]:
        group_word, overall_word = ("rose", "fell") if effects["change_pp"] < 0 else ("fell", "rose")
        finding = f'<p class="finding"><b>Simpson’s paradox.</b> Conversion {group_word} in every active segment and {overall_word} overall.</p>'
    rows = []
    for item in evidence["segments"]:
        rows.append(f'<tr><td>{escape(item["segment"])}</td><td>{escape(item["status"])}</td>'
                    f'<td class="num">{item["base_conversions"]:,}/{item["base_visitors"]:,}</td>'
                    f'<td class="num">{percent(item["base_rate"])}</td>'
                    f'<td class="num">{item["comp_conversions"]:,}/{item["comp_visitors"]:,}</td>'
                    f'<td class="num">{percent(item["comp_rate"])}</td>'
                    f'<td class="num">{points(item["change_pp"])}</td></tr>')
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Funnel Audit · Conversion change</title><style>{CSS}</style></head><body><main>
<header><div class="eyebrow">Funnel Audit</div><h1>Conversion change</h1>
<div class="metrics"><div class="metric">{before}<b>{percent(base['rate'])}</b><small>{base['conversions']:,} of {base['visitors']:,} visitors</small></div>
<div class="metric">{after}<b>{percent(comp['rate'])}</b><small>{comp['conversions']:,} of {comp['visitors']:,} visitors</small></div>
<div class="metric">Overall change<b>{points(effects['change_pp'])}</b><small>percentage points</small></div></div></header>
<section><h2>What contributed to the change?</h2>{finding}
{''.join(bars)}<p class="muted">Within segments measures changes in their conversion rates. Traffic mix measures shifts in their shares of visitors. Entry / exit accounts for segments active in only one period. The three contributions sum to the overall change.</p></section>
<section><h2>Segment evidence</h2><div class="scroll"><table>
<thead><tr><th>Segment</th><th>Status</th><th class="num">{before} counts</th><th class="num">Rate</th><th class="num">{after} counts</th><th class="num">Rate</th><th class="num">Contribution (pp)</th></tr></thead>
<tbody>{''.join(rows)}</tbody></table></div><p class="muted">Counts show conversions / visitors. A dash marks an undefined rate. Contributions describe the supplied traffic breakdown. Causal explanations require additional evidence.</p></section>
<section><h2>Reproduce the numbers</h2><p>Every segment contribution matched the SQLite query and the totals reconciled exactly using integer ratios. Use <code>evidence.json</code> for automation or run <code>recheck.sql</code> against <code>audit.sqlite</code> to replay the calculation.</p></section>
<footer><small>{evidence['source']['input_rows']:,} source rows · Input SHA-256 <span class="digest">{evidence['source']['sha256']}</span></small></footer>
</main></body></html>
"""
