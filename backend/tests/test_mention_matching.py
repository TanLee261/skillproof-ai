import pytest

from app.mention_matching import find_mentions, find_mentions_batched


def triples(text, labels):
    return [(m.text, m.start, m.end, m.polarity) for m in find_mentions(text, labels)]


def test_literal_punctuation_and_outer_word_boundaries():
    text = "NoSQL SQL Go Google C++ C# .NET Node.js a_SQL SQL_"
    mentions = find_mentions(text, ("SQL", "Go", "C++", "C#", ".NET", "Node.js"))
    assert [(m.text, m.start, m.end) for m in mentions] == [
        ("SQL", 6, 9), ("Go", 10, 12), ("C++", 20, 23),
        ("C#", 24, 26), (".NET", 27, 31), ("Node.js", 32, 39),
    ]
    assert all(m.normalization == "known_label" for m in mentions)


def test_overlapping_long_label_and_repeated_mentions():
    mentions = find_mentions("Node.js Node.js", ("Node", "Node.js"))
    assert [(m.text, m.start, m.end, m.skill_label) for m in mentions] == [
        ("Node.js", 0, 7, "Node.js"), ("Node.js", 8, 15, "Node.js"),
    ]


def test_decomposed_accents_and_casefold_expansions_keep_original_offsets():
    mentions = find_mentions("To\u0302i Straße", ("Tôi", "STRASSE"))
    assert [(m.text, m.start, m.end) for m in mentions] == [
        ("To\u0302i", 0, 4), ("Straße", 5, 11),
    ]


@pytest.mark.parametrize(
    "labels",
    [
        ("Python", "python"), ("Tôi", "To\u0302i"), ("",),
        ("X" * 513,), ("x",) * 257,
    ],
)
def test_ambiguous_or_unbounded_candidate_input_fails_closed(labels):
    with pytest.raises(ValueError):
        find_mentions("Python", labels)


def test_candidate_labels_may_exceed_old_per_label_limit():
    label = "Data " + ("Engineering " * 30)
    assert len(label) > 128
    mention, = find_mentions(label, (label,))
    assert mention.text == label


def test_catalog_larger_than_matcher_batch_merges_overlaps_globally():
    labels = tuple(f"skill-{number:03}" for number in range(254)) + ("Node", "Node.js")
    mentions = find_mentions_batched("I use Node.js", labels)
    assert [(item.text, item.skill_label, item.start, item.end) for item in mentions] == [
        ("Node.js", "Node.js", 6, 13),
    ]


def test_catalog_batch_deduplicates_direct_unknown_mentions():
    labels = tuple(f"skill-{number:03}" for number in range(256))
    mentions = find_mentions_batched("I use Zig", labels)
    assert [(item.text, item.normalization, item.start, item.end) for item in mentions] == [
        ("Zig", "unknown", 6, 9),
    ]


def test_unknown_direct_overlap_from_other_batch_does_not_hide_known_label():
    labels = tuple(f"skill-{number:03}" for number in range(256)) + ("Node",)
    mentions = find_mentions_batched("I use Node.js", labels)
    assert [(item.text, item.normalization, item.skill_label) for item in mentions] == [
        ("Node", "known_label", "Node"),
    ]


def test_empty_candidates_do_not_guess_from_unrelated_text():
    assert find_mentions("Backend Engineer, https://example.test/Zig", ()) == ()


def test_contrasting_clauses_do_not_share_negation():
    assert triples("Không biết Docker, chỉ dùng Python", ("Docker", "Python")) == [
        ("Docker", 11, 17, "negated"), ("Python", 28, 34, "affirmed"),
    ]


def test_coordinated_negation_covers_both_mentioned_skills():
    assert [(m.text, m.polarity) for m in find_mentions(
        "Chưa dùng Redis hay Kafka", ("Redis", "Kafka"),
    )] == [("Redis", "negated"), ("Kafka", "negated")]


def test_negation_stops_at_sentence_and_english_contrast():
    assert [(m.text, m.polarity) for m in find_mentions(
        "Tôi dùng Python. Chưa dùng Redis.", ("Python", "Redis"),
    )] == [("Python", "affirmed"), ("Redis", "negated")]
    assert [(m.text, m.polarity) for m in find_mentions(
        "I have not used Docker but use Python", ("Docker", "Python"),
    )] == [("Docker", "negated"), ("Python", "affirmed")]


def test_uncertainty_does_not_turn_question_into_assertion():
    assert [(m.text, m.polarity) for m in find_mentions(
        "Có thể dùng Python? Maybe Docker.", ("Python", "Docker"),
    )] == [("Python", "uncertain"), ("Docker", "uncertain")]


def test_direct_unknown_mentions_have_original_spans_and_no_alias():
    mentions = find_mentions("Tôi dùng Zig. Yêu cầu Rust", ())
    assert [(m.text, m.start, m.end, m.normalization, m.skill_label) for m in mentions] == [
        ("Zig", 9, 12, "unknown", None),
        ("Rust", 22, 26, "unknown", None),
    ]


def test_unknown_patterns_do_not_swallow_sentence_or_infer_titles():
    mentions = find_mentions("Yêu cầu Zig cho vị trí Backend. URL https://x.test/Zig", ())
    assert [(m.text, m.normalization) for m in mentions] == [("Zig", "unknown")]
    assert find_mentions("Kỹ sư backend. Zig https://example.test/Zig", ()) == ()


def test_urls_paths_and_generic_unknown_tokens_are_excluded():
    assert find_mentions("https://example.test/Python /opt/Redis/config", ("Python", "Redis")) == ()
    assert find_mentions("I use https://example.test/Zig", ()) == ()
    assert find_mentions("I use tools for testing", ()) == ()
    assert find_mentions("I use " + "Z" * 65, ()) == ()


def test_unknown_tokens_keep_accents_and_leading_punctuation():
    assert [(m.text, m.start, m.end) for m in find_mentions("I use Cafe\u0301", ())] == [
        ("Cafe\u0301", 6, 11),
    ]
    assert [m.text for m in find_mentions("I use .NET", ())] == [".NET"]


@pytest.mark.parametrize("text,labels,expected", [
    ("Chưa dùng Node.js hay Kafka", ("Node.js", "Kafka"), ["negated", "negated"]),
    ("Chưa dùng .NET hay Kafka", (".NET", "Kafka"), ["negated", "negated"]),
    ("Không biết Docker, dùng Python", ("Docker", "Python"), ["negated", "affirmed"]),
    ("I use Python, but Docker?", ("Python", "Docker"), ["affirmed", "uncertain"]),
    ("I do not use Docker", ("Docker",), ["negated"]),
    ("Chu\u031ba du\u0300ng Redis", ("Redis",), ["negated"]),
])
def test_polarity_has_unicode_safe_bidirectional_clause_boundaries(text, labels, expected):
    assert [m.polarity for m in find_mentions(text, labels)] == expected
