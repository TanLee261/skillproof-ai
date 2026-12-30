"""Public-only GitHub metadata lookup without live network calls."""

import io
import json
from urllib.error import HTTPError, URLError

import pytest

from app import github_public


def _repo(**changes):
    data = {
        "owner": {"login": "Example"},
        "name": "Demo",
        "full_name": "Example/Demo",
        "html_url": "https://github.com/Example/Demo",
        "default_branch": "main",
        "private": False,
    }
    data.update(changes)
    return data


def test_default_branch_resolves_to_a_pinned_sha():
    paths = []

    def fetch(path):
        paths.append(path)
        return _repo() if len(paths) == 1 else {"sha": "a" * 40}

    pin = github_public.resolve_public_repository("example/demo", fetch=fetch)
    assert paths == [
        "/repos/example/demo",
        "/repos/Example/Demo/commits/main",
    ]
    assert (pin.full_name, pin.html_url, pin.default_branch, pin.commit_sha) == (
        "Example/Demo", "https://github.com/Example/Demo", "main", "a" * 40,
    )


def test_explicit_ref_is_encoded_and_branch_name_is_not_returned_as_commit():
    paths = []

    def fetch(path):
        paths.append(path)
        return _repo(default_branch="main") if len(paths) == 1 else {"sha": "b" * 40}

    pin = github_public.resolve_public_repository(
        "example/demo", "feature/one", fetch=fetch,
    )
    assert paths[-1] == "/repos/Example/Demo/commits/feature%2Fone"
    assert pin.commit_sha == "b" * 40
    assert pin.default_branch == "main"


@pytest.mark.parametrize(("repository", "ref"), [
    ("https://github.com/example/demo", None),
    ("example/demo/extra", None),
    ("example/../demo", None),
    ("example/d%65mo", None),
    ("example/demo", "../main"),
    ("example/demo", "main?token=secret"),
    ("example/demo", "main\nheader: secret"),
    ("example/demo", ""),
    ("example/demo", "x" * 201),
])
def test_invalid_input_is_rejected_before_network(repository, ref):
    with pytest.raises(github_public.GitHubLookupError) as exc:
        github_public.resolve_public_repository(
            repository, ref, fetch=lambda _: pytest.fail("network requested"),
        )
    assert exc.value.code == "invalid_input"
    assert exc.value.retryable is False


@pytest.mark.parametrize("payload", [
    _repo(private=True),
    _repo(full_name="Other/Demo"),
    _repo(owner={"login": "Other"}),
    _repo(html_url="https://evil.test/Example/Demo"),
    _repo(html_url="https://github.com@evil.test/Example/Demo"),
    _repo(default_branch="../main"),
    _repo(private="false"),
    {"full_name": "Example/Demo"},
])
def test_inaccessible_or_malformed_metadata_never_fetches_commit(payload):
    calls = []

    def fetch(path):
        calls.append(path)
        return payload

    with pytest.raises(github_public.GitHubLookupError) as exc:
        github_public.resolve_public_repository("example/demo", fetch=fetch)
    assert calls == ["/repos/example/demo"]
    assert exc.value.code == ("unavailable" if payload.get("private") is True else "invalid_response")


@pytest.mark.parametrize("sha", ["a" * 39, "g" * 40, "a" * 41, None])
def test_invalid_commit_sha_is_not_returned(sha):
    answers = iter([_repo(), {"sha": sha}])
    with pytest.raises(github_public.GitHubLookupError) as exc:
        github_public.resolve_public_repository("Example/Demo", fetch=lambda _: next(answers))
    assert exc.value.code == "invalid_response"


def test_default_fetch_uses_fixed_host_headers_timeout_and_bounded_json(monkeypatch):
    seen = []
    handlers_seen = []

    class Opener:
        def open(self, request, timeout):
            seen.append((request.full_url, dict(request.header_items()), timeout))
            data = _repo() if len(seen) == 1 else {"sha": "c" * 40}
            return io.BytesIO(json.dumps(data).encode())

    def build_opener(*handlers):
        handlers_seen.extend(handlers)
        return Opener()

    monkeypatch.setattr(github_public.urlrequest, "build_opener", build_opener)
    pin = github_public.resolve_public_repository("example/demo")
    assert pin.commit_sha == "c" * 40
    assert len(handlers_seen) == 2
    assert all(
        handler.redirect_request(None, None, 302, "redirect", {}, "https://evil.test") is None
        for handler in handlers_seen
    )
    assert [item[0] for item in seen] == [
        "https://api.github.com/repos/example/demo",
        "https://api.github.com/repos/Example/Demo/commits/main",
    ]
    for _, headers, timeout in seen:
        assert 0 < timeout <= 10
        assert "Authorization" not in headers
        assert "User-agent" in headers
        assert "Accept" in headers


@pytest.mark.parametrize(("error", "code", "retryable"), [
    (HTTPError("https://api.github.com/", 404, "missing", {}, None), "unavailable", False),
    (HTTPError("https://api.github.com/", 429, "rate", {}, None), "rate_limited", True),
    (HTTPError("https://api.github.com/", 503, "server", {}, None), "unavailable", True),
    (HTTPError("https://api.github.com/", 302, "redirect", {}, None), "invalid_response", False),
    (URLError("offline"), "network_unavailable", True),
    (TimeoutError("slow"), "network_unavailable", True),
])
def test_transport_errors_are_safe(monkeypatch, error, code, retryable):
    class Opener:
        def open(self, request, timeout):
            raise error

    monkeypatch.setattr(github_public.urlrequest, "build_opener", lambda *handlers: Opener())
    with pytest.raises(github_public.GitHubLookupError) as exc:
        github_public.resolve_public_repository("example/demo")
    assert (exc.value.code, exc.value.retryable) == (code, retryable)
    assert "https://" not in str(exc.value)


@pytest.mark.parametrize("body", [b"not-json", b"{}", b"x" * 65537])
def test_malformed_or_oversized_responses_are_rejected(monkeypatch, body):
    class Opener:
        def open(self, request, timeout):
            return io.BytesIO(body)

    monkeypatch.setattr(github_public.urlrequest, "build_opener", lambda *handlers: Opener())
    with pytest.raises(github_public.GitHubLookupError) as exc:
        github_public.resolve_public_repository("example/demo")
    assert exc.value.code == "invalid_response"
