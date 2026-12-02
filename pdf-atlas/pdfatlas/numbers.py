"""Plan only comparisons that have a shared metric, compatible units and cited observations."""

import math
import re
from collections import Counter
from datetime import date
from decimal import Decimal, DecimalException


_TRANSLATE = str.maketrans({**{n: n - 0xFEE0 for n in range(0xFF01, 0xFF5F)}, "−": "-", "　": " "})
_NUMBER = re.compile(r"(?<![\d.])(?<!\d,)[+-]?(?:(?:\d{1,3}(?:,\d{3})+(?!\d)|\d+)(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?(?!\d|,\d)")
_CURRENCIES = {
    "USD": r"US\$|USD|US dollars?|美元", "AUD": r"A\$|AU\$|AUD|Australian dollars?|澳元|澳币",
    "CAD": r"CA\$|CAD|Canadian dollars?|加元", "HKD": r"HK\$|HKD|港元|港币",
    "EUR": r"EUR|€|euros?|欧元", "GBP": r"GBP|£|英镑", "CNY": r"CNY|RMB|人民币",
    "JPY": r"JPY|日元", "NZD": r"NZ\$|NZD", "INR": r"INR|₹", "CHF": r"CHF",
    "SGD": r"S\$|SGD", "$": r"\$", "¥": r"[¥￥]", "元": r"元",
}
_DOLLAR_CODES = {"USD", "CAD", "AUD", "NZD", "HKD", "SGD"}
_UNITS = {
    "pp": r"percentage\s+points?|percent\s+points?|p\.p\.|pp|个百分点|百分點",
    "%": r"%|per\s+cent|percent(?:age)?|百分比",
    "bps": r"basis\s+points?|bps|基点|基點",
    "orders": r"orders?|订单(?:数|量)?|訂單(?:數|量)?",
    "people": r"people|persons?|人数|人數|人", "visitors": r"visitors?|访客(?:数)?|訪客(?:數)?",
    "users": r"users?|用户(?:数)?|用戶(?:數)?", "suppliers": r"suppliers?|供应商(?:数)?|供應商(?:數)?",
    "days": r"days?|天", "hours": r"hours?|hrs?|小时|小時", "minutes": r"minutes?|mins?|分钟|分鐘",
    "kg": r"kg|kilograms?|公斤|千克", "g": r"grams?|克", "km": r"km|kilomet(?:er|re)s?|公里", "mi": r"mi|miles?|英里",
    "kWh": r"kwh|千瓦时|千瓦時", "MWh": r"mwh|兆瓦时|兆瓦時",
    "tonnes": r"tonnes?|metric tons?|吨|噸", "units": r"units?|件|台", "seats": r"seats?|座位(?:数)?",
    "cases": r"cases?|例", "count": r"count|数量|數量", "points": r"points?|分数|分數",
}
_SCALES = {10**12: r"trillions?|万亿|萬億", 10**9: r"billions?|bn|十亿|十億", 10**8: r"亿|億",
           10**7: r"千万|千萬", 10**6: r"millions?|mn|百万|百萬", 10**4: r"万|萬", 10**3: r"thousands?|千"}


def _bounded(parts):
    return "|".join(f"(?<![a-zA-Z])(?:{part})(?![a-zA-Z])" for part in parts)


_CURRENCY_RE = re.compile(_bounded(_CURRENCIES.values()), re.I)
_UNIT_RE = re.compile(_bounded(_UNITS.values()), re.I)
_SCALE_RE = re.compile(_bounded(_SCALES.values()), re.I)
_SHORT_SCALE = re.compile(r"(?<![A-Za-z])([kmb])(?![A-Za-z])", re.I)
_MONEY_WORD = re.compile(r"revenue|sales|cost|income|profit|turnover|expense|price|budget|营业额|收入|成本|销售额|利润|營收|銷售額", re.I)
_PERIOD = re.compile(
    r"(?<![\w.])(?:FY\s*\d{4}(?:/\d{2,4})?|[QH][1-4][ -]+\d{4}|"
    r"\d{4}[- /]?[QH][1-4]|\d{4}[-/]\d{1,2}(?:[-/]\d{1,2})?|[QH][1-4])(?![A-Za-z0-9])"
    r"|(?<!\d)(?:19|20)\d{2}年(?:第?[一二三四1-4]季度|\d{1,2}月(?:\d{1,2}日)?)?"
    r"|(?<![A-Za-z0-9])(?:19|20)\d{2}(?![A-Za-z0-9])", re.I)
