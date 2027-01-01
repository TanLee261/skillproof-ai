from types import SimpleNamespace
from uuid import uuid4

from app.repo_secret_detector import SecretFinding
from app.repo_secret_policy import decide_chunks, denied_path


def chunk(start, end):
    return SimpleNamespace(id=uuid4(), line_start=start, line_end=end)


def test_nested_overlap_preserves_clean_sibling():
    chunks = [chunk(1, 12), chunk(2, 5), chunk(7, 12)]
    decisions = decide_chunks(chunks, [SecretFinding("key", 5, 5)], line_count=12, deny_file=False)
    assert [d.decision for d in decisions] == ["excluded", "excluded", "accepted"]


def test_unmapped_finding_and_denylist_exclude_whole_file():
    for findings, deny in (([SecretFinding("key", 0, 0)], False),
                           ([SecretFinding("key", 2, 99)], False), ([], True)):
        assert all(d.decision == "excluded" for d in
                   decide_chunks([chunk(1, 3), chunk(4, 5)], findings,
                                 line_count=5, deny_file=deny))


def test_findings_outside_chunk_do_not_exclude_clean_function():
    assert decide_chunks([chunk(4, 6)], [SecretFinding("key", 1, 1)],
                         line_count=6, deny_file=False)[0].decision == "accepted"


def test_sensitive_paths_and_metadata():
    for path in (".env", ".env.example", "pkg/secrets.py", "ID_RSA", ".aws/credentials",
                 "sub/credentials.toml", "a.key", ".netrc"):
        assert denied_path(path)
    assert not denied_path("pkg/service.py")


def test_private_key_marker_excludes_entire_file_including_unterminated_block():
    decisions = decide_chunks([chunk(5, 9)], [SecretFinding("skillproof-private-key", 1, 1)],
                              line_count=10, deny_file=False)
    assert decisions[0].decision == "excluded"


def test_inclusive_boundaries_and_reasons():
    chunks = [chunk(1, 3), chunk(3, 6), chunk(7, 9)]
    decisions = decide_chunks(chunks, [SecretFinding("key", 3, 3)],
                              line_count=9, deny_file=False)
    assert [(d.chunk_id, d.reason_code) for d in decisions] == [
        (chunks[0].id, "secret_overlap"), (chunks[1].id, "secret_overlap"),
        (chunks[2].id, "no_finding"),
    ]
