"""Find explicit discourse links and retain the sentences and lines supporting them.

Each edge records the author's wording. A cause goes from reason to consequence,
a condition from premise to outcome, and a sequence from earlier to later.
Contrast preserves reading order and is symmetric in meaning.
"""

import math
import re


_HAN = r"[\u3400-\u9fff]"
_ENDS = re.compile(r"[。！？!?]|\.(?=\s|$)")
_ABBREVIATION = re.compile(r"(?:\b(?:mr|mrs|ms|dr|prof|fig|eq|vs|e\.g|i\.e)|(?:\b[A-Z]\.)+[A-Z])\.$", re.I)
_UNCERTAIN_CAUSE = re.compile(
    r"\b(?:not|never|no|might|may|can|could|would|will|possibly|perhaps|likely|unlikely|hypothetical"
    r"|potentially|unclear|uncertain|whether|if|unless|hypothe[st]\w*|speculat\w*|assuming|suggest\w*)\b"
    r"|\b(?:fail(?:s|ed)?|unable|appear(?:s|ed)?)\s+to\b|\bin theory\b"
    r"|n['’]t\b|未必|没有|不能|并非|并不|不一定|不会|并未|未能|未证实|可能|或许|尚不|"
    r"无法|不(?:是)?(?:会)?(?:导致|造成|引起|源于|因为|由于)|未(?:导致|造成|引起)|"
    r"据推测|推测|假设|假如|如果|是否|若|(?:或将|可|容易)(?:导致|引起|造成)",
    re.I,
)
_CROSS = (
    ("cause", re.compile(r"^(?:therefore\b|consequently\b|as a result\b(?!\s+of)|因此|因而|所以)", re.I)),
    ("contrast", re.compile(r"^(?:however\b|in contrast\b(?!\s+(?:to|with))|nevertheless\b|然而|相比之下|但是)", re.I)),
    ("sequence", re.compile(r"^(?:next\s*,|subsequently\b|afterwards\b|然后|接着|随后)", re.I)),
)
_FUNCTION_WORDS = {"this", "that", "it", "they", "the", "not", "但是", "然后", "因此", "所以", "这", "其"}
_PUNCT = " \t\n,，;；:：.。!！?？"
_IF_PREFACE = re.compile(
    r"^(?:(?:also|first|second|finally|however|moreover|therefore|hence|conversely|indeed|so|"
    r"for (?:example|instance)|in particular|more generally)\s*,\s*|(?:note|notice|recall) that\s+)(?=if\b)",
    re.I,
)


def _clean(text):
    return text.strip(_PUNCT)


def _parts(left, right, kind, reverse=False):
    left, right = _clean(left), _clean(right)
    for part in (left, right):
        if (not part or len(part) > 280 or part.casefold() in _FUNCTION_WORDS
                or not any(ch.isalpha() for ch in part)):
            return None
    if kind == "cause" and _UNCERTAIN_CAUSE.search(left + " " + right):
        return None
    if left.casefold() == right.casefold():
        return None
    return (kind, right, left) if reverse else (kind, left, right)


def _inline(sentence):
    text = _IF_PREFACE.sub("", _clean(sentence))
    # A comma in a thousands group (e.g. "1,000") does not end a premise.
    delim = r"(?:，|,(?!\d))\s*"
    clauses = (
        ("condition", rf"^if\s+(.+?){delim}then\s+(.+)$", False),
        ("condition", rf"^(?:if\s+|如果|若是|若|假如)(.+?){delim}(?:then\s+|那么|则)?(.+)$", False),
        ("condition", r"^if\s+(.+?)\s+then\s+(.+)$", False),
        ("condition", rf"^当(.+?)时{delim}(.+)$", False),
        ("condition", r"^(?:如果|假如|只要|若)(.+?)[，,]?\s*(?:那么|就|则)(.+)$", False),
        ("cause", rf"^(?:because\s+(?:of\s+)?|due to\s+|因为|由于)(.+?){delim}(?:所以|因此|因而)?(.+)$", False),
        ("contrast", rf"^(?:although\s+|even though\s+|虽然|尽管)(.+?){delim}(?:但(?:是)?|然而)?(.+)$", False),
        ("sequence", rf"^(?:after\s+)(.+?){delim}(.+)$", False),
        ("sequence", rf"^(?:before\s+)(.+?){delim}(.+)$", True),
        ("sequence", r"^(?:first\b\s*[,，]?\s*|首先|先)(.+?)(?:[,;]\s*(?:and\s+)?then\b|[，,；;]?\s*(?:然后|接着|随后|再))\s*[,，]?\s*(.+)$", False),
    )
    for kind, pattern, reverse in clauses:
        match = re.fullmatch(pattern, text, re.I)
        if match:
            return _parts(*match.groups(), kind, reverse)

    # More specific passive and reverse constructions precede active causes.
    split_rules = (
        ("condition", r"\s+if\s+", True),
        # "results from/in" can also introduce a source/location for reported results.
        ("cause", r"\s+(?:because(?:\s+of)?|due to|owing to|as a result of|(?:was|were|is|are)\s+(?:caused|driven)\s+by|(?:was|is)\s+(?:a|the)\s+(?:direct\s+)?result\s+of|resulted\s+from)\s+|(?:是)?因为|源于|归因于", True),
        ("cause", r"\s+(?:cause[sd]?|resulted\s+in|(?:led|leads?|leading)\s+to)\s+|导致|造成|引起", False),
        ("cause", r"(?:[,;]\s*(?:therefore|consequently)\b|[，；,;]\s*(?:因此|因而|所以))\s*[,，]?\s*", False),
        ("contrast", r"\s*[,;]?\s*\b(?:whereas|but)\b\s+|[;,]\s*(?:however|in contrast)\s*[,，]\s*|[，；,;]\s*(?:但(?:是)?|然而|相比之下)\s*[,，]?\s*", False),
        ("sequence", r"\s+(?:is|was)\s+followed\s+by\s+|[,;]\s*(?:and\s+)?then\b\s*[,，]?\s*|[，；,;]\s*(?:然后|随后|接着)", False),
    )
    for kind, marker, reverse in split_rules:
        found = re.search(marker, text, re.I)
        if found:
            if kind == "cause" and _UNCERTAIN_CAUSE.search(text):
                return None
            if kind == "contrast" and re.search(r"\bnot (?:only|just|merely|simply)\b|不仅|不但|不只|不光", text, re.I):
                return None
            if kind == "cause" and re.match(r"of\b", text[found.end():], re.I):
                return None
            if kind == "condition" and re.search(
                r"\b(?:even|only|as|what)\s+if\b|\b(?:ask|check|test|determine|assess|investigate|wonder|know|see|examine|control|indicate|specify)(?:s|ed)?\b",
                text[:found.end()], re.I,
            ):
                return None
            if kind == "condition" and re.search(r",\s*then\b|;|^\s*then\b", text[found.end():], re.I):
                return None
            return _parts(text[:found.start()], text[found.end():], kind, reverse)
    return None


