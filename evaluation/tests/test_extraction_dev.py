import json

import pytest

from evaluation.extraction_dev import evaluate_cases, load_dev_extraction_cases


def _case(
    *,
    text: str,
    labels: list[str],
    expected: list[dict],
    case_id: str = "unit-01",
) -> dict:
    return {
        "case_id": case_id,
        "task": "extraction",
        "input": {"text": text, "known_labels": labels},
        "expected": {"mentions": expected},
    }


def _mention(
    text: str,
    start: int,
    end: int,
    *,
    polarity: str = "affirmed",
    normalization: str = "known_label",
    skill_label: str | None = "Python",
) -> dict:
    return {
        "text": text,
        "start": start,
        "end": end,
        "polarity": polarity,
        "normalization": normalization,
        "skill_label": skill_label,
    }


def test_evaluate_cases_reports_exact_tuples_false_positives_and_span_field_accuracy():
    case = _case(
        text="Python and SQL",
        labels=["Python", "SQL"],
        expected=[_mention("Python", 0, 6)],
    )

    result = evaluate_cases([case])

    assert result["case_count"] == 1
    assert result["cases"][0]["case_id"] == "unit-01"
    assert result["cases"][0]["gold_count"] == 1
    assert result["cases"][0]["predicted_count"] == 2
    assert result["cases"][0]["exact_matches"] == 1
    assert result["cases"][0]["false_positives"] == 1
    assert result["cases"][0]["false_negatives"] == 0
    assert result["metrics"]["precision"] == {"value": 0.5, "status": "measured"}
    assert result["metrics"]["recall"] == {"value": 1.0, "status": "measured"}
    assert result["metrics"]["f1"] == {
        "value": pytest.approx(2 / 3),
        "status": "measured",
    }
    assert result["metrics"]["polarity_accuracy"] == {
        "value": 1.0,
        "status": "measured",
    }
    assert result["metrics"]["normalization_accuracy"] == {
        "value": 1.0,
        "status": "measured",
    }


def test_evaluate_cases_counts_false_negative_and_mismatched_span_fields():
    case = _case(
        text="Python",
        labels=["Python"],
        expected=[
            _mention(
                "Python", 0, 6, polarity="negated",
                normalization="unknown", skill_label=None,
            ),
            _mention("SQL", 0, 3, skill_label="SQL"),
        ],
    )

    result = evaluate_cases([case])

    assert result["cases"][0]["exact_matches"] == 0
    assert result["cases"][0]["false_positives"] == 1
    assert result["cases"][0]["false_negatives"] == 2
    assert result["metrics"]["recall"] == {"value": 0.0, "status": "measured"}
    assert result["metrics"]["polarity_accuracy"] == {
        "value": 0.0,
        "status": "measured",
    }
    assert result["metrics"]["normalization_accuracy"] == {
        "value": 0.0,
        "status": "measured",
    }


@pytest.mark.parametrize(
    ("text", "labels", "expected", "precision", "recall", "f1"),
    [
        ("no skills mentioned", [], [], None, None, None),
        ("no skills mentioned", [], [_mention("Python", 0, 6)], None, 0.0, None),
        ("Python", ["Python"], [], 0.0, None, None),
    ],
)
def test_evaluate_cases_reports_na_for_undefined_metric_denominators(
    text, labels, expected, precision, recall, f1,
):
    result = evaluate_cases([_case(text=text, labels=labels, expected=expected)])

    assert result["metrics"]["precision"] == {
        "value": precision,
        "status": "N/A" if precision is None else "measured",
    }
    assert result["metrics"]["recall"] == {
        "value": recall,
        "status": "N/A" if recall is None else "measured",
    }
    assert result["metrics"]["f1"] == {
        "value": f1,
        "status": "N/A" if f1 is None else "measured",
    }
    if result["cases"][0]["span_matches"] == 0:
        assert result["metrics"]["polarity_accuracy"] == {
            "value": None,
            "status": "N/A",
        }


def test_load_dev_extraction_cases_does_not_decode_test_case(tmp_path):
    manifest = tmp_path / "manifest.json"
    cases_path = tmp_path / "cases.jsonl"
    manifest.write_text(json.dumps({
        "splits": {
            "dev": ["ext-01", "ext-02", "ret-01"],
            "test": ["ext-03"],
        },
    }))
    ext_one = _case(
        text="Tôi dùng Python.",
        labels=["Python"],
        expected=[_mention("Python", 9, 15)],
        case_id="ext-01",
    )
    ext_two = _case(
        text="Chưa dùng Python.",
        labels=["Python"],
        expected=[_mention("Python", 10, 16, polarity="negated")],
        case_id="ext-02",
    )
    cases_path.write_text(
        json.dumps(ext_one, ensure_ascii=False) + "\n"
        + '{"case_id":"ext-03","expected": NOT-JSON}\n'
        + json.dumps(ext_two, ensure_ascii=False) + "\n"
        + json.dumps(_case(
            text="SQL", labels=["SQL"], expected=[], case_id="ret-01",
        )) + "\n"
    )

    cases = load_dev_extraction_cases(manifest, cases_path)

    assert [case["case_id"] for case in cases] == ["ext-01", "ext-02"]


def test_load_dev_extraction_cases_rejects_unexpected_dev_extraction_ids(tmp_path):
    manifest = tmp_path / "manifest.json"
    cases_path = tmp_path / "cases.jsonl"
    manifest.write_text(json.dumps({
        "splits": {"dev": ["ext-01"], "test": ["ext-03"]},
    }))
    cases_path.write_text("")

    with pytest.raises(ValueError, match="expected only ext-01 and ext-02"):
        load_dev_extraction_cases(manifest, cases_path)
