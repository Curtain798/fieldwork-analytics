"""Extract numbered headings with line-level evidence, preserving observed hierarchy."""

from collections import defaultdict
from dataclasses import dataclass
import re
from statistics import median


_DIGITS = r"[1-9]\d{0,2}(?:\.(?:0|[1-9]\d{0,2})){0,5}"
_HAN = r"[零〇一二三四五六七八九十百千两壹贰叁肆伍陆柒捌玖拾佰仟]+"
_ENGLISH = re.compile(
    rf"^(part|chapter|section|subsection|appendix)\s+({_DIGITS}|[IVXLCDM]+|[A-Z])"
    r"(?=$|\s|[:：.\-–—])(?:\s*[:：.\-–—]\s*|\s+)?(.*)$", re.I
)
_CHINESE = re.compile(rf"^第\s*({_HAN}|\d{{1,3}})\s*([编篇部章节])\s*[：:、.\-—]?\s*(.*)$")
_APPENDIX = re.compile(rf"^附[录錄]\s*([A-Z]|{_HAN}|\d{{1,3}})\s*[：:、.\-—]?\s*(.*)$")
_NUMBERED = re.compile(rf"^({_DIGITS})(?:[.、:：]\s*|\s+)(\D.*)$")
_CN_NUMBERED = re.compile(rf"^({_HAN})、\s*(\D.*)$")
_PROSE = re.compile(
    r"^(?:shows?|explains?|discuss(?:es)?|describes?|provides?|covers?|presents?|"
    r"contains?|compares?|is|was|will|has|lists?|requires?|of|in|above|below)\b|"
    r"^(?:所述|指出|表明|介绍了|介绍过|描述了|显示|提出了|所提到|中的|中提到)", re.I
)
_BULLET = re.compile(
    r"^(?:click|enter|press|select|choose|install|run|open|close|add|remove|repeat|"
    r"turn|put|wash|stir|mix|pour|read|write|use|start|make|store)\s|^(?:点击|按下|加入|输入|打开|选中|勾选)", re.I
)
_UNIT = re.compile(
    r"^(?:USD|AUD|GBP|EUR|CNY|dollars?|million|billion|percent|percentage|kg|km|mg|"
    r"cm|mm|ms|hours?|days?|units?|people|participants?|items?)\b|^(?:元|万元|亿元|公斤|个|米|人|件|天|%)", re.I
)
_TOC = re.compile(r"^(?:table\s+of\s+contents|contents|目\s*[录錄])\s*[:：]?$", re.I)
_LEADERS = re.compile(r"(?:\.\s*){3,}|…|⋯|·{3,}|\s{2,}\d{1,4}\s*$")
_REFERENCE = re.compile(r"https?://|\[[^\]]+\]\s*[,;()]\s*(?:pages?|pp?\.)\s*\d|"
                        r"(?:[,;()]\s*page\s+\d+)(?:\W|$)", re.I)
_CHINESE_DIGITS = dict(zip("一二三四五六七八九", range(1, 10)))
_CHINESE_DIGITS.update(dict(zip("壹贰叁肆伍陆柒捌玖", range(1, 10))))
_CHINESE_DIGITS.update({"两": 2, "零": 0, "〇": 0})
_CHINESE_UNITS = {"十": 10, "拾": 10, "百": 100, "佰": 100, "千": 1000, "仟": 1000}


def _number_key(raw):
    if re.fullmatch(_HAN, raw):
        total = current = 0
        for ch in raw:
            if ch in _CHINESE_UNITS:
                total += (current or 1) * _CHINESE_UNITS[ch]
                current = 0
            else:
                current = _CHINESE_DIGITS[ch]
        return str(total + current)
    return raw.upper()


@dataclass
class _Heading:
    kind: str
    path: tuple
    label: str
    page: int
    source: str
    position: int
    prominent: bool


def _parse(text, page, line, position, prominent):
    if _LEADERS.search(text) or _REFERENCE.search(text) or len(text) > 120 or len(text.split()) > 18:
        return None
    label = " ".join(text.split())
    match = _ENGLISH.fullmatch(label)
    if match:
        kind, number, title = match.groups()
        kind = kind.lower()
        path = tuple(number.upper().split("."))
    elif match := _CHINESE.fullmatch(label):
        number, marker, title = match.groups()
        kind = {"编": "part", "篇": "part", "部": "part", "章": "chapter", "节": "section"}[marker]
        path = (_number_key(number),)
    elif match := _APPENDIX.fullmatch(label):
        number, title = match.groups()
        kind, path = "appendix", (number,)
    elif match := _NUMBERED.fullmatch(label):
        number, title = match.groups()
        kind, path = "number", tuple(number.split("."))
    elif match := _CN_NUMBERED.fullmatch(label):
        number, title = match.groups()
        kind, path = "han-number", (_number_key(number),)
    else:
        return None
    title = title.strip()
    if title and (not any(c.isalpha() for c in title) or _PROSE.search(title)
                  or re.search(r"[。！？!?;；]|[.]$", title) or title[0] in "),，;；%％"):
        return None
    if kind in {"number", "han-number"} and (title[:1].isdigit() or _BULLET.match(title) or _UNIT.match(title)):
        return None
    return _Heading(kind, path, label, page, line["id"], position, prominent)


