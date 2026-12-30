import json
from pathlib import Path

import pytest

from scripts import crawl_jd


class Response:
    status = 200
    headers = {"Content-Type": "text/html; charset=utf-8"}

    def read(self):
        return b"<html><head><script>bad()</script></head><body><h1>Backend JD</h1><p>Python API development</p></body></html>"

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_crawl_url_extracts_text_and_writes_provenance(tmp_path, monkeypatch):
    class Allowed:
        def can_fetch(self, user_agent, url):
            return True

    monkeypatch.setattr(crawl_jd, "robots_for", lambda url: Allowed())
    monkeypatch.setattr(crawl_jd, "open_url", lambda url, user_agent: Response())

    manifest = tmp_path / "manifest.jsonl"
    result = crawl_jd.crawl_url(
        "https://example.test/jobs/backend",
        tmp_path / "raw",
        manifest,
        user_agent="SkillProofAI-test/0.1",
        delay_seconds=1,
    )

    assert result["status"] == "saved"
    saved = Path(result["raw_path"])
    assert saved.read_text() == "Backend JD\nPython API development\n"
    record = json.loads(manifest.read_text())
    assert record["permission_status"] == "pending"
    assert record["usage_policy"] == "local_review_only"
    assert record["content_sha256"] == result["content_sha256"]


def test_crawl_url_records_robots_denial_without_raw_file(tmp_path, monkeypatch):
    class Denied:
        def can_fetch(self, user_agent, url):
            return False

    monkeypatch.setattr(crawl_jd, "robots_for", lambda url: Denied())
    manifest = tmp_path / "manifest.jsonl"
    result = crawl_jd.crawl_url(
        "https://example.test/private",
        tmp_path / "raw",
        manifest,
        user_agent="SkillProofAI-test/0.1",
        delay_seconds=1,
    )

    assert result["status"] == "robots_denied"
    assert not (tmp_path / "raw").exists()
    assert json.loads(manifest.read_text())["status"] == "robots_denied"


def test_crawl_url_rejects_non_http_scheme(tmp_path):
    with pytest.raises(ValueError, match="http"):
        crawl_jd.crawl_url(
            "file:///etc/passwd",
            tmp_path / "raw",
            tmp_path / "manifest.jsonl",
            user_agent="SkillProofAI-test/0.1",
            delay_seconds=1,
        )


def test_crawl_urls_dry_run_does_not_fetch(tmp_path, monkeypatch):
    monkeypatch.setattr(crawl_jd, "crawl_url", lambda *args, **kwargs: pytest.fail("must not fetch"))
    results = crawl_jd.crawl_urls(
        ["https://example.test/job"],
        "dry-run",
        tmp_path,
        delay_seconds=1,
        dry_run=True,
    )
    assert results[0]["status"] == "dry_run"


def test_format_jd_text_matches_curated_header_shape():
    result = crawl_jd.format_jd_text(
        "https://www.linkedin.com/jobs/view/123/",
        "About the Role\nBuild applied AI features.\n",
        {
            "title": "Applied AI Engineer Intern",
            "company_shown": "Circa Pharmacy",
            "company_in_description": "Buymed",
            "location": "Ho Chi Minh City, Vietnam",
            "work_arrangement": "On-site",
            "employment_type": "Full-time",
        },
    )
    assert result.startswith("(Intern) Applied AI Engineer Intern\n")
    assert "Company shown on LinkedIn: Circa Pharmacy" in result
    assert "Company named in job description: Buymed" in result
    assert "Source: LinkedIn job posting" in result
    assert "Job URL: https://www.linkedin.com/jobs/view/123/" in result
    assert "About the Role\nBuild applied AI features." in result


def test_format_jd_text_uses_unknown_for_missing_metadata():
    result = crawl_jd.format_jd_text("https://example.test/job", "JD body\n", {"title": "Test Role"})
    assert result.startswith("Test Role\n")
    assert "Company shown: Unknown" in result
    assert "Location: Unknown" in result
    assert result.endswith("JD body\n")


def test_crawl_url_applies_metadata_to_saved_text(tmp_path, monkeypatch):
    class Allowed:
        def can_fetch(self, user_agent, url):
            return True

    monkeypatch.setattr(crawl_jd, "robots_for", lambda url: Allowed())
    monkeypatch.setattr(crawl_jd, "open_url", lambda url, user_agent: Response())
    result = crawl_jd.crawl_url(
        "https://example.test/jobs/backend",
        tmp_path / "raw",
        tmp_path / "manifest.jsonl",
        user_agent="SkillProofAI-test/0.1",
        delay_seconds=1,
        metadata={"title": "Backend Developer", "location": "Da Nang"},
    )
    assert Path(result["raw_path"]).read_text().startswith("Backend Developer\n")
    assert "Location: Da Nang" in Path(result["raw_path"]).read_text()
