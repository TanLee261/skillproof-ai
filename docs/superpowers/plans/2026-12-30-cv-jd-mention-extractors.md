# CV/JD Mention Extractors Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Status:** Complete, including follow-up boundary coverage and immutable locators. Verified backend suite: 158 passed, 0 skipped. Historical TDD deviations remain recorded below; completion means verified deliverables, not a rewritten execution history.

**Goal:** Return reviewable, source-located CV skill and JD requirement mentions without inferring canonical skills, priority, or competency.

**Architecture:** A pure local matcher handles candidate validation, Unicode-safe offsets, narrow direct-mention patterns, and clause-local polarity. A profile-scoped service loads one authorized source snapshot and produces in-memory results. The existing PDF reader is extended to expose checked provenance and safe failure categories without changing its public call signature or storing extracted text.

**Tech Stack:** Python (project venv), SQLAlchemy, PostgreSQL disposable test DB, PyMuPDF, pytest; no new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-30-cv-jd-mention-extractors-design.md`

## Global Constraints

- Read only active profile-owned CV/JD with `access_state=available`, `usage_policy=user_provided`; CV text/PDF and JD text only. Never fetch JD URL or use metadata as document text.
- Candidate list and version come from the caller; do not select the newest taxonomy, alias, or index. Labels are not canonical identities.
- Unicode code-point offsets `[start,end)` refer to stored `text_content` (already `.strip()`ed at input) or to one original PDF page; pages are 1-based. Normalize for comparison only, mapping spans back to originals.
- Preserve `source_revision=revision_key`, `source_sha256=content_sha256`, scope, and locator; PDF SHA-256 is over validated file bytes, manual SHA-256 is over stored UTF-8 text.
- PDF limits remain 10 MiB stored bytes, 100 pages, and 2 MiB extracted UTF-8; manual text limit remains 1 MiB. No OCR, persistence, new API/migration, E-level, JD Must/Preferred, or cloud calls.
- No CV/JD content, path, parser error, or credentials in errors/logs/tests. Use synthetic fixtures only. Do not commit/push or change project license.

## Review Focus

- Stored manual text's leading spaces were stripped on input: return offsets against stored text, not the original request (Task 3).
- Unicode decomposed accents and casefold expansions: match without splitting an original grapheme or returning normalized offsets (Task 2).
- `C++`, `C#`, `.NET`, `Node.js` and `NoSQL`/`SQL` adjacency: honor literal punctuation and external letter/number/underscore boundaries (Task 2).
- PDF bytes replaced or source metadata inconsistent during read: never publish a mismatched hash/revision with parsed text (Task 1/3).
- Ambiguous clause with negation and contrasting clause: do not carry negation from Docker to Python; keep `Redis hay Kafka` under one negation (Task 2).

## File Responsibilities

- Modify `backend/app/pdf_text_extraction.py`: authorized, hash-checked PDF read; provenance and safe failure reason.
- Modify `backend/tests/test_pdf_text_extraction.py`: PDF authorization, provenance, parser/file errors and existing regression coverage.
- Create `backend/app/mention_matching.py`: pure bounded candidate and direct-pattern matching; polarity and original spans.
- Create `backend/tests/test_mention_matching.py`: pure matcher and Unicode/polarity/limits tests.
- Create `backend/app/mention_extraction.py`: profile-scoped source load and result mapping for CV/JD.
- Create `backend/tests/test_mention_extraction.py`: synthetic DB/PDF integration, status, provenance, privacy, immutability.
- Modify `docs/project_plan.md`: check only the CV/JD extractor task after full verification.

---

### Task 1: Checked PDF provenance and safe error categories

**Files:**
- Modify: `backend/app/pdf_text_extraction.py`
- Test: `backend/tests/test_pdf_text_extraction.py`

**Interfaces:**
- Keep `extract_cv_pdf_text(session: Session, profile_id: UUID, source_id: UUID) -> PdfTextResult`.
- Extend immutable `PdfTextResult` with `source_revision: str` and `source_sha256: str` for the public service result. Keep `_extract_pdf_pages(pdf_bytes: bytes, source_id: UUID) -> PdfTextResult` usable in existing pure tests: its provenance fields may be `None` until the checked source is read.
- Extend `PdfExtractionError(ValueError)` with `reason_code: Literal["source_unavailable", "pdf_unprocessable"]`, retaining safe existing messages. Authorization/storage/hash mismatch ⇒ `source_unavailable`; after validated file bytes, PDF parse/encryption/page/text cap ⇒ `pdf_unprocessable`.

- [x] **Step 1: Add and verify regression tests.** Assert the stored PDF result has the *same* `revision_key` and `content_sha256` as its authorized source, that a source with `usage_policy != "user_provided"` is denied, and that file missing/hash mismatch and corrupt/encrypted PDF get the corresponding safe `reason_code` (without leaking test secrets). Assert existing page/empty behavior still works.
- [x] **Step 2: Run red:** `backend/.venv/bin/python -m pytest backend/tests/test_pdf_text_extraction.py -q` (DB cases require `SKILLPROOF_TEST_ADMIN_URL`; no skipped DB tests count as proof).
- [x] **Step 3: Implement minimal PDF changes.** Read metadata once in the scoped query; validate policy along with existing guards, then read with current no-symlink FD path; compare hash to bytes read before parse; build returned provenance from the *same* selected source. Avoid a second metadata query or re-opening the file. Classify parse errors only after byte/hash validation. Do not weaken earlier guards/tests.
- [x] **Step 4: Run green:** same command with DB configured; all focused tests pass, zero skips.

