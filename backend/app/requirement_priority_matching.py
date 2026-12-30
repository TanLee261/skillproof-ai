"""Pure, local priority rules for one mention in an original text unit."""

from bisect import bisect_left, bisect_right
import re
import unicodedata
from typing import Literal

from app.mention_matching import _clause_boundaries
from app.requirement_priority_types import PriorityDecision

_MANDATORY = ("mandatory", "required", "require", "must", "need to", "essential",
              "minimum", "bắt buộc", "yêu cầu", "cần phải")
_PREFERRED = ("preferred", "ideally", "nice to have", "good to have", "would be a plus",
              "bonus", "desired", "ưu tiên", "là lợi thế", "có thì tốt")
_NEGATED = ("not required", "not mandatory", "must not", "do not require", "don't require",
            "isn't required", "aren't required", "optional", "không bắt buộc",
            "không yêu cầu", "không cần")
_MAYBE = ("may be required", "might be required", "could be required",
          "có thể yêu cầu", "có thể cần")


def _fold_map(text: str) -> tuple[str, list[int], list[int]]:
    folded = []
    starts = []
    ends = []
    position = 0
    while position < len(text):
        end = position + 1
        while end < len(text) and unicodedata.combining(text[end]):
            end += 1
        part = unicodedata.normalize("NFC", text[position:end].casefold())
        folded.append(part)
        starts.extend([position] * len(part))
        ends.extend([end] * len(part))
        position = end
    return "".join(folded), starts, ends


def _word(char: str) -> bool:
    return char == "_" or unicodedata.category(char)[0] in {"L", "N", "M"}


def _find_terms(text: str, terms: tuple[str, ...]) -> list[tuple[int, int]]:
    folded, starts, ends = _fold_map(text)
    found = []
    for term in terms:
        needle = unicodedata.normalize("NFC", term.casefold())
        cursor = 0
        while (position := folded.find(needle, cursor)) >= 0:
            end = position + len(needle)
            if (position == 0 or not _word(folded[position - 1])) and (
                end == len(folded) or not _word(folded[end])
            ):
                found.append((starts[position], ends[end - 1]))
            cursor = end
    return found


def _line_spans(text: str) -> list[tuple[int, int, str]]:
    spans = []
    offset = 0
    for line in text.splitlines(keepends=True):
        end = offset + len(line.rstrip("\r\n"))
        spans.append((offset, end, text[offset:end]))
        offset += len(line)
    if not spans and text == "":
        return []
    return spans


def _heading_kind(line: str) -> str | None:
    content = line.strip().strip("-*#•: ").casefold()
    content = re.sub(r"^\d+(?:\.\d+)*[.)]?\s*", "", content)
    content = re.sub(r"[:：\-–—\s]+$", "", content)
    content = re.sub(r"\s+", " ", unicodedata.normalize("NFC", content))
    mandatory_headings = {
        "mandatory", "mandatory requirements", "required", "required requirements",
        "must have", "essential", "essential requirements", "minimum qualifications",
        "basic qualifications", "requirements", "bắt buộc", "yêu cầu bắt buộc",
    }
    preferred_headings = {
        "preferred", "preferred requirements", "nice to have", "good to have",
        "desired", "bonus", "ưu tiên", "là lợi thế",
    }
    if content in mandatory_headings and content in preferred_headings:
        return "conflict"
    if content in mandatory_headings:
        return "mandatory"
    if content in preferred_headings:
        return "preferred"
    return None


def _line_locator(start: int, end: int) -> dict[str, str | int]:
    return {"type": "line", "start": start, "end": end}


def _span_locator(start: int, end: int, page: int | None) -> dict[str, str | int]:
    if page is None:
        return {"type": "span", "start": start, "end": end}
    return {"type": "page", "page": page, "start": start, "end": end}


def classify_priority(
    text: str,
    mention_start: int,
    mention_end: int,
    mention_polarity: Literal["affirmed", "negated", "uncertain"],
    source_kind: Literal["cv", "jd"],
    language_tag: str | None = None,
    *,
    page: int | None = None,
) -> PriorityDecision:
    del language_tag  # Initial finite cue set is bilingual and local.
    if (not isinstance(text, str) or not isinstance(mention_start, int)
            or isinstance(mention_start, bool) or not isinstance(mention_end, int)
            or isinstance(mention_end, bool) or mention_start < 0
            or mention_end <= mention_start or mention_end > len(text)
            or mention_polarity not in {"affirmed", "negated", "uncertain"}
            or source_kind not in {"cv", "jd"}):
        raise ValueError("invalid priority input")
    if source_kind == "cv":
        return PriorityDecision("not_applicable", "source_kind_cv", None)
    if mention_polarity == "negated":
        return PriorityDecision("uncertain", "negated_clause", _span_locator(mention_start, mention_end, page))
    if mention_polarity == "uncertain":
        return PriorityDecision("uncertain", "uncertain_context", _span_locator(mention_start, mention_end, page))

    lines = _line_spans(text)
    headings = [(start, end, _heading_kind(line)) for start, end, line in lines]
    headings = [(start, end, kind) for start, end, kind in headings if kind is not None]
    section = None
    section_locator = None
    for index, (start, end, kind) in enumerate(headings):
        if end <= mention_start:
            next_start = headings[index + 1][0] if index + 1 < len(headings) else len(text) + 1
            if mention_start < next_start:
                section = kind
                section_locator = _line_locator(start, end)
    if section == "conflict":
        return PriorityDecision("uncertain", "uncertain_conflict", section_locator)

    boundaries = _clause_boundaries(text, [(mention_start, mention_end, None)])
    starts, ends = boundaries
    left = ends[bisect_right(ends, mention_start) - 1]
    right = starts[bisect_left(starts, mention_end)]
    clause = text[left:right]
    mandatory_hits = _find_terms(clause, _MANDATORY)
    preferred_hits = _find_terms(clause, _PREFERRED)
    negative_hits = _find_terms(clause, _NEGATED)
    maybe_hits = _find_terms(clause, _MAYBE)
    if negative_hits or maybe_hits:
        return PriorityDecision("uncertain", "negated_clause" if negative_hits else "uncertain_context",
                                _span_locator(left, right, page))
    clause_kind = "conflict" if mandatory_hits and preferred_hits else (
        "mandatory" if mandatory_hits else "preferred" if preferred_hits else None
    )
    if clause_kind == "conflict" or (
        section in {"mandatory", "preferred"} and clause_kind and section != clause_kind
    ):
        return PriorityDecision("uncertain", "uncertain_conflict",
                                _span_locator(left, right, page))
    if clause_kind == "mandatory":
        return PriorityDecision("mandatory", "required_clause",
                                _span_locator(left + mandatory_hits[0][0], left + mandatory_hits[0][1], page))
    if clause_kind == "preferred":
        return PriorityDecision("preferred", "preferred_clause",
                                _span_locator(left + preferred_hits[0][0], left + preferred_hits[0][1], page))
    if section == "mandatory":
        return PriorityDecision("mandatory", "mandatory_heading", section_locator)
    if section == "preferred":
        return PriorityDecision("preferred", "preferred_heading", section_locator)
    return PriorityDecision("uncertain", "uncertain_context", _span_locator(mention_start, mention_end, page))
