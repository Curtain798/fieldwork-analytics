"""Render a self-contained PDF Atlas report from an analysis record."""

from datetime import date
from decimal import Decimal, InvalidOperation
from html import escape
import re
from unicodedata import east_asian_width

from .numbers import period_key


STYLES = """
:root{color-scheme:light;--paper:#fffefa;--ink:#172c32;--sub:#40585d;--muted:#52696b;--line:#d2dcd5;
 --soft:#eff5f0;--teal:#086b65;--dark:#173d43;--rust:#a44722;--warm:#fff3e4}
*{box-sizing:border-box}html{scroll-padding-top:1rem}body{margin:0;background:#f3f4ed;color:var(--ink);
 font:16px/1.55 system-ui,-apple-system,"Segoe UI","Microsoft YaHei",sans-serif;overflow-wrap:anywhere}
a{color:var(--teal);text-underline-offset:.19em}a:hover{color:var(--rust)}:focus-visible{outline:3px solid #bd5b21;outline-offset:3px}
.wrap{max-width:1090px;margin:auto;padding:0 clamp(16px,5vw,60px)}header{background:var(--dark);color:#fffefa;padding:34px 0 30px}
.brand{font-weight:700;letter-spacing:.05em;color:#bfe2d7;font-size:.92rem}h1,h2,h3{line-height:1.17;margin:0;
 font-family:Georgia,"Noto Serif CJK SC","Songti SC","SimSun",serif;font-weight:500;overflow-wrap:anywhere}
h1{font-size:clamp(2.15rem,5.4vw,4.1rem);margin:.35em 0 .2em}h2{font-size:clamp(1.65rem,3vw,2.35rem);margin-bottom:.5em}
h3{font-size:clamp(1.22rem,2.4vw,1.65rem)}.file{color:#d4e7df;margin:0}.stats{display:flex;gap:12px 38px;flex-wrap:wrap;
 border-top:1px solid #527176;margin-top:22px;padding-top:16px;font-size:.91rem;color:#d4e7df}
.stats b{font-size:1.28rem;color:white;margin-right:5px;font-variant-numeric:tabular-nums}.nav{background:var(--paper);border-bottom:1px solid var(--line)}
.nav .wrap{display:flex;gap:8px 25px;flex-wrap:wrap;padding-top:13px;padding-bottom:13px}.nav a,.pages a{font-size:.91rem;font-weight:600}
main{padding-top:30px!important;padding-bottom:24px!important}section{margin-bottom:36px}p{margin:.45em 0 .85em}
.sub,.page-method{color:var(--sub)}.card{background:var(--paper);border:1px solid var(--line);border-radius:9px;padding:clamp(15px,3vw,27px);margin:.8rem 0}
.note{background:var(--warm);border-left:4px solid var(--rust);padding:.85rem 1rem;margin-bottom:1.6rem}
.note strong{color:#783617}.note ul{margin:.35rem 0;padding-left:1.3rem}.empty{background:var(--soft);padding:.9rem 1.1rem;color:var(--sub);border-radius:5px}
.chart-meta{font-size:.88rem;color:var(--muted);margin:.35rem 0 .7rem}.plot-scroll,.table-scroll{overflow:auto}
.reading{border-left:3px solid #68a296;padding:.15rem 0 .15rem .65rem}.reading strong{margin-right:.4em}
svg.plot{display:block;width:100%;min-width:540px}.plot text{font-family:system-ui,"Microsoft YaHei",sans-serif;fill:var(--sub);font-size:13px}
.plot .grid{stroke:var(--line);stroke-width:1}.plot .zero{stroke:#647c79;stroke-width:1.5}.plot .series{stroke:var(--teal);stroke-width:3;fill:none}
.plot .dot{fill:var(--paper);stroke:var(--teal);stroke-width:2}.plot .pos{fill:var(--teal)}.plot .neg{fill:var(--rust)}
table{width:100%;border-collapse:collapse;text-align:left;font-size:.92rem}th,td{padding:.55rem .7rem;border-bottom:1px solid var(--line);vertical-align:top}
th{font-weight:650;background:var(--soft)}td.num{font-variant-numeric:tabular-nums;white-space:nowrap}td .ref{white-space:nowrap}
.ref{font-size:.86rem;font-variant-numeric:tabular-nums}.ledger{margin-top:.8rem}summary{cursor:pointer;color:var(--teal);font-weight:600;padding:.35rem 0}
.nodes{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);align-items:center;gap:.7rem;margin:.8rem 0}
.node{padding:.68rem .9rem;background:var(--soft);border-left:3px solid #4c8a7f}.edge{font-weight:650;color:var(--teal);text-align:center}
blockquote{border-left:2px solid var(--line);margin:.85rem 0 .25rem;padding:.15rem 0 .15rem 1rem;color:var(--sub);white-space:pre-wrap}
.refs{margin:.2rem 0 0}.pages{display:flex;gap:6px 16px;flex-wrap:wrap;margin:.5rem 0}.page-method{font-size:.85rem;margin:.3rem 0 .8rem}
.connection{border:1px solid #b9cdc2;padding:clamp(12px,2.3vw,19px);border-radius:6px;margin:1rem 0}
.connection h4{font-size:1.1rem;margin:0}.connection .nodes{margin:.55rem 0}.change-value{font-size:1.28rem;display:block;font-variant-numeric:tabular-nums}
.connection .sub{font-size:.9rem;margin:.5rem 0}.connection .ref{display:inline-block}
.outline{background:var(--paper);border:1px solid var(--line);padding:.65rem 1rem;margin:0 0 1.25rem;border-radius:7px}
.outline ul{margin:.3rem 0 .4rem;padding-left:1.25rem}.outline li{padding:.12rem 0}
.outline .loc{font-size:.83rem;color:var(--muted);padding-left:.5rem}
.source-list{list-style:none;margin:.6rem 0 0;padding:0}.source-list li{display:grid;grid-template-columns:3.8rem minmax(0,1fr);
 gap:.45rem;border-top:1px solid #e2e9e2;padding:.26rem 0}.ln{font-family:ui-monospace,monospace;color:var(--muted);font-size:.79rem}
.source-text,.cells td{white-space:pre-wrap}.cells{margin:.6rem 0 1rem}.cells td{border:1px solid var(--line)}caption{text-align:left;font-weight:650;padding:.35rem 0}
.source-list li:target,.cells td:target,.cells table:target caption,article[id^="page-"]:target>h3:first-child{outline:3px solid #bb6518;outline-offset:1px;background:#fff3d5}
footer{border-top:1px solid var(--line);padding:18px 0 35px;
 font-size:.83rem;color:var(--muted)}code{overflow-wrap:anywhere}.skip{position:absolute;top:-10em;left:8px;background:white;padding:.4rem}.skip:focus{top:5px}
@media(max-width:590px){.nodes{grid-template-columns:1fr}.edge{text-align:left}.edge .horizontal{display:none}.edge .vertical{display:inline}
 .stats{gap:8px 18px}.card{padding:14px}.source-list li{grid-template-columns:2.5rem 1fr}}
@media(min-width:591px){.edge .vertical{display:none}}
@media print{body{background:white;font-size:10pt}.nav,.skip,.pages{display:none}header{background:white;color:var(--ink);padding:0}
 .brand,.stats,.stats b,.file{color:var(--ink)}main{padding-top:12px!important}.card{border-color:#a7b7aa}svg.plot{min-width:0}.table-scroll,.plot-scroll{overflow:visible}}
"""


