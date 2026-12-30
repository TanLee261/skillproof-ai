"""Local, robots-aware JD crawler for public job-description URLs."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib import robotparser
import time
from typing import Iterable
from urllib.parse import urlparse
from urllib.request import Request, urlopen

DEFAULT_USER_AGENT = "SkillProofAI-research-crawler/0.1"
TIMEOUT_SECONDS = 30


class _VisibleText(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._ignored = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() in {"script", "style", "noscript", "template"}:
            self._ignored += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"script", "style", "noscript", "template"}:
            self._ignored = max(0, self._ignored - 1)

    def handle_data(self, data: str) -> None:
        if not self._ignored and data.strip():
            self.parts.append(data.strip())


def _validate_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("only absolute http/https URLs are supported")


def robots_for(url: str) -> robotparser.RobotFileParser:
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    parser = robotparser.RobotFileParser(robots_url)
    parser.read()
    return parser


def open_url(url: str, user_agent: str):
    request = Request(url, headers={"User-Agent": user_agent, "Accept": "text/html"})
    return urlopen(request, timeout=TIMEOUT_SECONDS)


def _append_manifest(manifest_path: Path, record: dict) -> None:
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def _base_record(url: str) -> dict:
    return {
        "jd_id": "JD-" + sha256(url.encode("utf-8")).hexdigest()[:16],
        "source_url": url,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "permission_status": "pending",
        "usage_policy": "local_review_only",
        "allowed_for": [],
    }


def _value(metadata: dict, key: str) -> str:
    value = metadata.get(key)
    return str(value).strip() if value is not None and str(value).strip() else "Unknown"


def format_jd_text(url: str, body: str, metadata: dict | None = None) -> str:
    """Format crawled text with owner-supplied metadata and source provenance."""
    metadata = metadata or {}
    if not metadata:
        return body
    title = _value(metadata, "title")
    if title == "Unknown":
        title = "Untitled Job Description"
    source_name = urlparse(url).netloc.removeprefix("www.").split(".")[0].title()
    if source_name.lower() == "linkedin":
        source_name = "LinkedIn"
    if "intern" in title.lower() and not title.lower().startswith("(intern)"):
        title = f"(Intern) {title}"
    lines = [title]
    if "company_in_description" in metadata:
        lines.append(f"Company shown on {source_name}: {_value(metadata, 'company_shown')}")
        lines.append(f"Company named in job description: {_value(metadata, 'company_in_description')}")
    else:
        lines.append(f"Company shown: {_value(metadata, 'company_shown')}")
    lines.extend([
        f"Location: {_value(metadata, 'location')}",
        f"Work arrangement shown on {source_name}: {_value(metadata, 'work_arrangement')}",
        f"Employment type shown on {source_name}: {_value(metadata, 'employment_type')}",
        f"Source: {source_name} job posting",
        f"Job URL: {url}",
    ])
    if metadata.get("source_note"):
        lines.append(f"Source note: {metadata['source_note']}")
    if metadata.get("company_in_description") and metadata.get("company_shown") != metadata.get("company_in_description"):
        lines.append(f"Source discrepancy: {source_name} company label and job-description company name differ; verify before dataset use.")
    return "\n".join(lines) + "\n\n" + body.lstrip()


def crawl_url(
    url: str,
    output_dir: Path,
    manifest_path: Path,
    *,
    user_agent: str = DEFAULT_USER_AGENT,
    delay_seconds: float = 2.0,
    metadata: dict | None = None,
) -> dict:
    """Fetch one permitted public URL and persist text plus provenance."""
    _validate_url(url)
    if delay_seconds < 1:
        raise ValueError("delay_seconds must be at least 1 second")
    record = _base_record(url)
    try:
        if not robots_for(url).can_fetch(user_agent, url):
            record["status"] = "robots_denied"
            _append_manifest(manifest_path, record)
            return record
        with open_url(url, user_agent) as response:
            raw = response.read()
        parser = _VisibleText()
        parser.feed(raw.decode("utf-8", errors="replace"))
        text = "\n".join(parser.parts) + ("\n" if parser.parts else "")
        if not text:
            record["status"] = "empty_content"
            _append_manifest(manifest_path, record)
            return record
        text = format_jd_text(url, text, metadata)
        content_hash = sha256(text.encode("utf-8")).hexdigest()
        path = output_dir / f"{record['jd_id']}.txt"
        output_dir.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        record.update({
            "status": "saved",
            "raw_path": str(path),
            "content_sha256": content_hash,
            "size_bytes": path.stat().st_size,
        })
    except Exception as error:
        record.update({"status": "error", "error_type": type(error).__name__})
    _append_manifest(manifest_path, record)
    return record


def crawl_urls(
    urls: Iterable[str],
    batch_name: str,
    root: Path,
    *,
    delay_seconds: float = 2.0,
    dry_run: bool = False,
    user_agent: str = DEFAULT_USER_AGENT,
    metadata_by_url: dict[str, dict] | None = None,
) -> list[dict]:
    if delay_seconds < 1:
        raise ValueError("delay_seconds must be at least 1 second")
    urls = list(urls)
    output_dir = root / "data/private/jd_raw" / batch_name
    manifest_path = root / "data/manifests/phase2-jd-collection-v1.jsonl"
    results = []
    metadata_by_url = metadata_by_url or {}
    for index, url in enumerate(urls):
        _validate_url(url)
        if dry_run:
            results.append({**_base_record(url), "status": "dry_run"})
        else:
            results.append(crawl_url(
                url, output_dir, manifest_path,
                user_agent=user_agent, delay_seconds=delay_seconds,
                metadata=metadata_by_url.get(url),
            ))
        if index + 1 < len(urls) and not dry_run:
            time.sleep(delay_seconds)
    return results


def _main() -> int:
    parser = argparse.ArgumentParser(description="Crawl public JD URLs with robots.txt checks.")
    parser.add_argument("--url-file", type=Path, required=True)
    parser.add_argument("--batch-name", required=True)
    parser.add_argument("--delay", type=float, default=2.0)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--user-agent", default=DEFAULT_USER_AGENT)
    parser.add_argument("--metadata", type=Path)
    args = parser.parse_args()
    urls = [line.strip() for line in args.url_file.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")]
    metadata = json.loads(args.metadata.read_text(encoding="utf-8")) if args.metadata else {}
    results = crawl_urls(urls, args.batch_name, Path.cwd(), delay_seconds=args.delay,
                         dry_run=args.dry_run, user_agent=args.user_agent,
                         metadata_by_url=metadata)
    print(json.dumps({"count": len(results), "statuses": {
        status: sum(item["status"] == status for item in results)
        for status in sorted({item["status"] for item in results})
    }}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