_ID = re.compile(r"(?:\b(?:id|sku|isbn|issn|doi|code|invoice|ref(?:erence)?|account|figure|fig\.|table|page|section|chapter)\s*[:#-]?\s*|编号[:：]?|表\s*|图\s*|第\s*)[A-Za-z0-9][A-Za-z0-9./_-]*|\b[A-Za-z]{2,}[-_]\d[\w-]*|\b(?:sheet|worksheet)\d+\$(?![\w$])", re.I)
_ID_HEADER = re.compile(r"\b(?:id|sku|isbn|issn|code|postcode|zip|phone|year|date|quarter|month|rank)\b|编号|代码|邮编|年份|日期|排名", re.I)
_UNIT_COL = re.compile(r"^(?:unit(?:s of measure)?|currency|units?|单位|單位|币种|幣種)$", re.I)
_NONPOINT = re.compile(r"[<>≤≥≈~±]|\b(?:approx(?:imately)?|over|under|between|at least|at most|up to)\b|约|約|至少|至多|超过|超過", re.I)
_UNSUPPORTED_HEADER = re.compile(r"\b(?:adjusted for|thousandths|lakhs?|crores?|mm|per\s+(?!cent\b)|per-capita)\b|/|每|‰", re.I)
_MISSING = {"", "-", "–", "—", "n/a", "na", "n.a.", "null", "..", "...", "缺失", "无数据"}
_TOTAL = re.compile(r"^(?:grand total|total|subtotal|overall|合计|总计|小计|總計|合計|小計)$", re.I)


def _text(value):
    return "" if value is None else str(value).strip()


def _canonical(token, mapping):
    return next(key for key, pattern in mapping.items() if re.fullmatch(pattern, token, re.I))


def _unit_info(text, money=False):
    """Resolve units and scale separately so percentages, currencies and counts never mingle."""
    currencies = {_canonical(m.group(), _CURRENCIES) for m in _CURRENCY_RE.finditer(text)}
    if "CNY" in currencies:
        currencies.discard("元")
        currencies.discard("¥")
    if "$" in currencies and len(currencies) == 2 and (currencies - {"$"}) <= _DOLLAR_CODES:
        currencies.discard("$")
    units = {_canonical(m.group(), _UNITS) for m in _UNIT_RE.finditer(_CURRENCY_RE.sub(" ", text))}
    # A measure noun in a percentage header describes the population, not a second unit.
    if units & {"%", "pp", "bps"}:
        units &= {"%", "pp", "bps"}
    scales = {_canonical(m.group(), _SCALES) for m in _SCALE_RE.finditer(text)}
    if money or currencies:
        scales.update({"k": 1000, "m": 10**6, "b": 10**9}[m[1].lower()] for m in _SHORT_SCALE.finditer(text))
    dims = currencies | units
    valid = len(dims) <= 1 and len(scales) <= 1
    return next(iter(dims), ""), next(iter(scales), 1), valid