Step 1 complete: explicit checksum-mismatch and encrypted-PDF reason-code assertions added in the follow-up. These assertions passed against existing behavior; the original missing provenance/policy/error features had their own observed RED→GREEN cycle.

### Task 2: Bounded pure matcher and clause polarity

**Files:**
- Create: `backend/app/mention_matching.py`
- Test: `backend/tests/test_mention_matching.py`

**Interfaces:**
- `find_mentions(text: str, candidate_labels: tuple[str, ...]) -> tuple[RawMention, ...]` with immutable `RawMention(text: str, start: int, end: int, normalization: Literal["known_label", "unknown"], skill_label: str | None, polarity: Literal["affirmed", "negated", "uncertain"])`; no source metadata in pure matcher.
- Reject invalid candidate input with `ValueError` **before** scanning: up to 256 labels; each nonempty, <=128 Unicode code points, and unique after NFC + casefold; no arbitrary caller-supplied regex. Empty candidate list is allowed. Bounded compiled literal alternation, not one full-text scan per label.

- [x] **Step 1: Add failing candidate tests.** Parameterize labels `SQL`, `Go`, `C++`, `C#`, `.NET`, `Node.js`; assert literal original substrings and `[start,end)` in synthetic text, no SQL inside NoSQL/Go inside Google, overlap chooses longer, repeated mentions retain both spans, and NFC/NFD or casefold expansions return unsplit original spans. Assert duplicate `("Python","python")`, NFC/NFD duplicate, empty, >128 length, or 257 labels raise `ValueError` before matching; empty list on unrelated text gives `()`.
- [x] **Step 2: Run red:** `backend/.venv/bin/python -m pytest backend/tests/test_mention_matching.py -q`.
- [x] **Step 3: Implement validation and matching.** Build a comparison stream by grapheme-like units (base code point plus following combining marks) with `unicodedata.normalize("NFC", unit).casefold()` then NFC normalization, retaining each comparison unit's original start/end; only accept matches ending at unit boundaries. Check external adjacent original characters are not Unicode letters/numbers/`_` (combining marks attached to letters also count as adjacent). Escape literal labels in a single compiled alternation; longest first, deterministic order; reject matches falling inside another chosen span. Return original substring and original code-point offsets.
- [x] **Step 4: Run green:** same focused command; all candidate tests pass.
- [x] **Step 5: Add and verify polarity/direct-pattern tests.** Assert “Không biết Docker, chỉ dùng Python” ⇒ negated/affirmed; “Chưa dùng Redis hay Kafka” ⇒ both negated; “Tôi dùng Python. Chưa dùng Redis.” does not leak across sentences; English “I have not used Docker but use Python”; question/unknown cue ⇒ uncertain. With no candidates, direct “Tôi dùng Zig” and “Yêu cầu Zig” yield `normalization="unknown"`, `skill_label=None` and span `Zig`; titles, URLs, random capitalized words and unsupported/ambiguous constructions do not invent labels. Assert patterns never read beyond a sentence/clause or produce an unbounded token span.
- [x] **Step 6: Implement finite patterns and verify regression RED→GREEN.** Direct self-use `Tôi dùng X`/`I use X`, requirement `Yêu cầu X`/`Require X`, explicit negation `chưa dùng`/`không biết`/`not used`, uncertainty `có thể`/`maybe` and `?`, coordinate `hay`/`or` within one negated clause. Clause delimiters include sentence punctuation and contrastive `nhưng`/`but`/`chỉ dùng`; comma separates clauses only when followed by a new predicate, not merely a second item. Unsupported ambiguity defaults to `uncertain`; do not infer skill from a role/title. Keep unknown capture to one skill token or a punctuation-containing token (not a whole sentence).
- [x] **Step 7: Run green:** same focused command; all matcher tests pass.

Steps 5–6 complete by verified deliverables: review regressions were observed RED→GREEN. Historical deviation: initial candidate/polarity tests were written together and first failed at missing-module collection, not in separate behavioral RED cycles as originally planned. Checkbox wording now reflects actual verification; it does not claim that historical sequence was repeated.

### Task 3: Profile-scoped CV/JD extraction service

**Files:**
- Create: `backend/app/mention_extraction.py`
- Test: `backend/tests/test_mention_extraction.py`
- Modify: `docs/project_plan.md` (only after verification)

