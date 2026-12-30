"""Bounded, local mention detection; offsets always refer to the original text."""

from dataclasses import dataclass
from bisect import bisect_left, bisect_right
import re
import unicodedata
from typing import Literal

Polarity = Literal["affirmed", "negated", "uncertain"]
Normalization = Literal["known_label", "unknown"]
MAX_CANDIDATE_LABELS = 4096
MAX_CANDIDATE_LABEL_LENGTH = 512
MATCHER_BATCH_SIZE = 256
_NEGATION = re.compile(
    r"(?:chưa\s+dùng|không\s+biết|không\s+dùng|không\s+yêu\s+cầu|"
    r"(?:have\s+)?not\s+used?|no\s+experience\s+with)\b",
    re.IGNORECASE,
)
_UNCERTAIN = re.compile(r"\b(?:có\s+thể|maybe|perhaps|might)\b", re.IGNORECASE)
_CONTRAST = re.compile(r"\b(?:nhưng|but|chỉ\s+dùng)\b", re.IGNORECASE)
_DIRECT = re.compile(
    r"(?<![\w])(?:tôi\s+dùng|yêu\s+cầu|i\s+use|require)\s+"
    r"(?P<name>[^\s,;!?]+)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class RawMention:
    text: str
    start: int
    end: int
    normalization: Normalization
    skill_label: str | None
    polarity: Polarity


def validate_candidates(candidate_labels: tuple[str, ...]) -> tuple[tuple[str, str], ...]:
    """Reject ambiguous candidate snapshots before accessing document text."""
    if not isinstance(candidate_labels, tuple) or len(candidate_labels) > MAX_CANDIDATE_LABELS:
        raise ValueError("Invalid candidate labels")
    seen: set[str] = set()
    prepared = []
    for label in candidate_labels:
        if (not isinstance(label, str) or not label.strip()
                or len(label) > MAX_CANDIDATE_LABEL_LENGTH):
            raise ValueError("Invalid candidate labels")
        normalized = unicodedata.normalize("NFC", unicodedata.normalize("NFC", label).casefold())
        if normalized in seen:
            raise ValueError("Duplicate candidate labels")
        seen.add(normalized)
        prepared.append((normalized, label))
    return tuple(prepared)


def _comparison(text: str) -> tuple[str, list[int], list[int]]:
    parts: list[str] = []
    starts: list[int] = []
    ends: list[int] = []
    position = 0
    while position < len(text):
        end = position + 1
        while end < len(text) and unicodedata.combining(text[end]):
            end += 1
        transformed = unicodedata.normalize("NFC", text[position:end].casefold())
        parts.append(transformed)
        starts.extend([position] * len(transformed))
        ends.extend([end] * len(transformed))
        position = end
    return "".join(parts), starts, ends


def _adjacent_word(character: str) -> bool:
    return character == "_" or unicodedata.category(character)[0] in {"L", "N", "M"}


def _clause_boundaries(
    text: str, spans: list[tuple[int, int, str | None]],
) -> tuple[list[int], list[int]]:
    # Mask punctuation inside mentions before finding sentence boundaries.
    protected = list(text)
    for a, b, _ in spans:
        protected[a:b] = ["x"] * (b - a)
    comparison, starts, _ = _comparison("".join(protected))
    boundaries = [(0, 0)]
    for hit in re.finditer(
        r"[.!?\n;]|\b(?:nhưng|but|chỉ\s+dùng)\b|"
        r",\s*(?=(?:tôi|i|dùng|use|chỉ|nhưng|but)\b)", comparison,
    ):
        a = starts[hit.start()]
        b = starts[hit.end() - 1] + 1
        boundaries.append((a, b))
    return [a for a, _ in boundaries] + [len(text)], [b for _, b in boundaries]


def _polarity(
    text: str, start: int, end: int, boundaries: tuple[list[int], list[int]],
) -> Polarity:
    clause_starts, clause_ends = boundaries
    left = clause_ends[bisect_right(clause_ends, start) - 1]
    right = clause_starts[bisect_left(clause_starts, end)]
    before = unicodedata.normalize("NFC", text[left:start])
    clause = unicodedata.normalize("NFC", text[left:right])
    if _UNCERTAIN.search(clause) or text[right:right + 1] == "?":
        return "uncertain"
    if _NEGATION.search(before):
        return "negated"
    if re.search(r"\b(?:not|no|never|không|chưa|chẳng)\b", before, re.IGNORECASE):
        return "uncertain"
    return "affirmed"


def _raw_matches(text: str, prepared: tuple[tuple[str, str], ...]) -> list[tuple[int, int, str | None]]:
    comparable, starts, ends = _comparison(text)
    matches: list[tuple[int, int, str | None]] = []
    if prepared:
        options = sorted(prepared, key=lambda item: (-len(item[0]), item[0]))
        pattern = re.compile(r"(?=(" + "|".join(re.escape(key) for key, _ in options) + r"))")
        labels = dict(prepared)
        for hit in pattern.finditer(comparable):
            start_index, end_index = hit.start(1), hit.end(1)
            if not starts or start_index and starts[start_index] == starts[start_index - 1]:
                continue
            if end_index < len(starts) and starts[end_index] == starts[end_index - 1]:
                continue
            start, end = starts[start_index], ends[end_index - 1]
            if start and _adjacent_word(text[start - 1]):
                continue
            if end < len(text) and _adjacent_word(text[end]):
                continue
            matches.append((start, end, labels[hit.group(1)]))
    for hit in _DIRECT.finditer(text):
        start, end = hit.span("name")
        while end > start and text[end - 1] in ".,":
            end -= 1
        token = text[start:end]
        valid = (
            0 < len(token) <= 64
            and any(c.isalpha() for c in token)
            and all(c.isalnum() or unicodedata.category(c).startswith("M") or c in ".+#-_" for c in token)
            and token.casefold() not in {"tools", "tool", "software", "applications", "công", "các"}
        )
        if valid and not any(a < end and start < b for a, b, _ in matches):
            matches.append((start, end, None))
    return matches


def _finish_mentions(text: str, matches: list[tuple[int, int, str | None]]) -> tuple[RawMention, ...]:
    excluded = [hit.span() for hit in re.finditer(
        r"(?:\b[a-z]+://|www\.|(?<!\w)[/\\]|\b\w:[/\\])\S+"
        r"|\b\S+[/\\]\S+|\b\S+\.(?:pdf|py|txt|docx)\b", text, re.IGNORECASE,
    )]
    unique: dict[tuple[int, int], str | None] = {}
    known_spans = [(start, end) for start, end, label in matches if label is not None]
    for start, end, label in matches:
        if label is None and any(a < end and start < b for a, b in known_spans):
            continue
        key = (start, end)
        previous = unique.get(key)
        if key not in unique or (previous is None and label is not None) or (
            previous is not None and label is not None and label < previous
        ):
            unique[key] = label
    ordered = [(start, end, label) for (start, end), label in unique.items()]
    selected: list[tuple[int, int, str | None]] = []
    for start, end, label in sorted(
        ordered, key=lambda item: (item[0], -(item[1] - item[0]), item[2] or "\uffff"),
    ):
        if any(a < end and start < b for a, b in excluded):
            continue
        if not selected or start >= selected[-1][1]:
            selected.append((start, end, label))
    boundaries = _clause_boundaries(text, selected)
    return tuple(
        RawMention(
            text=text[start:end], start=start, end=end,
            normalization="known_label" if label is not None else "unknown",
            skill_label=label, polarity=_polarity(text, start, end, boundaries),
        )
        for start, end, label in selected
    )


def find_mentions(text: str, candidate_labels: tuple[str, ...]) -> tuple[RawMention, ...]:
    """Find literal labels and restricted direct mentions, without canonical inference."""
    prepared = validate_candidates(candidate_labels)
    if len(prepared) > MATCHER_BATCH_SIZE:
        raise ValueError("Candidate labels must be matched in bounded batches")
    return _finish_mentions(text, _raw_matches(text, prepared))


def find_mentions_batched(
    text: str, candidate_labels: tuple[str, ...],
) -> tuple[RawMention, ...]:
    """Match a bounded full catalog and merge all candidate spans globally."""
    prepared = validate_candidates(candidate_labels)
    matches: list[tuple[int, int, str | None]] = []
    for offset in range(0, len(prepared), MATCHER_BATCH_SIZE):
        matches.extend(_raw_matches(text, prepared[offset:offset + MATCHER_BATCH_SIZE]))
    if not prepared:
        matches.extend(_raw_matches(text, ()))
    return _finish_mentions(text, matches)