def _scalar(raw, hint=""):
    """Parse an entire cell/value phrase. Extra words, qualifiers and multiple numbers invalidate it."""
    text = raw.translate(_TRANSLATE).strip()
    hint = hint.translate(_TRANSLATE)
    if not text or re.search(r"\d", hint) or _NONPOINT.search(text) or _UNSUPPORTED_HEADER.search(hint + " " + text):
        return None
    accounting = text.startswith("(") and text.endswith(")")
    if accounting:
        text = text[1:-1].strip()
    matches = list(_NUMBER.finditer(text))
    if len(matches) != 1:
        return None
    number = matches[0]
    token = number.group().replace(",", "")
    if len(token) > 60 or (accounting and token[:1] in "+-"):
        return None
    outside = text[:number.start()] + " " + text[number.end():]
    negative_currency = outside.lstrip().startswith("-")
    if negative_currency and (accounting or token[:1] in "+-" or not _CURRENCY_RE.search(outside)):
        return None
    if negative_currency:
        outside = outside.replace("-", "", 1)
    money = bool(_MONEY_WORD.search(hint) or _CURRENCY_RE.search(hint + " " + outside))
    local_unit, local_scale, local_ok = _unit_info(outside, money)
    header_unit, header_scale, header_ok = _unit_info(hint, money)
    if (local_unit == "$" and header_unit in _DOLLAR_CODES) or (local_unit == "¥" and header_unit in {"CNY", "JPY"}):
        local_unit = header_unit
    if not local_ok or not header_ok or (local_unit and header_unit and local_unit != header_unit):
        return None
    if local_scale != 1 and header_scale != 1 and local_scale != header_scale:
        return None
    residue = _CURRENCY_RE.sub(" ", outside)
    residue = _UNIT_RE.sub(" ", residue)
    residue = _SCALE_RE.sub(" ", residue)
    if money:
        residue = _SHORT_SCALE.sub(" ", residue)
    if residue.strip():
        return None
    scale = max(local_scale, header_scale)
    try:
        dec = Decimal(token) * scale * (-1 if accounting or negative_currency else 1)
        floating = float(dec)
        if not math.isfinite(floating) or (floating == 0 and dec):
            return None
        if dec == dec.to_integral_value() and abs(dec) > 2**53 - 1:
            return None
        value = int(dec) if dec == dec.to_integral_value() else floating
    except (DecimalException, OverflowError):
        return None
    return value, local_unit or header_unit, scale


def period_key(text):
    """Return the reported period's resolution and calendar coordinates, or None."""
    label = text.strip().upper().translate(_TRANSLATE)
    if not _PERIOD.fullmatch(label):
        return None
    years = re.findall(r"\d{4}", label)
    year = int(years[0]) if years else 0
    if label.startswith("FY"):
        return ("fiscal", year, 0, 0)
    q = re.search(r"([QH])([1-4])", label)
    if q:
        if q[1] == "H" and int(q[2]) > 2:
            return None
        return (q[1], year, int(q[2]), 0)
    q = re.search(r"([一二三四1-4])季度", label)
    if q:
        return ("Q", year, int(q[1]) if q[1].isdigit() else "一二三四".index(q[1]) + 1, 0)
    digits = re.findall(r"\d+", label)
    if len(digits) > 1:
        month, day = int(digits[1]), int(digits[2]) if len(digits) == 3 else 1
        try:
            date(year, month, day)
        except ValueError:
            return None
        return ("date" if len(digits) == 3 else "month", year, month, day)
    return ("year", year, 0, 0)


_PREFIX = re.compile(r"(?P<prefix>[-−]?\s*(?:" + _CURRENCY_RE.pattern + r")\s*)$", re.I)
_SUFFIX = re.compile(r"^\s*(?:" + _SCALE_RE.pattern + "|" + _UNIT_RE.pattern + "|" + _CURRENCY_RE.pattern + r"|[kmb](?![A-Za-z]))", re.I)