def h(value):
    return escape("" if value is None else str(value), quote=True)


def numeric(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None
    return result if result.is_finite() else None


def shown(value):
    """Keep source precision in value tables without expanding extreme exponents."""
    dec = numeric(value)
    if dec is None:
        return "—"
    if dec == 0:
        return "0"
    if dec.adjusted() > 14 or dec.adjusted() < -8:
        return str(dec.normalize())
    digits = format(dec, ",f")
    return digits.rstrip("0").rstrip(".") if "." in digits else digits


def period(label):
    """Recognize calendar coordinates where spacing on a time axis is meaningful."""
    key = period_key(str(label))
    if key is None:
        return None
    kind, year, part, day = key
    if kind in ("year", "fiscal"):
        return kind, year
    if kind == "date":
        return kind, date(year, part, day).toordinal()
    return kind, year * {"Q": 4, "H": 2, "month": 12}[kind] + part


def short(label, limit):
    text, width = str(label), 0
    for i, char in enumerate(text):
        width += 2 if east_asian_width(char) in ("F", "W") else 1
        if width > limit:
            return text[:i] + "…"
    return text


def plot(chart, chart_index, t):
    points = chart["points"]
    values = [numeric(p.get("value")) for p in points]
    if not values or any(value is None for value in values):
        return f'<p class="empty">{t("The source includes an unavailable chart value.", "原始数据包含无法绘制的数值。")}</p>'
    line = chart.get("type") == "line"
    low, high = min(Decimal(0), *values), max(Decimal(0), *values)
    if low == high:
        high = Decimal(1)
    span = high - low
    width = 800
    left, right = (87, 766) if line else (155, 766)
    ticks = [low + span * i / 4 for i in range(5)]
    if low < 0 < high and 0 not in ticks:
        # The zero reference always has its own line and label.
        ticks = [v for v in ticks if abs(v) > span / 12] + [Decimal(0)]
    unit = str(chart.get("unit") or "")
    name = str(chart.get("title") or t("Chart", "图表"))
    texts = []
    shapes = []

    def grid(x1, y1, x2, y2, v):
        return f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" class="{"zero" if v == 0 else "grid"}"/>'

    def tick(v):
        return str(Decimal(format(v, ".3g")).normalize()) if (v and abs(v.adjusted()) > 5) else shown(Decimal(format(v, ".4g")))

    def text(x, y, anchor, value):
        return f'<text x="{x:.2f}" y="{y:.2f}" text-anchor="{anchor}">{h(value)}</text>'

    if line:
        bottom, top, height = 208, 19, 250
        y = lambda v: bottom - float((v - low) / span) * (bottom - top)
        periods = [period(p.get("label", "")) for p in points]
        coordinates = list(range(len(points)))
        if periods and all(periods) and len({v[0] for v in periods}) == 1:
            times = [v[1] for v in periods]
            if all(a < b for a, b in zip(times, times[1:])):
                coordinates = times
        extent = coordinates[-1] - coordinates[0] or 1
        xs = [left + (v - coordinates[0]) / extent * (right - left) for v in coordinates]
        for v in ticks:
            py = y(v)
            shapes.append(grid(left, py, right, py, v))
            texts.append(text(left - 10, py + 4, "end", tick(v)))
        pairs = " ".join(f"{x:.2f},{y(v):.2f}" for x, v in zip(xs, values))
        shapes.append(f'<polyline class="series" points="{pairs}"/>')
        last_label_x = None
        for i, (p, v, x) in enumerate(zip(points, values, xs)):
            label = p.get("label", "")
            shapes.append(f'<circle class="dot" cx="{x:.2f}" cy="{y(v):.2f}" r="3.7"><title>{h(label)} · {h(shown(v))} {h(unit)}</title></circle>')
            show = last_label_x is None or i == len(points) - 1 or (x - last_label_x >= 115 and xs[-1] - x >= 110)
            if show:
                anchor = "start" if i == 0 else ("end" if i == len(points) - 1 else "middle")
                texts.append(text(x, bottom + 24, anchor, short(label, 13)))
                last_label_x = x
    else:
        top, step = 17, 30
        bottom, height = top + step * len(points), top + step * len(points) + 32
        x = lambda v: left + float((v - low) / span) * (right - left)
        for v in ticks:
            px = x(v)
            shapes.append(grid(px, top, px, bottom, v))
            texts.append(text(px, bottom + 20, "middle", tick(v)))
        for i, (p, v) in enumerate(zip(points, values)):
            label = p.get("label", "")
            cy = top + step * (i + .5)
            texts.append(text(left - 10, cy + 4, "end", short(label, 15)))
            px, zero = x(v), x(Decimal(0))
            shapes.append(f'<rect class="{"neg" if v < 0 else "pos"}" x="{min(px, zero):.2f}" y="{cy - 8:.2f}" '
                          f'width="{abs(px - zero):.2f}" height="16"><title>{h(label)} · {h(shown(v))} {h(unit)}</title></rect>')
    desc = t("Full labels, values and source references appear in the data table below.", "下方数据表列出完整标签、数值和原文出处。")
    return (f'<div class="plot-scroll" tabindex="0"><svg class="plot" viewBox="0 0 {width} {height}" role="img" '
            f'aria-labelledby="plot-title-{chart_index} plot-desc-{chart_index}"><title id="plot-title-{chart_index}">{h(name)}'
            f'{(" · " + h(unit)) if unit else ""}</title><desc id="plot-desc-{chart_index}">{desc}</desc>'
            + "".join(shapes + texts) + '</svg></div>')


class Report:
    def __init__(self, data, language):
        self.data = data
        self.pages = data.get("pages", [])
        if not language or language == "auto":
            sample = " ".join(str(line.get("text", ""))[:160] for page in self.pages[:5] for line in page.get("lines", [])[:30])
            cjk = len(re.findall(r"[\u4e00-\u9fff]", sample))
            language = "zh" if cjk >= 3 and 3 * cjk >= len(re.findall(r"[a-z]", sample, re.I)) else "en"
        self.zh = str(language).lower().startswith("zh")
        self.sources = {}
        self.page_ids = set()
        self.relations = {item["id"]: item for item in data.get("relations", []) if "id" in item}
        self.fact_headers = {f["id"]: f["header_source_ids"] for f in data.get("facts", [])
                             if f.get("id") and f.get("header_source_ids")}
        self.connections = {}
        for item in data.get("connections", []):
            if item.get("relation_id") in self.relations:
                self.connections.setdefault(item.get("chart_id"), []).append(item)
        for page in self.pages:
            n = page["number"]
            self.page_ids.add(n)
            for i, line in enumerate(page.get("lines", []), 1):
                self.sources[line["id"]] = self.t(f"p. {n} · line {i}", f"第 {n} 页 · 行 {i}")
            for i, table in enumerate(page.get("tables", []), 1):
                key = table["id"]
                self.sources[key] = self.t(f"p. {n} · table {i}", f"第 {n} 页 · 表 {i}")
                for r, row in enumerate(table.get("rows", []), 1):
                    for c, _ in enumerate(row, 1):
                        self.sources[f"{key}-r{r}-c{c}"] = self.t(f"p. {n} · T{i} · R{r} C{c}", f"第 {n} 页 · 表 {i} · {r} 行 {c} 列")

    def t(self, en, zh):
        return zh if self.zh else en

    def ref(self, key, page=None):
        if key in self.sources:
            return f'<a class="ref" href="#{h(key)}">{h(self.sources[key])}</a>'
        if page in self.page_ids:
            return f'<a class="ref" href="#page-{h(page)}">{h(self.t(f"p. {page}", f"第 {page} 页"))}</a>'
        return self.t("Source unavailable", "无出处")

    def outline(self, expanded):
        """Build nested HTML lists only for headings linked to extracted lines."""
        roots = []
        children = {}
        for entry in self.data.get("outline", []):
            key = entry.get("source_id")
            if key not in self.sources or key in children:
                continue
            children.get(entry.get("parent_source_id"), roots).append(entry)
            children[key] = []
        if not roots:
            return ""
        # Iterative rendering also supports long user-provided outlines.
        content = []
        pending = list(reversed(roots))
        while pending:
            entry = pending.pop()
            if isinstance(entry, str):
                content.append(entry)
                continue
            key = entry["source_id"]
            n = entry.get("page")
            content.append(f'<li><a href="#{h(key)}">{h(entry.get("label"))}</a>'
                           f'<span class="loc">{h(self.t(f"p. {n}", f"第 {n} 页"))}</span>')
            if children[key]:
                content.append('<ul>')
                pending.extend(['</ul></li>', *reversed(children[key])])
            else:
                content.append('</li>')
        state = " open" if expanded else ""
        return (f'<details class="outline"{state}><summary>{self.t("Document outline", "原文章节结构")} ({len(children)})'
                f'</summary><ul>{"".join(content)}</ul></details>')

    def table(self, headers, rows):
        return ('<div class="table-scroll"><table><thead><tr>' + ''.join(f'<th scope="col">{h(v)}</th>' for v in headers)
                + '</tr></thead><tbody>' + ''.join('<tr>' + ''.join(f'<td>{v}</td>' for v in row) + '</tr>' for row in rows)
                + '</tbody></table></div>')

    def reading(self, c):
        points = c.get("points", [])
        values = [numeric(p.get("value")) for p in points]
        if len(points) < 2 or any(v is None for v in values):
            return ""
        if c.get("type") == "line":
            endpoints = [points[0], points[-1]]
            label = self.t("First and last reported", "首尾观测")
        else:
            endpoints = [points[values.index(min(values))], points[values.index(max(values))]]
            label = self.t("Observed range", "观测范围")
        if endpoints[0] is endpoints[1]:
            endpoints.pop()
        observations = []
        for point in endpoints:
            value = f'{h(shown(point["value"]))} {h(c.get("unit", ""))}'.strip()
            key = point.get("source_id")
            if key in self.sources:
                value = f'<a href="#{h(key)}" title="{h(self.sources[key])}">{value}</a>'
            observations.append(f'{h(point.get("label"))} · {value}')
        return f'<p class="reading"><strong>{label}</strong> ' + self.t(" to ", " 至 ").join(observations) + '</p>'

    def chart(self, c, i):
        t = self.t
        unit = c.get("unit") or "—"
        points = c.get("points", [])
        rows = ((h(p.get("label")), h(p.get("raw", "")), h(shown(p.get("value"))), h(unit),
                 self.ref(p.get("source_id"), p.get("page"))) for p in points)
        tbl = self.table([t("Observation", "观测项"), t("Source value", "原文数字"), t("Plotted value", "绘图数值"),
                          t("Unit", "单位"), t("Source", "出处")], rows)
        kind = t("Line chart", "折线图") if c.get("type") == "line" else t("Bar chart", "柱状图")
        title = str(c.get("title") or "")
        source_title = str(c.get("source_header") or title)
        header_refs = list(dict.fromkeys(key for point in points
                            for key in (point.get("header_source_ids") or self.fact_headers.get(point.get("fact_id"), []))
                            if key in self.sources))
        heading_note = ""
        if header_refs:
            heading_note = ('<div class="chart-meta">' + t("Source headings", "原文表头") + ' · '
                            + ' → '.join(self.ref(key) for key in header_refs) + '</div>')
        scale_note = ""
        scaled = next((p for p in points if numeric(p.get("scale", 1)) not in (1, None)), None)
        if scaled is not None:
            title = re.sub(r"\s*[（(][^()（）]*(?:thousand|million|billion|千|万|亿)[^()（）]*[)）]\s*$",
                           "", title, flags=re.I).strip() or title
            raw, value = h(scaled.get("raw")), h(shown(scaled.get("value")))
            refs = list(dict.fromkeys(scaled.get(key) for key in ("header_source_id", "unit_source_id")
                                      if scaled.get(key) in self.sources and scaled.get(key) not in header_refs))
            scale_note = '<p class="chart-meta">' + t(
                f'Source heading “{h(source_title)}”. In the chart, “{raw}” represents {value} {h(unit)}.',
                f'原文标题为“{h(source_title)}”。图中的数值已换算单位，例如原文“{raw}”对应 {value} {h(unit)}。'
            ) + ' ' + ' · '.join(self.ref(key) for key in refs) + '</p>'
        connections = ''.join(self.connection(link) for link in self.connections.get(c.get("id"), []))
        explanation = c.get("explanation")
        if self.zh and points:
            cited_pages = list(dict.fromkeys(str(p["page"]) for p in points if p.get("page") is not None))
            location = f'，见原文第 {"、".join(cited_pages)} 页' if cited_pages else ''
            explanation = f'“{source_title}”共 {len(points)} 个观测值{location}。'
            explanation += "折线按原文报告的时期排序。" if c.get("type") == "line" else "每根柱表示原文中的一个类别。"
        return (f'<article class="card" id="chart-{i}"><h3>{h(title)}</h3><div class="chart-meta">{kind} · {t("Axis unit", "坐标轴单位")} {h(unit)}</div>{heading_note}{scale_note}'
                + plot(c, i, t) + self.reading(c) + f'<p>{h(explanation)}</p>{connections}<details class="ledger"><summary>'
                + t(f"Data and sources ({len(points)})", f"数据与出处（{len(points)}）") + '</summary>' + tbl + '</details></article>')

    def connection(self, link):
        t = self.t
        r = self.relations[link["relation_id"]]
        def observation(prefix):
            return (f'<div class="node"><span>{h(link.get(prefix + "_label"))}</span>'
                    f'<strong class="change-value">{h(shown(link.get(prefix + "_value")))} {h(link.get("unit"))}</strong>'
                    + self.ref(link.get(prefix + "_source_id"), link.get("page")) + '</div>')
        refs = [self.ref(key, r.get("page")) for key in link.get("relation_source_ids", r.get("source_ids", []))]
        return ('<div class="connection"><h4>'
                + t("The change and the author’s explanation", "数值变化与原文解释") + '</h4><div class="nodes">'
                + observation("previous") + '<div class="edge" aria-hidden="true"><span class="horizontal">→</span>'
                '<span class="vertical">↓</span></div>' + observation("point") + '</div>'
                + f'<blockquote>{h(r.get("quote"))}</blockquote><p class="refs">{" · ".join(refs)}</p><p class="sub">'
                + t("The recorded values support the stated direction of change. The causal interpretation is the author’s claim.",
                    "两次观测的数值支持文中所述变化方向。因果解释来自作者的陈述，仍需另行验证。") + '</p></div>')

    def relation(self, r):
        t = self.t
        kinds = {"cause": t("Stated cause and effect", "原文因果陈述"), "condition": t("Condition and consequence", "条件与结果"),
                 "contrast": t("Contrast", "对照关系"), "sequence": t("Sequence", "先后顺序")}
        k = r.get("kind", "")
        if k == "contrast":
            edge = t("vs.", "对照")
        elif k in kinds:
            edge = '<span class="horizontal">→</span><span class="vertical">↓</span>'
        else:
            edge = "·"
        refs = [self.ref(s, r.get("page")) for s in r.get("source_ids", [])] or [self.ref(None, r.get("page"))]
        return (f'<article class="card"><h3>{h(kinds.get(k, k))}</h3><div class="nodes">'
                f'<div class="node">{h(r.get("source"))}</div><div class="edge" aria-hidden="true">{edge}</div>'
                f'<div class="node">{h(r.get("target"))}</div></div><blockquote>{h(r.get("quote"))}</blockquote>'
                f'<p class="refs">{" · ".join(refs)}</p></article>')

    def page(self, p):
        t = self.t
        n = p["number"]
        methods = {"text": t("Embedded text", "内嵌文本"), "ocr": t("OCR", "扫描识别"), "mixed": t("Text and OCR", "文本及扫描识别"),
                   "unreadable": t("No readable text", "未读出文本")}
        parts = [f'<article class="card" id="page-{h(n)}"><h3>{h(t(f"Page {n}", f"第 {n} 页"))}</h3>',
                 f'<div class="page-method">{h(methods.get(p.get("method"), p.get("method")))}</div>']
        for i, table in enumerate(p.get("tables", []), 1):
            key = table["id"]
            parts.append(f'<div class="table-scroll cells"><table id="{h(key)}"><caption>{t(f"Source table {i}", f"原文表格 {i}")}</caption><tbody>')
            for rowno, row in enumerate(table.get("rows", []), 1):
                parts.append('<tr>')
                for colno, val in enumerate(row, 1):
                    parts.append(f'<td id="{h(key)}-r{rowno}-c{colno}">{h(val)}</td>')
                parts.append('</tr>')
            parts.append('</tbody></table></div>')
        parts.append('<ol class="source-list">')
        for i, line in enumerate(p.get("lines", []), 1):
            confidence = numeric(line.get("confidence"))
            origin = f'<br>OCR {h(shown(confidence))}/100' if confidence is not None else ''
            parts.append(f'<li id="{h(line["id"])}"><span class="ln">{h(t(f"L{i}", f"行{i}"))}{origin}</span>'
                         f'<span class="source-text">{h(line.get("text"))}</span></li>')
        parts.append('</ol></article>')
        return ''.join(parts)

    def render(self):
        d, t = self.data, self.t
        headings = [("charts", t("Charts", "数值图表")), ("logic", t("Text relationships", "文本关系")),
                    ("facts", t("Numeric evidence", "数字明细")), ("sources", t("Source pages", "原文页码"))]
        title = d.get("title") or d.get("filename") or t("Document analysis", "文档分析")
        filename = str(d.get("filename") or "").replace("\\", "/").split("/")[-1]
        charts, relations, facts = (d.get(k, []) for k in ("charts", "relations", "facts"))
        stats = [(f'{len(self.pages)} / {d.get("page_count", len(self.pages))}', t("pages processed", "页已处理")),
                 (len(charts), t("charts", "张图表")), (len(relations), t("relationships", "条文本关系")),
                 (len(facts), t("numeric records", "条数字记录"))]
        parts = [f'<!doctype html><html lang="{"zh-CN" if self.zh else "en"}"><head><meta charset="utf-8">',
                 '<meta name="viewport" content="width=device-width, initial-scale=1">',
                 '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'">',
                 f'<title>{h(title)} · PDF Atlas</title><style>{STYLES}</style></head><body>',
                 f'<a class="skip" href="#main">{t("Skip to analysis", "跳至分析结果")}</a><header><div class="wrap"><div class="brand">PDF Atlas</div>',
                 f'<h1>{h(title)}</h1>']
        if filename and filename != title:
            parts.append(f'<p class="file">{h(filename)}</p>')
        parts.extend(['<div class="stats">', ''.join(f'<span><b>{h(v)}</b> {h(label)}</span>' for v, label in stats),
                      '</div></div></header>', f'<nav class="nav" aria-label="{t("Report navigation", "报告导航")}"><div class="wrap">',
                      ''.join(f'<a href="#{key}">{label}</a>' for key, label in headings),
                      '</div></nav><main class="wrap" id="main">'])
        warnings = [str(w) for w in d.get("warnings", [])]
        for p in self.pages:
            n = p["number"]
            warnings.extend(f'{t(f"Page {n}", f"第 {n} 页")} · {w}' for w in p.get("warnings", []) if w)
        if warnings:
            parts.extend([f'<aside class="note"><strong>{t("Reading notes", "识别与分析提示")}</strong><ul>',
                          ''.join(f'<li>{h(w)}</li>' for w in dict.fromkeys(warnings)), '</ul></aside>'])
        parts.append(self.outline(expanded=not charts))
        empty = lambda value: f'<p class="empty">{value}</p>'
        parts.append(f'<section id="charts"><h2>{headings[0][1]}</h2>')
        parts.append(''.join(self.chart(c, i) for i, c in enumerate(charts, 1)) if charts else
                     empty(t("No comparable numeric series was identified. Review individual numbers below.",
                             "未识别出可直接比较的数列，可在下方查看逐条数字及出处。")))
        parts.append(f'</section><section id="logic"><h2>{headings[1][1]}</h2>')
        if relations:
            parts.append(f'<p class="sub">{t("Each connection follows wording in the cited passage.", "每条关系都对应下方引文的具体表述。")}</p>')
            parts.extend(self.relation(r) for r in relations)
        else:
            parts.append(empty(t("No supported explicit relationship was identified in the extracted text.", "在提取的文本中没有识别到支持的显式关系。")))
        parts.append(f'</section><section id="facts"><h2>{headings[2][1]}</h2>')
        if facts:
            rows = ((h(f.get("raw")), h(shown(f.get("value"))), h(f.get("unit") or "—"), h(f.get("role")),
                     h(f.get("quote")), self.ref(f.get("source_id"), f.get("page"))) for f in facts)
            parts.append(self.table([t("Original", "原文数字"), t("Parsed value", "解析值"), t("Unit", "单位"), t("Role", "类别"),
                                     t("Context", "上下文"), t("Source", "出处")], rows))
        else:
            parts.append(empty(t("No numeric records were extracted.", "未提取到数字记录。")))
        parts.append(f'</section><section id="sources"><h2>{headings[3][1]}</h2><div class="pages">')
        parts.extend(f'<a href="#page-{h(p["number"])}">{h(t("p.", "页"))} {h(p["number"])}</a>' for p in self.pages)
        parts.append('</div>')
        parts.extend(self.page(p) for p in self.pages)
        parts.append('</section></main><footer><div class="wrap">')
        if d.get("sha256"):
            parts.append(f'{t("Source SHA-256", "源文件 SHA-256")} <code>{h(d["sha256"])}</code>')
        parts.append('</div></footer></body></html>')
        return ''.join(parts)


def render_report(data, *, language=None):
    """Return HTML with on-page links from figures and claims to source coordinates."""
    return Report(data, language or data.get("language")).render()
