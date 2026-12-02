"""Connect an author's dated explanation to a uniquely identifiable series change."""

import math
import re
import unicodedata
from collections import defaultdict
from datetime import date

from .numbers import _CURRENCY_RE, _SCALE_RE, _UNIT_RE, period_key


# Capture invalid but date-shaped expressions whole: Q5 2025 or 2025-02-30
# must never fall through to a match for the annual observation "2025".
_PERIOD_MENTION = re.compile(
    r"(?<![a-z0-9])(?:FY\s*\d{4}(?:/\d{2,4})?|[QH]\d+[ -]+\d{4}|"
    r"\d{4}[- /]?[QH]\d+|\d{4}[-/]\d+(?:[-/]\d+)?|[QH]\d+)(?![a-z0-9])"
    r"|(?<!\d)(?:19|20)\d{2}年(?:第?[一二三四五六七八九十\d]+季度|\d+月(?:\d+日)?)?"
    r"|(?<![a-z0-9])(?:19|20)\d{2}(?![a-z0-9])", re.I,
)
_OTHER_BASIS = re.compile(
    r"\b(?:yoy|qoq|mom|versus|vs|relative to|compared (?:with|to)|than|later|following|next|previous)\b"
    r"|\b(?:year|quarter|month)[ -](?:on|over)[ -](?:year|quarter|month)\b"
    r"|同比|环比|較|较|相较|次年|次月|下一季|下季度|上季度|去年|上月|随后|之后", re.I,
)
_UP = r"\b(?:rose|increased|grew|climbed|surged|went up)\b|增长|增加|上升|上涨|提高|攀升"
_DOWN = r"\b(?:fell|decreased|declined|dropped|shrank|went down)\b|下降|下跌|降低|减少|下滑|回落"
_ADVERB = r"(?:\b(?:slightly|sharply|steadily|substantially|significantly)\b|明显|显著|有所|小幅|大幅|持续)"
_MOVEMENT = re.compile(
    rf"^(.+?)\s*(?:\b(?:has|have|had)\s+)?(?:{_ADVERB}\s*)?(?P<trend>{_UP}|{_DOWN})"
    rf"(?:\s*{_ADVERB})?$", re.I,
)


def _normalize(text):
    result = " ".join(unicodedata.normalize("NFKC", str(text)).split())
    return re.sub(r"(?<=[\u3400-\u9fff])\s+(?=[\u3400-\u9fff])", "", result)


def _unit_annotation(text):
    remainder = text
    for pattern in (_CURRENCY_RE, _UNIT_RE, _SCALE_RE):
        remainder = pattern.sub(" ", remainder)
    return bool(text.strip()) and not remainder.strip(" ,")


def _metric_name(title):
    title = _normalize(title)
    end = re.search(r"\s*[\[(]([^()\[\]]+)[\])]$", title)
    if end and _unit_annotation(end[1]):
        return title[:end.start()].strip()
    for separator in re.finditer(r"\s+in\s+|\s*[,–—:]\s*|\s+", title, re.I):
        suffix = title[separator.end():]
        if _unit_annotation(suffix) and (
            not separator.group().isspace() or _CURRENCY_RE.search(suffix)
            or _SCALE_RE.search(suffix) or "%" in suffix
        ):
            return title[:separator.start()].strip()
    return title


def _period(label):
    label = _normalize(label)
    key = period_key(label)
    if not key or not 1900 <= key[1] <= 2099 or (key[0] == "H" and key[2] > 2):
        return None
    if key[0] == "fiscal" and "/" in label:
        return None
    return key


def _ordinal(key):
    grain, year, subperiod, day = key
    if grain == "date":
        return date(year, subperiod, day).toordinal()
    periods_per_year = {"Q": 4, "H": 2, "month": 12}
    return year * periods_per_year[grain] + subperiod if grain in periods_per_year else year


def _claim(relation):
    if relation.get("kind") != "cause" or not relation.get("source_ids"):
        return None
    quote = _normalize(relation.get("quote", ""))
    if _OTHER_BASIS.search(quote):
        return None
    periods = set()
    for match in _PERIOD_MENTION.finditer(quote):
        label = match.group()
        if re.fullmatch(r"\d{4}", label) and not re.search(
                r"\b(?:in|during|for|throughout)\s*$", quote[:match.start()], re.I):
            return None
        periods.add(_period(label))
    if len(periods) != 1 or None in periods:
        return None

    # Match the complete grammatical subject and its signed movement. This
    # keeps "cost of revenue" and "revenue growth" distinct from "revenue".
    target = _normalize(relation.get("target", ""))
    dated = re.sub(r"(?:\b(?:in|during|for|throughout)\s+|[在于])?(?:" + _PERIOD_MENTION.pattern
                   + r")(?:期间)?", " ", target, flags=re.I)
    movement = _MOVEMENT.fullmatch(_normalize(dated).strip(" ,，.。"))
    if not movement:
        return None
    subject = re.sub(r"^the\s+", "", movement[1].strip(), flags=re.I).casefold()
    sign = 1 if re.fullmatch(_UP, movement["trend"], re.I) else -1
    return subject, periods.pop(), sign


def _index_series(charts):
    index = defaultdict(list)
    for chart in charts:
        if chart.get("type") != "line" or not chart.get("unit"):
            continue
        metric = _metric_name(chart.get("title", ""))
        dated = []
        for point in chart.get("points", []):
            key = _period(point.get("label", ""))
            value = point.get("value")
            if (not key or not point.get("source_id") or point.get("unit", chart["unit"]) != chart["unit"]
                    or isinstance(value, bool) or not isinstance(value, (int, float))
                    or isinstance(value, float) and not math.isfinite(value)):
                break
            dated.append((key, point))
        else:
            keys = [key for key, _ in dated]
            if not keys or len({key[0] for key in keys}) != 1 or len(set(keys)) != len(keys):
                continue
            previous = None
            for key, point in sorted(dated, key=lambda item: item[0]):
                prior = previous[1] if previous and _ordinal(key) == _ordinal(previous[0]) + 1 else None
                index[metric.casefold(), key].append((chart, metric, point, prior))
                previous = key, point
    return index


def connect_evidence(charts, relations):
    """Return directionally consistent observations, without inferring causality.

    Require an exact metric subject, one explicit year-qualified period, and
    adjacent periods at a consistent grain. Withhold ambiguous chart matches,
    including when just one of two possible series agrees with the claim.
    """
    series = _index_series(charts)
    connections = []
    for relation in relations:
        claim = _claim(relation)
        if not claim:
            continue
        subject, period, sign = claim
        matches = series.get((subject, period), [])
        if len(matches) != 1:
            continue
        chart, metric, point, previous = matches[0]
        if not previous or sign * (point["value"] - previous["value"]) <= 0:
            continue
        connections.append({
            "chart_id": chart["id"], "relation_id": relation["id"], "metric": metric, "unit": chart["unit"],
            "point_label": point["label"], "point_value": point["value"], "point_source_id": point["source_id"],
            "previous_label": previous["label"], "previous_value": previous["value"],
            "previous_source_id": previous["source_id"], "relation_source_ids": list(relation["source_ids"]),
            "page": relation["page"],
        })
    return connections