def _tokens(raw):
    text = raw.translate(_TRANSLATE)
    dates = list(_PERIOD.finditer(text))
    ids = list(_ID.finditer(text))
    emitted = set()
    tokens = []
    id_index = date_index = 0
    for match in _NUMBER.finditer(text):
        start, end = match.span()
        prefix_start = max(0, start - 48)
        prefix = _PREFIX.search(text[prefix_start:start])
        if prefix:
            start = prefix_start + prefix.start("prefix")
            while text[start].isspace():
                start += 1
        for _ in range(3):
            suffix = _SUFFIX.match(text[end:end + 48])
            if not suffix:
                break
            # In a SQL predicate, the following ORDER BY clause starts a new expression.
            if (suffix.group().strip().lower() == "order" and re.match(r"\s+by\b", text[end+suffix.end():end+suffix.end()+10], re.I)
                    and re.search(r"\b(?:select|where|having)\b|[<>=]\s*$", text[max(0, start-150):start], re.I)):
                break
            end += suffix.end()
        raw_value = raw[start:end]
        parsed = _scalar(raw_value)
        role = "measure" if parsed and parsed[1] else "number"
        while id_index < len(ids) and ids[id_index].end() <= match.start():
            id_index += 1
        while date_index < len(dates) and dates[date_index].end() <= match.start():
            date_index += 1
        ref = ids[id_index] if id_index < len(ids) and ids[id_index].start() <= match.end()-1 < ids[id_index].end() else None
        when = dates[date_index] if date_index < len(dates) and dates[date_index].start() <= match.start() else None
        span = ref if ref else when if role != "measure" else None
        if span:
            if span.span() not in emitted:
                begin, end_ref = span.span()
                tokens.append([raw[begin:end_ref], None, "identifier" if ref else "period", (begin, end_ref)])
                emitted.add(span.span())
        else:
            tokens.append([raw_value, parsed, role, (start, end)])
    for left, right in zip(tokens, tokens[1:]):
        if left[2] in {"identifier", "period"} or right[2] in {"identifier", "period"}:
            continue
        gap = text[left[3][1]:right[3][0]].strip().lower()
        joined_bounds = gap in {"–", "—", "-", "to", "至", "到"} or (not gap and right[0].startswith("-"))
        between = gap == "and" and re.search(r"\bbetween\s*$", text[:left[3][0]], re.I)
        if joined_bounds or between:
            left[2] = right[2] = "range_bound"
            if not gap and right[0].startswith("-"):
                start, end = right[3]
                right[0], right[3] = raw[start+1:end], (start+1, end)
                right[1] = _scalar(right[0])
    yield from tokens


def _narrative(line):
    """A repeated explicit pattern is evidence for two observations of the same metric."""
    text = line.translate(_TRANSLATE)
    clauses = re.split(r"[;；。!?！]|\.(?!\d)|,(?=\s*(?:in\s+)?(?:19|20)\d\d)", text, flags=re.I)
    for clause in clauses:
        clause = clause.strip(" ,")
        dates = list(_PERIOD.finditer(clause))
        if len(dates) != 1 or _NONPOINT.search(clause):
            continue
        period = dates[0]
        value_clause = clause[:period.start()] + " " + clause[period.end():]
        record = re.fullmatch(r"\s*(?:in\s+)?[, :]*\s*(.{1,80}?)\s*(?:\bwas\b|\bwere\b|\breached\b|\btotalled\b|\btotaled\b|\bstood at\b|为|為|达到|達到|=|:)\s*(.+?)\s*", value_clause, re.I)
        if not record:
            continue
        metric = re.sub(r"\s+", " ", record[1].strip(" ,:"))
        metric = re.sub(r"\s+in$", "", metric, flags=re.I)
        # Remove the leading 'In ,' left by a 'In YEAR, metric was amount' clause.
        metric = re.sub(r"^in\s*,\s*", "", metric, flags=re.I)
        if not metric or re.search(r"[,;:!?\d]|\b(?:and|but|while|because)\b", metric, re.I):
            continue
        parsed = _scalar(record[2].strip(), metric)
        if parsed and parsed[1] and period_key(period.group()) is not None:
            yield metric, period.group(), parsed, record[2].strip()


