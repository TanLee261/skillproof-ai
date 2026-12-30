import pytest
import unicodedata

from app.requirement_priority_matching import classify_priority


def test_section_headings_classify_all_mentions_until_next_heading():
    text = "Mandatory requirements:\nPython and FastAPI\nPreferred requirements:\nSQL"
    assert classify_priority(text, 23, 29, "affirmed", "jd").priority == "mandatory"
    assert classify_priority(text, 34, 41, "affirmed", "jd").priority == "mandatory"
    start = text.index("SQL")
    assert classify_priority(text, start, start + 3, "affirmed", "jd").priority == "preferred"


@pytest.mark.parametrize(
    "text, mention, expected, reason",
    [
        ("Python is required.", "Python", "mandatory", "required_clause"),
        ("FastAPI would be a plus.", "FastAPI", "preferred", "preferred_clause"),
        ("Experience with Python.", "Python", "uncertain", "uncertain_context"),
        ("Mandatory: Python is preferred.", "Python", "uncertain", "uncertain_conflict"),
        ("Python is not required.", "Python", "uncertain", "negated_clause"),
        ("Python may be required.", "Python", "uncertain", "uncertain_context"),
        ("Must not use Docker.", "Docker", "uncertain", "negated_clause"),
    ],
)
def test_clause_cues_and_conflicts(text, mention, expected, reason):
    start = text.index(mention)
    result = classify_priority(text, start, start + len(mention), "affirmed", "jd")
    assert (result.priority, result.reason) == (expected, reason)
    assert result.evidence_locator is not None


def test_polarity_overrides_mandatory_and_cv_is_not_applicable():
    text = "Mandatory requirements: Python"
    start = text.index("Python")
    assert classify_priority(text, start, start + 6, "negated", "jd").priority == "uncertain"
    assert classify_priority(text, start, start + 6, "uncertain", "jd").priority == "uncertain"
    cv = classify_priority("Must have Python", 10, 16, "affirmed", "cv")
    assert (cv.priority, cv.reason) == ("not_applicable", "source_kind_cv")


def test_cues_use_outer_boundaries_and_punctuation_labels():
    text = "UnrequiredX Python++ is required."
    start = text.index("Python++")
    result = classify_priority(text, start, start + 8, "affirmed", "jd")
    assert result.priority == "mandatory"
    assert result.evidence_locator["type"] == "span"


def test_cue_does_not_leak_across_contrast_or_sentence():
    text = "Python is required, but Docker is optional. SQL"
    python = classify_priority(text, 0, 6, "affirmed", "jd")
    docker_start = text.index("Docker")
    docker = classify_priority(text, docker_start, docker_start + 6, "affirmed", "jd")
    sql_start = text.index("SQL")
    sql = classify_priority(text, sql_start, sql_start + 3, "affirmed", "jd")
    assert python.priority == "mandatory"
    assert docker.priority == "uncertain"
    assert sql.priority == "uncertain"


def test_requirement_clause_is_not_misread_as_a_section_heading():
    text = "Python is required.\nDocker"
    docker = text.index("Docker")
    assert classify_priority(text, docker, docker + 6, "affirmed", "jd").priority == "uncertain"


def test_evidence_locator_contains_offsets_only_not_source_text():
    text = "Preferred requirements:\nFastAPI"
    start = text.index("FastAPI")
    result = classify_priority(text, start, start + 7, "affirmed", "jd")
    assert dict(result.evidence_locator) == {"type": "line", "start": 0, "end": 23}
    assert "Preferred requirements" not in str(result)


def test_nfd_vietnamese_cue_keeps_original_offsets():
    cue = unicodedata.normalize("NFD", "bắt buộc")
    text = f"Python is {cue}."
    start = text.index("Python")
    result = classify_priority(text, start, start + len("Python"), "affirmed", "jd")
    assert result.priority == "mandatory"
    a, b = result.evidence_locator["start"], result.evidence_locator["end"]
    assert text[a:b] == cue