def _cross_marker(text):
    for kind, marker in _CROSS:
        match = marker.match(text)
        if match:
            return kind, match.end()
    return None


def _continues(previous, current):
    # Without geometry, evidence stays on one extracted line.
    boxes = [line.get("bbox") for line in (previous, current)]
    if any(not isinstance(b, (list, tuple)) or len(b) != 4
           or not all(isinstance(x, (int, float)) and math.isfinite(x) for x in b)
           for b in boxes):
        return False
    a, b = boxes
    height = min(a[3] - a[1], b[3] - b[1])
    if (height <= 0 or b[1] <= a[1] or not -0.25 * height <= b[1] - a[3] <= 1.1 * height
            or abs(b[0] - a[0]) > 1.6 * height or min(a[2], b[2]) <= max(a[0], b[0])):
        return False
    before, after = previous["text"].strip(), current["text"].strip()
    if re.search(r"[.!?。！？]$", before):
        return _cross_marker(after) is not None
    if re.search(r"[:：]$", before) or re.match(r"^(?:[•●▪]|\d+[.)、]\s)", after):
        return False
    connector = re.match(r"^(?:because|if|whereas|but|then|due to)\b|因为|由于|导致|因此|所以|然而|但是|然后|接着|随后", after, re.I)
    started = re.search(r"\b(?:if|because|whereas|although|first)\b|如果|假如|因为|由于|虽然|首先", before, re.I)
    if connector or started:
        return True
    if before.endswith((",", "，")):
        return True
    if re.search(_HAN, before) and re.search(_HAN, after):
        return len(before) >= 14
    return len(before.split()) >= 4 and after[:1].islower()


def _paragraphs(lines):
    paragraph = []
    for line in lines:
        confidence = line.get("confidence")
        usable = (line.get("id") and str(line.get("text") or "").strip() and not line.get("table_id")
                  and not (isinstance(confidence, (int, float)) and confidence < 60))
        if not usable or (paragraph and not _continues(paragraph[-1], line)):
            if paragraph:
                yield paragraph
            paragraph = []
        if usable:
            paragraph.append(line)
    if paragraph:
        yield paragraph


def _sentences(lines):
    pieces, spans = [], []
    offset = 0
    for line in lines:
        text = " ".join(line["text"].split())
        # A wrapped Chinese line need not introduce a new word boundary.
        if pieces and not (re.search(_HAN + r"$", pieces[-1]) and re.match(_HAN, text)):
            pieces.append(" ")
            offset += 1
        pieces.append(text)
        spans.append((offset, offset + len(text), line["id"]))
        offset += len(text)
    paragraph = "".join(pieces)
    start, first_line = 0, 0
    for mark in re.finditer(_ENDS.pattern + r"|\Z", paragraph):
        end = mark.end()
        if mark.group() == "." and _ABBREVIATION.search(paragraph[max(start, end - 12):end]):
            continue
        while start < end and paragraph[start].isspace():
            start += 1
        if start < end:
            while first_line < len(spans) and spans[first_line][1] <= start:
                first_line += 1
            ids = []
            index = first_line
            while index < len(spans) and spans[index][0] < end:
                ids.append(spans[index][2])
                index += 1
            yield paragraph[start:end], ids
        start = end


def analyze_relations(pages):
    """Return cited, explicit links, taking one outer relationship per sentence."""
    edges = []
    for page in pages:
        for paragraph in _paragraphs(page.get("lines", [])):
            previous = None
            for sentence, ids in _sentences(paragraph):
                if len(sentence) > 650 or sentence.endswith(("?", "？")):
                    previous = None
                    continue
                quote, source_ids = sentence, ids
                cross = _cross_marker(sentence)
                if cross and previous:
                    prior, prior_ids = previous
                    kind, stop = cross
                    relation = _parts(prior, sentence[stop:], kind)
                    quote = prior + " " + sentence
                    source_ids = list(dict.fromkeys(prior_ids + ids))
                else:
                    relation = _inline(sentence)
                if relation:
                    kind, source, target = relation
                    edges.append({
                        "id": f"relation-{len(edges) + 1}", "kind": kind,
                        "source": source, "target": target, "source_ids": source_ids,
                        "page": page["number"], "quote": quote,
                    })
                previous = (sentence, ids)
    return edges