def _structured(headings):
    """Bare numbering needs layout or an adjacent, consistent section sequence."""
    previous = {}
    peers = defaultdict(list)
    for i, item in enumerate(headings):
        if item.kind in {"chapter", "part", "appendix"}:
            previous.clear()
        if item.kind in {"number", "han-number"}:
            key = (item.kind, item.path[:-1])
            if key in previous:
                j = previous[key]
                peers[i].append(headings[j])
                peers[j].append(item)
            previous[key] = i
    for idx, heading in enumerate(headings):
        if heading.kind not in {"number", "han-number"} or heading.prominent:
            yield heading
            continue
        # Use the nearest heading candidates; a distant unrelated list cannot validate this one.
        neighbours = headings[max(idx - 1, 0):idx] + headings[idx + 1:idx + 2] + peers[idx]
        for other in neighbours:
            parent_path = len(heading.path) > 1 and other.path == heading.path[:-1]
            child_path = len(other.path) > 1 and other.path[:-1] == heading.path
            if parent_path or child_path:
                yield heading
                break
            if (other.kind == heading.kind and other.path[:-1] == heading.path[:-1]
                    and heading.path[-1].isdigit() and other.path[-1].isdigit()
                    and int(other.path[-1]) - int(heading.path[-1]) == (1 if other.position > heading.position else -1)
                    and (other.page != heading.page or abs(other.position - heading.position) >= 2)):
                yield heading
                break


def _parent_index(heading, active):
    for i in range(len(active) - 1, -1, -1):
        parent, _ = active[i]
        if heading.kind in {"number", "section", "subsection"} and len(heading.path) > 1:
            if (len(parent.path) < len(heading.path) and parent.path == heading.path[:len(parent.path)]
                    and parent.kind in {"number", "chapter", "section", "subsection"}):
                return i
            continue
        allowed = {
            "part": (), "appendix": (), "chapter": ("part",),
            "section": ("chapter", "part", "appendix"),
            "subsection": ("section", "chapter", "appendix"),
            "number": ("chapter", "appendix"), "han-number": ("chapter", "section", "appendix"),
        }
        if parent.kind in allowed[heading.kind]:
            return i
    return None


def document_outline(pages):
    """Return only source-backed, numbered document headings in reading order."""
    headings, margins, margin_sources = [], defaultdict(set), set()
    position = 0
    for page in pages:
        lines = [ln for ln in page.get("lines", []) if ln.get("id") and not ln.get("table_id")]
        if any(_TOC.fullmatch(ln.get("text", "").strip()) for ln in lines):
            continue
        heights = [ln["bbox"][3] - ln["bbox"][1] for ln in lines if ln.get("bbox")]
        body = median(heights) if heights else 0
        for idx, ln in enumerate(lines):
            position += 1
            text = ln.get("text", "").strip()
            if not text or (ln.get("confidence") is not None and ln["confidence"] < 70):
                continue
            box = ln.get("bbox")
            prominent = bool(box and body > 0 and box[3] - box[1] >= 1.14 * body)
            candidate = _parse(text, page["number"], ln, position, prominent)
            if not candidate:
                continue
            if candidate.kind == "number" and len(candidate.path) == 1 and not prominent:
                # Plain body-size "1. Precision" is indistinguishable from a numbered-list item.
                # Short footnotes often begin with a superscript digit that becomes plain text.
                if (re.match(r"^\d{1,3}[.、:：]", text) or
                        (box and page.get("height") and box[1] >= page["height"] * 0.83)):
                    continue
            # A detached page number on the same baseline is common in PDF contents pages.
            if box and any(re.fullmatch(r"\d{1,4}", n.get("text", "").strip()) and n.get("bbox")
                           and n["bbox"][0] > box[2] + 12 and abs(n["bbox"][1] - box[1]) < 3
                           for n in lines[max(0, idx - 1):idx + 2]):
                continue
            headings.append(candidate)
            height = page.get("height")
            if box and height and (box[1] < height * 0.085 or box[3] > height * 0.935):
                signature = (candidate.label.casefold(), round(box[1] / height, 2))
                margins[signature].add(candidate.page)
                margin_sources.add((candidate.source, signature))
    repeated = {source for source, signature in margin_sources if len(margins[signature]) >= 2}
    headings = [h for h in headings if h.source not in repeated]
    result, active = [], []
    seen = set()
    for h in _structured(headings):
        index = _parent_index(h, active)
        parent_id = active[index][0].source if index is not None else None
        key = (parent_id, h.label.casefold())
        if key in seen:
            continue
        seen.add(key)
        level = active[index][1] + 1 if index is not None else len(h.path)
        result.append({"label": h.label, "level": level, "page": h.page,
                       "source_id": h.source, "parent_source_id": parent_id})
        active = (active[:index + 1] if index is not None else []) + [(h, level)]
    return result
