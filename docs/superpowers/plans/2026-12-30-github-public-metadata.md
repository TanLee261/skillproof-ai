# GitHub Public Repository Metadata Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Resolve a public GitHub repository to its canonical metadata and a pinned full commit SHA, without downloading source.

**Architecture:** A backend service validates `owner/repo`, calls fixed GitHub REST endpoints via a bounded, no-redirect HTTPS transport, and returns an immutable metadata value. Callers can supply a branch/tag/SHA or use the repository's reported default branch; they must use the returned SHA for later snapshot acquisition. No route, DB change or credential handling is introduced.

**Tech Stack:** Python standard library `urllib.request`/`json`, existing backend pytest.

**Spec:** `docs/superpowers/specs/2026-12-30-github-public-metadata-design.md`

## Global Constraints

- Public repositories only; no PAT/OAuth/private/Enterprise support. Never transmit CV, private code or credential.
- No arbitrary outbound URL: fixed `https://api.github.com/repos/` endpoints; reject redirects and invalid names/refs.
- Return full 40-hex commit SHA, not a moving branch as snapshot identity.
- Don't fetch/execute source code, add dependencies, DB schema, route, worker or UI.
- Preserve other uncommitted work; do not commit/push without an explicit request.

## Review Focus

- Ref contains slash, spaces, `%` or traversal-like content: encoded safely or rejected without changing the request host/path prefix.
- GitHub redirects or reports `private: true`: deny and avoid a second request for the commit.
- Missing/mismatched repo identity, malformed JSON, wrong SHA or unexpected response shape: fail closed with safe errors.
- Rate limit, 404, 5xx, timeout or network failure: expose stable safe categories and allow retry for transient failures; do not echo response body.
- Default branch changes after lookup: returned SHA remains pinned, so downstream code must not derive a fresh branch HEAD.

---

### Task 1: Implement and verify public metadata resolver

**Files:**
- Create: `backend/app/github_public.py`
- Create: `backend/tests/test_github_public.py`
- Modify: `docs/project_plan.md`
- Modify: `backend/README.md`

**Interfaces:**
- Consumes: GitHub REST `GET /repos/{owner}/{repo}` and `GET /repos/{owner}/{repo}/commits/{ref}`; standard-library HTTP client.
- Produces: `resolve_public_repository(repository: str, ref: str | None = None, *, fetch: Callable[[str], dict] | None = None) -> PublicRepoPin` (frozen dataclass: `full_name`, `html_url`, `default_branch`, `commit_sha`). The default fetch uses GitHub HTTPS, explicit request headers, finite timeout and no redirects. `GitHubLookupError` exposes only safe `code` and `retryable`.

- [x] **Step 1: Write tests for pinning and input safety.**
  - Fake `fetch(path)` asserts exactly two API paths for default and explicit ref; assert canonical owner/name, public-only and full SHA. Include branch with slash; reject invalid repository/ref before any fetch.
  - Test mismatched `full_name`, `private: true`, missing fields, non-hex/short SHA; assert no source fetch or credential on any request.
- [x] **Step 2: Run RED.**
  - Run: `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_github_public.py -q`
  - Expected: FAIL because `app.github_public` is missing.
- [x] **Step 3: Implement resolver and safe transport.**
  - Fixed API prefix; validate path segments (no arbitrary URL/host); percent-encode valid refs, normalize/validate response identity and HTTPS `html_url`; only fetch commit after public metadata check.
  - Use injected fetch for resolver tests; default fetch uses no-redirect HTTP opener with bounded timeout, response-size cap and JSON parsing; map 404/private to unavailable, 403/429/5xx/timeouts to retryable as appropriate, malformed payload/redirect to safe non-success errors.
- [x] **Step 4: Write transport tests and verify GREEN.**
  - Stub the HTTP opener locally to assert no auth header, correct Accept/User-Agent, timeout and redirect rejection, HTTP 404/429/5xx, malformed JSON and oversized response. No actual GitHub request in tests.
  - Run: `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_github_public.py -q`
  - Expected: PASS.
- [x] **Step 5: Verify scope, document, and tick roadmap.**
  - Run backend suite with disposable PostgreSQL and focused tests; run `git diff --check`. Compare any unrelated pre-existing failures separately rather than hiding them.
  - Document public-only/no-code-download contract in `backend/README.md`; tick only `Tích hợp GitHub API, lấy repository metadata và commit SHA` in `docs/project_plan.md` when verified. No benchmark claim.

## Handoff

The design is approved. Implementation requires the owner's approval of this plan; execute inline on the current checkout unless the owner changes that instruction. No commit or push without a separate request.
