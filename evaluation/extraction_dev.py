"""Small, deterministic diagnostic for the two reviewed extraction dev cases."""

from __future__ import annotations

from collections import Counter, defaultdict
import json
from pathlib import Path
import re
from typing import Any

from app.mention_matching import find_mentions

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "evaluation/manifests/starter-v1.json"
CASES_PATH = ROOT / "evaluation/fixtures/starter-cases.jsonl"
EXPECTED_EXTRACTION_DEV_IDS = ("ext-01", "ext-02")
_CASE_ID_PREFIX = re.compile(r'^\s*\{\s*"case_id"\s*:\s*"([^"]+)"')
_MENTION_FIELDS = ("text", "start", "end", "polarity", "normalization", "skill_label")


def _mention_tuple(mention: dict[str, Any] | Any) -> tuple[Any, ...]:
    return tuple(getattr(mention, field) if not isinstance(mention, dict)
                 else mention[field] for field in _MENTION_FIELDS)


def _mention_dict(mention: dict[str, Any] | Any) -> dict[str, Any]:
    values = _mention_tuple(mention)
    return dict(zip(_MENTION_FIELDS, values, strict=True))


def _metric(numerator: int, denominator: int) -> dict[str, Any]:
    if denominator == 0:
        return {"value": None, "status": "N/A"}
    return {"value": numerator / denominator, "status": "measured"}


def _f1(precision: dict[str, Any], recall: dict[str, Any]) -> dict[str, Any]:
    if precision["value"] is None or recall["value"] is None:
        return {"value": None, "status": "N/A"}
    p = precision["value"]
    r = recall["value"]
    return {
        "value": 0.0 if p + r == 0 else (2 * p * r) / (p + r),
        "status": "measured",
    }


def _span_field_counts(
    gold_mentions: list[dict[str, Any]],
    predicted_mentions: list[Any],
) -> tuple[int, int, int]:
    gold_by_span: dict[tuple[str, int, int], list[dict[str, Any]]] = defaultdict(list)
    predicted_by_span: dict[tuple[str, int, int], list[Any]] = defaultdict(list)
    for mention in gold_mentions:
        gold_by_span[(mention["text"], mention["start"], mention["end"])].append(mention)
    for mention in predicted_mentions:
        predicted_by_span[(mention.text, mention.start, mention.end)].append(mention)

    span_matches = polarity_correct = normalization_correct = 0
    for span in sorted(gold_by_span.keys() & predicted_by_span.keys()):
        pairs = zip(gold_by_span[span], predicted_by_span[span])
        for gold, predicted in pairs:
            span_matches += 1
            polarity_correct += gold["polarity"] == predicted.polarity
            normalization_correct += gold["normalization"] == predicted.normalization
    return span_matches, polarity_correct, normalization_correct


def evaluate_cases(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Return exact mention metrics and separate field accuracy for span pairs."""
    case_results: list[dict[str, Any]] = []
    exact_total = gold_total = predicted_total = 0
    span_total = polarity_correct_total = normalization_correct_total = 0

    for case in cases:
        expected = case["expected"]["mentions"]
        predicted = list(find_mentions(
            case["input"]["text"], tuple(case["input"]["known_labels"]),
        ))
        gold_counts = Counter(_mention_tuple(mention) for mention in expected)
        predicted_counts = Counter(_mention_tuple(mention) for mention in predicted)
        exact_matches = sum((gold_counts & predicted_counts).values())
        false_positives = sum((predicted_counts - gold_counts).values())
        false_negatives = sum((gold_counts - predicted_counts).values())
        span_matches, polarity_correct, normalization_correct = _span_field_counts(
            expected, predicted,
        )

        gold_count = sum(gold_counts.values())
        predicted_count = sum(predicted_counts.values())
        case_results.append({
            "case_id": case["case_id"],
            "gold_count": gold_count,
            "predicted_count": predicted_count,
            "exact_matches": exact_matches,
            "false_positives": false_positives,
            "false_negatives": false_negatives,
            "span_matches": span_matches,
            "gold_mentions": [_mention_dict(mention) for mention in expected],
            "predicted_mentions": [_mention_dict(mention) for mention in predicted],
            "polarity_accuracy": _metric(polarity_correct, span_matches),
            "normalization_accuracy": _metric(normalization_correct, span_matches),
        })
        exact_total += exact_matches
        gold_total += gold_count
        predicted_total += predicted_count
        span_total += span_matches
        polarity_correct_total += polarity_correct
        normalization_correct_total += normalization_correct

    precision = _metric(exact_total, predicted_total)
    recall = _metric(exact_total, gold_total)
    return {
        "status": "diagnostic_not_benchmark",
        "split": "dev",
        "scope": "synthetic_illustrative",
        "case_count": len(cases),
        "case_ids": [case["case_id"] for case in cases],
        "aggregate": {
            "gold_count": gold_total,
            "predicted_count": predicted_total,
            "exact_matches": exact_total,
            "false_positives": predicted_total - exact_total,
            "false_negatives": gold_total - exact_total,
            "span_matches": span_total,
        },
        "metrics": {
            "precision": precision,
            "recall": recall,
            "f1": _f1(precision, recall),
            "polarity_accuracy": _metric(polarity_correct_total, span_total),
            "normalization_accuracy": _metric(normalization_correct_total, span_total),
        },
        "cases": case_results,
        "limitation": (
            "Two synthetic, illustrative dev cases only; this is not a benchmark "
            "and does not establish the Macro F1 acceptance threshold."
        ),
    }


def load_dev_extraction_cases(
    manifest_path: Path = MANIFEST_PATH,
    cases_path: Path = CASES_PATH,
) -> list[dict[str, Any]]:
    """Load only the two expected dev extraction records from JSONL."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    dev_ids = set(manifest["splits"]["dev"])
    if not set(EXPECTED_EXTRACTION_DEV_IDS) <= dev_ids or "ext-03" in dev_ids:
        raise ValueError("expected only ext-01 and ext-02 in extraction dev split")

    selected: dict[str, dict[str, Any]] = {}
    with cases_path.open(encoding="utf-8") as source:
        for line in source:
            if not line.strip():
                continue
            prefix = _CASE_ID_PREFIX.match(line)
            if prefix is None:
                raise ValueError("invalid case record prefix")
            case_id = prefix.group(1)
            if case_id not in EXPECTED_EXTRACTION_DEV_IDS:
                continue
            case = json.loads(line)
            if case.get("task") != "extraction" or case_id in selected:
                raise ValueError("invalid or duplicate extraction dev case")
            selected[case_id] = case

    if set(selected) != set(EXPECTED_EXTRACTION_DEV_IDS):
        raise ValueError("expected extraction dev cases ext-01 and ext-02")
    return [selected[case_id] for case_id in EXPECTED_EXTRACTION_DEV_IDS]


def main() -> None:
    report = evaluate_cases(load_dev_extraction_cases())
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
