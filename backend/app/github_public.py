"""Resolve public GitHub repository metadata to an immutable commit reference.

No repository contents, credentials, or user documents are sent or stored here.
"""

from dataclasses import dataclass
import json
import re
from typing import Callable
from urllib import error as urlerror
from urllib import parse as urlparse
from urllib import request as urlrequest


_API = "https://api.github.com"
_TIMEOUT_SECONDS = 5
_MAX_RESPONSE_BYTES = 65536
_OWNER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?\Z")
_REPO = re.compile(r"[A-Za-z0-9_.-]{1,100}\Z")
_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,199}\Z")
_SHA = re.compile(r"[0-9a-fA-F]{40}\Z")


@dataclass(frozen=True)
class PublicRepoPin:
    full_name: str
    html_url: str
    default_branch: str
    commit_sha: str


class GitHubLookupError(ValueError):
    """Safe error; no upstream response or URL is included in its message."""

    def __init__(self, code: str, retryable: bool = False) -> None:
        self.code = code
        self.retryable = retryable
        super().__init__(code)


class _NoRedirect(urlrequest.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def _valid_ref(ref: object) -> bool:
    return (
        isinstance(ref, str)
        and _REF.fullmatch(ref) is not None
        and ".." not in ref
        and not ref.endswith(("/", "."))
    )


def _fetch_json(path: str) -> dict:
    request = urlrequest.Request(
        _API + path,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "SkillProof-AI-local",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urlrequest.build_opener(_NoRedirect()).open(
            request, timeout=_TIMEOUT_SECONDS,
        ) as response:
            body = response.read(_MAX_RESPONSE_BYTES + 1)
    except urlerror.HTTPError as exc:
        if exc.code == 404:
            raise GitHubLookupError("unavailable") from None
        if exc.code in (403, 429):
            raise GitHubLookupError("rate_limited", retryable=True) from None
        if 500 <= exc.code <= 599:
            raise GitHubLookupError("unavailable", retryable=True) from None
        raise GitHubLookupError("invalid_response") from None
    except (urlerror.URLError, TimeoutError, OSError):
        raise GitHubLookupError("network_unavailable", retryable=True) from None

    if len(body) > _MAX_RESPONSE_BYTES:
        raise GitHubLookupError("invalid_response")
    try:
        payload = json.loads(body)
    except (UnicodeError, ValueError):
        raise GitHubLookupError("invalid_response") from None
    if not isinstance(payload, dict):
        raise GitHubLookupError("invalid_response")
    return payload


def resolve_public_repository(
    repository: str,
    ref: str | None = None,
    *,
    fetch: Callable[[str], dict] | None = None,
) -> PublicRepoPin:
    """Look up a public `owner/repo` and pin its selected ref to a full SHA.

    `fetch` is a trusted transport injection for offline tests; it receives
    only a path under the fixed GitHub API host in the default transport.
    """
    if not isinstance(repository, str) or repository.count("/") != 1:
        raise GitHubLookupError("invalid_input")
    owner, repo = repository.split("/")
    if (
        _OWNER.fullmatch(owner) is None
        or _REPO.fullmatch(repo) is None
        or repo in {".", ".."}
        or ".." in repo
        or (ref is not None and not _valid_ref(ref))
    ):
        raise GitHubLookupError("invalid_input")

    read = _fetch_json if fetch is None else fetch
    metadata = read(f"/repos/{owner}/{repo}")
    if not isinstance(metadata, dict):
        raise GitHubLookupError("invalid_response")
    if metadata.get("private") is True:
        raise GitHubLookupError("unavailable")

    repo_owner = metadata.get("owner")
    repo_name = metadata.get("name")
    full_name = metadata.get("full_name")
    default_branch = metadata.get("default_branch")
    html_url = metadata.get("html_url")
    if (
        metadata.get("private") is not False
        or not isinstance(repo_owner, dict)
        or not isinstance(repo_owner.get("login"), str)
        or not isinstance(repo_name, str)
        or not isinstance(full_name, str)
        or full_name != f"{repo_owner['login']}/{repo_name}"
        or repo_owner["login"].casefold() != owner.casefold()
        or repo_name.casefold() != repo.casefold()
        or not _valid_ref(default_branch)
        or html_url != f"https://github.com/{full_name}"
    ):
        raise GitHubLookupError("invalid_response")

    selected_ref = ref if ref is not None else default_branch
    commit = read(
        f"/repos/{repo_owner['login']}/{repo_name}/commits/"
        f"{urlparse.quote(selected_ref, safe='')}"
    )
    if (
        not isinstance(commit, dict)
        or not isinstance(commit.get("sha"), str)
        or _SHA.fullmatch(commit["sha"]) is None
    ):
        raise GitHubLookupError("invalid_response")
    return PublicRepoPin(
        full_name=full_name,
        html_url=html_url,
        default_branch=default_branch,
        commit_sha=commit["sha"].lower(),
    )
