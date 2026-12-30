# JD Requirement Priority Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Classify JD skill mentions as mandatory, preferred, or uncertain while marking all CV mentions not applicable and preserving provenance without exposing JD text.

**Architecture:** A pure local classifier receives one mention plus bounded source context and applies shared clause boundaries, cue boundaries, and line-based section context. A profile-scoped service consumes `NormalizationBatch`, re-reads authorized manual/PDF source content by revision/hash, and returns immutable priority proposals with only bounded reason enums and locators.

**Tech Stack:** Existing Python, SQLAlchemy, PyMuPDF, pytest, disposable PostgreSQL; no dependencies.

**Spec:** `docs/superpowers/specs/2026-12-30-jd-requirement-priority-design.md`

**Execution:** Native. Implemented and verified; backend suite **187 passed, 0 skipped**, `pip check` passed.

## Global Constraints

- `source_kind=jd` returns `mandatory | preferred | uncertain`; `source_kind=cv` always returns `not_applicable`.
- Consume `NormalizationBatch`; do not accept raw client text. Re-read authorized `SourceDocument.text_content` for manual sources or existing PDF page text for PDF sources, with matching source revision/hash.
- Reuse extraction clause boundaries; add line-based section context from a recognized heading until the next recognized heading, with no “same-level” tree assumption.
- Cue matching uses non-letter/number/underscore outer boundaries and preserves punctuation-bearing skill labels.
- `negated` and `uncertain` polarity never enter mandatory/preferred denominators; prohibited/non-required/maybe-required language returns `uncertain`.
- `priority_reason` is a bounded enum; `evidence_locator` contains only type/start/end/page, never JD text, URL, path, or parser detail.
- Revalidate active profile/scope, source kind, access state, usage policy, revision/hash and locator. No API/UI/schema/write/network/LLM/embedding/coverage report/draft-confirm changes.
- Batch results are immutable, bounded, synthetic-test-only and do not leak unauthorized source text.

## Review Focus

- A JD heading line and a cue clause disagree: return `uncertain`, not whichever appears first (Task 1).
- A cue such as `required` is a substring of another word or a punctuation-bearing label: do not match it (Task 1).
- A JD file source cannot be read by the current JD extraction pipeline: return safe unavailable instead of treating its metadata/URL as content (Task 2).
- A CV contains “must”, “required”, or “preferred”: return `not_applicable` without reading it as JD priority (Task 2).
- A source is blocked, belongs to another profile, or changed revision/hash after normalization: omit body and return safe unavailable status (Task 2).

## File Responsibilities

- Create `backend/app/requirement_priority_types.py`: frozen output/context contracts and read-only evidence locator.
- Create `backend/app/requirement_priority_matching.py`: pure line/section/cue/polarity classifier.
- Create `backend/tests/test_requirement_priority_matching.py`: pure rule, boundary, polarity and section tests.
- Create `backend/app/requirement_priority.py`: `NormalizationBatch` consumer, source authorization/context loading, status mapping.
- Create `backend/tests/test_requirement_priority.py`: manual/PDF/profile/privacy integration tests.
- Modify `docs/project_plan.md`: mark only JD priority task after full verification.

## Contracts

Use frozen dataclasses and recursively immutable mappings:

- `Priority = Literal["mandatory","preferred","uncertain","not_applicable"]`.
- `PriorityReason = Literal["mandatory_heading","required_clause","preferred_heading","preferred_clause","negated_clause","uncertain_conflict","uncertain_context","source_kind_cv"]`.
- `PriorityLocator = Mapping[str, str | int]` with exactly:
  `{"type":"line","start":int,"end":int}`, `{"type":"span","start":int,"end":int}`,
  or `{"type":"page","page":int,"start":int,"end":int}`.
- `PriorityResult` retains `mention_index`, original `LocatedMention`/canonical result reference for authorized sources, `priority`, `priority_reason`, `evidence_locator`, source ID/revision/hash, and no source body. For unavailable source/context, mention/evidence/priority/reason are `None` and `reason_code` is safe.
- `PriorityBatch` retains source/extraction status and `results`; unavailable results omit mention text/reference and use reason `source_unavailable` or `invalid_context`.

## Task 1: Pure priority classifier

**Files:**
- Create: `backend/app/requirement_priority_types.py`
- Create: `backend/app/requirement_priority_matching.py`
- Test: `backend/tests/test_requirement_priority_matching.py`

**Interfaces:**
- `classify_priority(text: str, mention_start: int, mention_end: int, mention_polarity: Literal["affirmed","negated","uncertain"], source_kind: Literal["cv","jd"], language_tag: str | None = None) -> PriorityDecision`.
- `PriorityDecision(priority, reason, evidence_locator)` is immutable and contains no source text.