def _two_level_header(table, rows):
    """Reconstruct a ruled header only when its rectangles tile the actual data columns."""
    if table.get("kind") != "ruled" or len(rows) < 4 or not any(not name for name in rows[0][1:]):
        return None
    boxes = table.get("cell_bboxes") or []
    width = len(rows[0])
    if len(boxes) != len(rows) or any(len(row) != width for row in [*rows, *boxes]):
        return None

    def valid(box):
        return (isinstance(box, (tuple, list)) and len(box) == 4
                and all(isinstance(n, (int, float)) and math.isfinite(n) for n in box)
                and box[0] < box[2] and box[1] < box[3])

    def close(a, b):
        return abs(a - b) <= 0.75  # PDF points; allow sub-point rounding at one shared ruling.

    body = boxes[2]
    if not all(valid(box) for box in body):
        return None
    if any(not close(body[j][2], body[j + 1][0]) for j in range(width - 1)):
        return None
    for row in boxes[2:]:
        if not all(valid(box) and close(box[0], body[j][0]) and close(box[2], body[j][2])
                   and close(box[1], row[0][1]) and close(box[3], row[0][3]) for j, box in enumerate(row)):
            return None
    groups = []
    header_top = boxes[0][0]
    if not valid(header_top):
        return None
    body_y = body[0][1]
    middle_y = None
    j = 0
    while j < width:
        top, name = boxes[0][j], rows[0][j]
        if not name or not valid(top) or not close(top[0], body[j][0]) or not close(top[1], header_top[1]):
            return None
        last = next((k for k in range(j, width) if close(top[2], body[k][2])), None)
        if last is None or any(rows[0][k] or boxes[0][k] is not None for k in range(j + 1, last + 1)):
            return None
        parent = (" ".join(name.split()), f"{table['id']}-r1-c{j+1}")
        if close(top[3], body_y):
            if last != j or rows[1][j] or boxes[1][j] is not None:
                return None
            groups.append([parent])
        else:
            # The first column supplies a row key. A merged group over that column is ambiguous.
            if j == 0 or not top[1] < top[3] < body_y or (middle_y is not None and not close(top[3], middle_y)):
                return None
            middle_y = top[3]
            for k in range(j, last + 1):
                leaf, label = boxes[1][k], rows[1][k]
                if (not label or not valid(leaf) or not close(leaf[0], body[k][0]) or not close(leaf[2], body[k][2])
                        or not close(leaf[1], middle_y) or not close(leaf[3], body_y)):
                    return None
                groups.append([parent, (" ".join(label.split()), f"{table['id']}-r2-c{k+1}")])
        j = last + 1
    return groups if middle_y is not None else None