**Interfaces:**
- `extract_source_mentions(session: Session, profile_id: UUID, source_id: UUID, candidate_labels: tuple[str, ...], candidate_version: str) -> MentionResult`.
- Immutable `MentionResult(status: Literal["mentions_found","no_mentions","no_readable_text","unavailable"], reason_code: Literal["source_unavailable","pdf_unprocessable"] | None, mentions: tuple[LocatedMention, ...])`; `LocatedMention` extends pure mention fields with `source_id`, `source_revision`, `source_sha256`, `source_kind`, `candidate_version`, and `locator` (`{"type":"manual_text"}` or `{"type":"page","page": int}`). `reason_code` is set only when unavailable. Do not include source body in result.
- Validate `candidate_version` as nonblank <=128 code points and labels before querying a source. `candidate_version` is a caller-supplied pin, **not** proof that a corpus/index was checked; future caller owns candidate authorization/scope.

- [x] **Step 1: Add failing synthetic integration tests.** Create CV/JD manual inputs via `create_manual_source` and CV PDF via `save_cv_pdf`; assert revision/hash, stripped manual-text offsets, one-based multi-page locators, repeat mentions, no stored extraction rows/files, and URL-only metadata ignored. Assert same candidate snapshot/version reflected in every mention; for empty text/PDF scan/no matches assert `no_mentions`/`no_readable_text` separately (manual source itself must remain nonblank).
- [x] **Step 2: Add and verify boundary regression tests.** Other/missing/deleting profile, blocked source, wrong kind/content mode, unauthorized `usage_policy`, tampered PDF file/hash, corrupt validated PDF all return `unavailable` with safe reason; no leaked text/path, no cross-scope read. Validation errors (duplicate candidates, blank/oversize version) raise `ValueError`, not `unavailable`. Check source revision/hash captured from same authorized row for manual; from Task 1's checked PDF result for PDF. Page offsets and `.strip()` are verified against the actual stored text/page.
- [x] **Step 3: Run red:** `backend/.venv/bin/python -m pytest backend/tests/test_mention_extraction.py -q` with disposable PostgreSQL admin URL configured; zero skipped DB tests required at verification.
- [x] **Step 4: Implement the scoped service.** For manual sources select one active profile-owned available/user-provided CV/JD row (kind and mode checked); compute/verify hash of stored UTF-8 text, use its `revision_key` and `content_sha256` without a second read; `source_url` never becomes text. For PDF, call Task 1's reader once and use its returned checked metadata/pages; do not combine metadata from another query/result. Map per-unit raw mentions to located mentions; status based on readable text and mention count. If caller needs kind before choosing path, do one scoped source lookup and ensure PDF reader's returned revision/hash agrees with that lookup, or load PDF through a shared checked-source helper; never publish mismatched pair. Return only safe unavailable codes; do not swallow unrelated programming/DB errors.
- [x] **Step 5: Run green:** focused matcher, PDF, and service suites with DB enabled: `backend/.venv/bin/python -m pytest backend/tests/test_mention_matching.py backend/tests/test_pdf_text_extraction.py backend/tests/test_mention_extraction.py -q`; all pass, zero skips.
- [x] **Step 6: Verify full backend suite** with DB enabled (`backend/.venv/bin/python -m pytest backend/tests -q`), `backend/.venv/bin/python -m pip check`, and `git diff --check`; review changed paths for private data. Only then check the single CV/JD extractor checkbox in `docs/project_plan.md`. No benchmark claim, API, UI, or draft/confirm changes.

Step 2 complete: follow-up added direct service tests for unauthorized policy, unsupported kind/mode, manual hash mismatch, PDF provenance disagreement, a distinct active owner, deleting scope independently of blocked source, and separate candidate snapshots. Existing guard coverage passed immediately; no new guard implementation was necessary. Initial service RED was missing-module collection; after adding the service, a missing fixture import was corrected before successful DB execution.

## Self-review

### Execution record

- Native implementation completed; source files and focused tests added as listed.
- Final verification: DB-enabled `backend/tests -q --tb=short` — **158 passed,
  0 skipped**; `pip check` passed. No benchmark was run.
- Independent read-only review found four important issues (URL/path matching,
  unknown Unicode/token boundaries, clause polarity, ineffective storage regression
  fixtures); reproduced with failing tests and corrected in one fix pass.
- Follow-up resolved both minor findings: service boundary/snapshot tests added;
  locators now use copied read-only mappings. The locator mutation test failed before
  the fix and passed afterward. All 17 checklist steps are complete, with historical
  process deviations explicitly retained above.
- Work remains uncommitted on `chore/project-workflow` (unborn HEAD); no remote action.

- Spec coverage: source authorization, consistent provenance, PDF failure handling, original offsets, bounded/local matching, unknown direct mentions, clause polarity, statuses/locator, synthetic tests, and no persistence are assigned to Tasks 1–3. Canonical identity, JD priority, UI and confirmed snapshots remain separate roadmap work.
- Tests use the existing disposable `migrated` fixture; DB-enabled verification requires `SKILLPROOF_TEST_ADMIN_URL` (derive locally from `.env` without printing credentials). If unavailable, record skipped/Not Run instead of marking completion.
- Existing repository has no commits and all files are untracked. Do not create commits merely to satisfy a generic plan template; commit/push only on explicit owner request.