- [x] **Step 1: Write failing pure tests.** Cover `Mandatory requirements` and `Preferred requirements` line sections; `Python is required` and `FastAPI would be a plus`; no heading/cue => uncertain; contradictory heading/cue => uncertain; cue at word boundaries only; punctuation labels; `must not use`, `not required`, `may be required`; sentence-boundary non-leakage; multi-skill same clause; CV always not_applicable; bounded reason and locator without text.
- [x] **Step 2: Run RED:** `backend/.venv/bin/python -m pytest backend/tests/test_requirement_priority_matching.py -q`; expected failure because module/contracts do not exist.
- [x] **Step 3: Implement minimal pure classifier.** Split source into line/sentence/clause spans without changing original offsets; recognize bounded English/Vietnamese heading/cue patterns defined by the spec; derive active section from nearest prior heading to next heading; reuse the same sentence/contrastive clause boundary semantics as extraction; make negated/uncertain polarity conservative; choose `uncertain` on conflict or missing reliable locator. Never infer from role/title/action verbs.
- [x] **Step 4: Run GREEN:** same focused test; all pure tests pass.

## Task 2: Profile-scoped batch service

**Files:**
- Create: `backend/app/requirement_priority.py`
- Test: `backend/tests/test_requirement_priority.py`

**Interfaces:**
- `prioritize_requirements(session: Session, profile_id: UUID, batch: NormalizationBatch) -> PriorityBatch`.
- Input validation rejects malformed batch/status/locator/source IDs and more than 256 results with safe `ValueError` before source reads.
- Service checks each distinct source once per call through fresh joins:
  `Profile → Scope → SourceDocument`, requiring active profile scope, available source, user-provided policy, CV/JD kind and matching revision/hash.
- Manual JD text reads stored `text_content`; CV mentions need no body read because their priority is always not applicable. Current repository upload contract stores PDFs only as CVs, so a JD with `content_mode=file` is safely unavailable until JD PDF ingestion exists; no new upload capability is added here. No URL/metadata is treated as content.

- [x] **Step 1: Write failing integration tests.** Build synthetic JD/CV sources and real extraction/normalization batches. Assert mandatory/preferred/uncertain results, section and cue evidence locators, original mention offsets, source revision/hash, and no body in result/reason. Assert CV with “must/required/preferred” returns not_applicable.
- [x] **Step 2: Add failing boundary tests.** Assert negated/uncertain polarity exclusion, manual text offsets, JD file unavailable, CV file returns not_applicable without body read, profile mismatch, blocked/deleting source, wrong kind, revision/hash mismatch, malformed locator/status, empty extraction status and no write side effects. Assert private mention text is omitted when unavailable.
- [x] **Step 3: Run RED:** `backend/.venv/bin/python -m pytest backend/tests/test_requirement_priority.py -q` with disposable PostgreSQL; expected failure because service is absent.
- [x] **Step 4: Implement service.** Validate `NormalizationBatch`; authorize and load each source once; build page/manual contexts with bounded locators; call pure classifier per mention; keep canonical mapping/polarity unchanged; map source failures to safe unavailable results; return immutable output. Do not recompute canonical skills or mutate DB.
- [x] **Step 5: Run GREEN:** `backend/.venv/bin/python -m pytest backend/tests/test_requirement_priority_matching.py backend/tests/test_requirement_priority.py backend/tests/test_skill_normalization.py -q`; expected all pass, zero skips.

## Task 3: Full verification and delivery

- [x] **Step 1: Run full suite:** `backend/.venv/bin/python -m pytest backend/tests -q` with DB enabled; `backend/.venv/bin/python -m pip check`; record actual counts and zero skips.
- [x] **Step 2: Review implementation** against this approved spec and Review Focus. Fix Critical/Important findings with regression RED→GREEN, then rerun full suite.
- [x] **Step 3: Check changed files** for whitespace/private data and run `git diff --check`; inspect untracked files separately.
- [x] **Step 4: Mark only “Phân biệt requirement bắt buộc và ưu tiên trong JD”** in `docs/project_plan.md` after verification; record limitations and review result here.

## Self-review and execution record

- Spec coverage maps to Tasks 1–2: NormalizationBatch input, source reread/provenance, polarity relation, line-based headings, cue boundaries, profile isolation, bounded evidence and CV not_applicable.
- Priority classification does not calculate coverage; later coverage/report work owns mandatory/preferred denominators.
- PDF processing reuses existing extraction and keeps page locators; no OCR or new persistence.
- Implemented local bilingual cue/heading classifier and profile-scoped `NormalizationBatch` service. Unavailable sources have null priority/reason and omit mention text.
- Validation: full DB-enabled backend suite **187 passed, 0 skipped**; `pip check` passed; focused priority suite **19 passed**; whitespace checks passed.
- Scope limitation: current repository only supports stored PDF upload as CV. JD file sources return safe unavailable; this task does not add JD PDF ingestion.
- Canonical mapping/candidates are passed through unchanged; no API/UI/schema, writes, network calls or new dependencies.
- Repository has no commits; changes remain uncommitted and no commit/push was requested.