def analyze_numbers(pages):
    facts, charts, warnings = [], [], []

    def add_fact(raw, parsed, role, page, source, quote):
        value, unit, scale = parsed or (None, "", 1)
        fact = {"id": f"f{len(facts) + 1}", "raw": raw, "value": value, "unit": unit,
                "scale": scale, "role": role, "source_id": source, "page": page, "quote": quote}
        facts.append(fact)
        return fact

    def chart(metric, observations, temporal, page):
        if len(observations) < 2:
            return
        labels = [point["label"] for point in observations]
        units = {point["unit"] for point in observations}
        if len(set(labels)) != len(labels) or len(units) != 1 or "" in units:
            return
        if temporal:
            keys = [period_key(label) for label in labels]
            if None in keys or len({(key[0], bool(key[1])) for key in keys}) != 1 or len(set(keys)) != len(keys):
                return
            observations = [p for _, p in sorted(zip(keys, observations), key=lambda v: v[0])]
        scaled = any(o["scale"] != 1 for o in observations)
        display = re.sub(r"\s*[(（][^()（）]*[)）]\s*$", "", metric).strip() if scaled else metric
        charts.append({"id": f"chart-{len(charts) + 1}", "title": display or metric, "source_header": metric, "type": "line" if temporal else "bar",
                       "unit": next(iter(units)), "points": observations,
                       "explanation": f"{len(observations)} cited observations of {metric} on page {page}. "
                                      + ("Values are ordered by the reported periods." if temporal else "Each bar represents one source category.")
                                      + (f" Source magnitudes have been converted to {observations[0]['unit']}." if scaled else "")})

    def point(label, fact):
        fields = ("value", "unit", "scale", "raw", "page", "source_id", "quote", "unit_source_id", "label_source_id", "header_source_id", "header_source_ids")
        return {key: fact[key] for key in fields if key in fact} | {"label": label, "fact_id": fact["id"]}

    def table_analysis(table, page, note):
        rows = [[_text(val) for val in row] for row in table["rows"]]
        if not rows or not rows[0]:
            return
        groups = _two_level_header(table, rows)
        header = [" — ".join(text for text, _ in col) for col in groups] if groups else rows[0]
        data_start = 2 if groups else 1
        width = len(header)
        across = width >= 3 and all(period_key(v) for v in header[1:])
        unit_columns = [i for i, name in enumerate(header) if _UNIT_COL.fullmatch(name)]
        uniform = width >= 2 and all(len(row) == width for row in rows)
        cols = {}
        bad_series = set()
        labels_per_series = {}
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                sid = f"{table['id']}-r{i+1}-c{j+1}"
                data = bool(i >= data_start and j and j < width and j not in unit_columns)
                name = (row[0] if across else header[j]) if data else ""
                hint = name
                if data and groups:
                    # A reported period in a leaf header is a dimension and carries no measurement unit.
                    hint = " ".join(text for text, _ in groups[j] if not period_key(text))
                row_unit = " ".join(row[k] for k in unit_columns if k < len(row)) if data and not across else ""
                if row_unit:
                    hint += " " + row_unit
                apply_note = bool(data and note and _MONEY_WORD.search(name) and not _unit_info(hint)[0])
                if apply_note:
                    hint += " " + note[1]
                label = (header[j] if across else row[0]) if data else ""
                series = i if across else j
                if data and label and not _TOTAL.fullmatch(label):
                    labels_per_series.setdefault(series, []).append(label.casefold())
                if not val:
                    continue
                raw_parsed = _scalar(val, hint) if data and not _ID_HEADER.search(name) else None
                if raw_parsed and raw_parsed[1]:
                    quote = f"{name} | {label} | {val}"
                    if row_unit:
                        quote += f" | Unit: {row_unit}"
                    fact = add_fact(val, raw_parsed, "measure", page, sid, quote)
                    col_heading = f"{table['id']}-r1-c{j+1}"
                    row_heading = f"{table['id']}-r{i+1}-c1"
                    fact["header_source_id"], fact["label_source_id"] = (row_heading, col_heading) if across else (col_heading, row_heading)
                    if groups:
                        fact["header_source_ids"] = [sid for _, sid in groups[j]]
                        fact["header_source_id"] = fact["header_source_ids"][-1]
                    if unit_columns and not across:
                        fact["unit_source_id"] = f"{table['id']}-r{i+1}-c{unit_columns[0]+1}"
                    if apply_note:
                        fact["unit_source_id"] = note[0]
                        fact["quote"] += f" | {note[1]}"
                    if label and not _TOTAL.fullmatch(label):
                        cols.setdefault(series, (name, []))[1].append(point(label, fact))
                else:
                    if i >= data_start and j == 0 and re.fullmatch(r"\d+_\d+(?:_\d+)*", val):
                        add_fact(val, None, "identifier", page, sid, val)
                        continue
                    for raw, parsed, role, _ in _tokens(val):
                        if data and _ID_HEADER.search(name):
                            role = "identifier"
                        add_fact(raw, parsed, role, page, sid, val)
                    if data and val.casefold() not in _MISSING and not _TOTAL.fullmatch(label):
                        bad_series.add(series)
        if not uniform or any(not h for h in header[1:]) or len(set(h.casefold() for h in header)) != width or len(unit_columns) > 1:
            warnings.append(f"{table['id']}: irregular grid or ambiguous headers; numeric evidence retained.")
            return
        if not across:
            for j in range(1, width):
                distinct = {r[j] for r in rows[data_start:] if r[j].casefold() not in _MISSING}
                extra_dimension = (len(distinct) > 1 and (all(period_key(v) for v in distinct)
                                   or all(not _NUMBER.search(v) for v in distinct)))
                if j not in unit_columns and j not in cols and extra_dimension:
                    warnings.append(f"{table['id']}: more than one varying category; check the table before comparing rows.")
                    return
            if re.fullmatch(r"metric|measure|indicator|kpi|指标|指標|统计指标", header[0], re.I):
                return
        if not across and (_ID_HEADER.search(header[0]) and not all(period_key(r[0]) for r in rows[data_start:] if r[0] and not _TOTAL.fullmatch(r[0]))):
            return
        for series, (name, points) in cols.items():
            labels = labels_per_series.get(series, [])
            if not name or series in bad_series or any(n > 1 for n in Counter(labels).values()):
                warnings.append(f"{table['id']}: skipped {name!r}; unclear, repeated or qualified observations.")
                continue
            if len({p["unit"] for p in points}) > 1:
                warnings.append(f"{table['id']}: skipped {name!r}; units differ.")
                continue
            times = [period_key(p["label"]) for p in points]
            if any(times) and not all(times):
                continue
            if not any(times) and any(_scalar(p["label"]) for p in points):
                continue
            # A line through an unreported cell would visually interpolate a missing observation.
            missing = len(labels) > len(points)
            if missing:
                warnings.append(f"{table['id']}: {name!r} contains missing observations; only reported values are shown as bars.")
            chart(name, points, bool(times and all(times)) and not missing, page)

    for page in pages:
        number = page["number"]
        for table in page.get("tables", []):
            notes = []
            bounds = table.get("bbox")
            if bounds and len(page["tables"]) == 1:
                for line in page.get("lines", []):
                    box = line.get("bbox")
                    if not box or box[0] > bounds[2] or box[2] < bounds[0]:
                        continue
                    gap = min(abs(box[3] - bounds[1]), abs(box[1] - bounds[3]))
                    if gap > 38 or line.get("table_id") or line.get("source") == "ocr":
                        continue
                    match = re.fullmatch(r"\s*(?:unit(?:s)?|单位|單位)\s*[:：]\s*(.{1,40}?)\s*[.。]?\s*", line["text"], re.I)
                    if match and _scalar("1 " + match[1]):
                        notes.append((line["id"], match[1]))
            table_analysis(table, number, notes[0] if len(notes) == 1 else None)
        active = {}
        previous_keys = set()
        for line in page.get("lines", []):
            source, text = line["id"], line["text"]
            entries = []
            if not line.get("table_id"):
                for raw, parsed, role, _ in _tokens(text):
                    fact = add_fact(raw, parsed, role, number, source, text)
                    if line.get("source") == "ocr":
                        fact["confidence"] = line.get("confidence")
                    entries.append(fact)
            usable = not line.get("table_id") and (line.get("source") != "ocr" or (line.get("confidence") or 0) >= 80)
            current = set()
            for metric, label, parsed, raw in _narrative(text) if usable else ():
                if not entries:
                    continue
                fact = next((x for x in entries if x["raw"].translate(_TRANSLATE) == raw and x["role"] in {"number", "measure"}), None)
                if fact is None:
                    fact = add_fact(raw, parsed, "measure", number, source, text)
                else:
                    entries.remove(fact)
                    fact.update(value=parsed[0], unit=parsed[1], scale=parsed[2], role="measure")
                key = (metric.casefold(), parsed[1])
                current.add(key)
                active.setdefault(key, (metric, []))[1].append(point(label, fact))
            for key in previous_keys - current:
                metric, points = active.pop(key)
                chart(metric, points, True, number)
            previous_keys = current
        for metric, points in active.values():
            chart(metric, points, True, number)
    return {"facts": facts, "charts": charts, "warnings": warnings}
