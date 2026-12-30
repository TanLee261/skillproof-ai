# Canonical Skill Normalization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Map CV/JD mentions to exact canonical candidates with versioned alias provenance, preserving ambiguity and original evidence.

**Architecture:** Extend the existing corpus lookup with a shared provenance-bearing query; keep existing ID-only callers compatible. A separate internal normalization service validates the pinned metadata index and profile-owned source snapshots, then wraps each original mention with a read-only mapping proposal.

**Tech Stack:** Existing Python, SQLAlchemy, PostgreSQL/pgvector and pytest; no new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-30-canonical-skill-normalization-design.md` (approved).

**Status:** Complete. Native execution delivered and reviewed. Final backend verification: **168 passed, 0 skipped**; `pip check` passed.

## Global Constraints

- Exact language tag → base language → `und`, first tier with eligible results wins; no vi→en translation, stripping diacritics, fuzzy/embedding lookup.
- Index purpose `skill_normalization`, representation `metadata`, state `active` or `retired`; active knowledge scope; corpus `validated` or `retired`. Never select newest index implicitly.
- Preserve mention text, offsets, immutable locator, source revision/hash, polarity, extraction normalization and candidate version. Lookup uses mention.text, not skill_label.
- At most 256 mentions per call. Invalid input raises safe `ValueError`; invalid source/index returns unavailable. Unexpected DB failures propagate.
- Alias provenance excludes blocked sources; any blocked SkillSource contribution disqualifies its skill, following current corpus eligibility.
- No API/UI/schema, writes, network calls, canonical confirmation, E-level, JD priority, alias generation or benchmark claims.
- Synthetic data and disposable PostgreSQL only. No commit/push without owner request; preserve current untracked work.

## Review Focus

- Multiple alias assertions for one skill must preserve all eligible provenance without becoming ambiguous (Task 1).
- A blocked alias at a preferred language tier must not prevent valid fallback; a blocked SkillSource must disqualify the skill (Task 1).
- A reused Session must re-check index/source access instead of relying on stale ORM state (Task 2).
- Detection unknown/negated mentions can match canonical names without becoming affirmed or confirmed (Task 2).
- A mixed batch with an invalid private source must not disclose its mention text through a returned result (Task 2).

## File Responsibilities

- Modify `backend/app/corpus.py`: shared detailed lookup and compatible ID-only wrapper.
- Create `backend/app/skill_normalization_types.py`: immutable candidate, alias provenance and result types; shared by corpus and service without circular imports.
- Modify `backend/app/indexes.py`: shared fresh eligibility lookup for published metadata index, preserve existing lookup signature.
- Create `backend/app/skill_normalization.py`: batch validation, profile-scoped source checks, result status mapping.
- Create `backend/tests/test_skill_normalization.py`: synthetic alias and service integration coverage.
- Modify `backend/tests/test_corpus.py`: preserve existing lookup behavior; reuse `pilot_files` fixture helper.
- Modify `docs/project_plan.md`: mark only canonical skill/alias task after verified completion.

## Contracts

Frozen dataclasses with tuple collections; nested JSON locator structures copied and recursively frozen (read-only mappings/tuples).

- `AliasEvidence(alias_text: str, language_tag: str, source_id: UUID, source_revision: str, source_sha256: str, locators: tuple)`; locators preserve original JSON values without exposing mutable model JSON.
- `CanonicalCandidate(skill_id: UUID, canonical_key: str, preferred_label: str, evidence: tuple[AliasEvidence, ...])`.
- `AliasLookup(matched_language: str | None, candidates: tuple[CanonicalCandidate, ...])`.
- `PublishedMetadata(index_id: UUID, corpus_version_id: UUID)`.
- `CanonicalResult(mention_index: int, mention: LocatedMention | None, index_id: UUID, corpus_version_id: UUID | None, requested_language: str, matched_language: str | None, status: Literal["matched","ambiguous","unknown","unavailable"], canonical_skill_id: UUID | None, candidates: tuple[CanonicalCandidate, ...], reason_code: Literal["source_unavailable","index_unavailable"] | None)`.
- `NormalizationBatch(extraction_status: str, extraction_reason_code: str | None, results: tuple[CanonicalResult, ...])`.

Results stay in input order. For unauthorized/stale source, omit the original mention from output (`mention=None`) and use ordinal `mention_index` for caller correlation; do not echo private text. For an authorized source with invalid index, retain mention but return `index_unavailable` and no corpus metadata. Source denial takes precedence when both fail. All unavailable results have empty candidates and null canonical ID.

## Task 1: Exact alias lookup with provenance

**Interfaces:**
- Add `lookup_skill_candidates(session: Session, corpus_id: UUID, alias: str, language_tag: str) -> AliasLookup` in `corpus.py`.
- Existing `lookup_skills(session, corpus_id, alias, language_tag) -> list[UUID]` becomes an ID projection of that lookup, retaining signature, sorting and empty-result behavior.

- [x] **Step 1 — Write tests before production changes.** In `test_skill_normalization.py`, import `database, migrated` fixtures and reuse `test_corpus.pilot_files` with synthetic variants. Tests:
  - `test_aliases_keep_all_supporting_sources`: two eligible assertions for one skill yield one candidate, both source IDs/revisions/hashes/locators, correct canonical_key/preferred label.
  - `test_ambiguous_alias_keeps_all_skills`: one alias mapped to two skills yields two ordered IDs; no selection.
  - `test_language_tiers_stop_at_first_eligible_level`: vi-VN, vi and und fixture rows; first nonempty tier wins, blocked alias permits fallback; no vi→en fallback.
  - `test_blocked_skill_contribution_excludes_candidate`: blocked SkillSource removes that skill even with an available alias; blocked evidence never returned.
  - `test_unicode_lookup_preserves_symbols`: NFC/NFD, width/case/whitespace variants match; `C`, `C++`, `C#`, `.NET` remain distinct; unaccented alias does not match accented-only alias.
  - `test_alias_evidence_is_deeply_read_only`: attempts to mutate nested locator mappings/arrays fail and cannot change another result.
- [x] **Step 2 — Observe RED.** Run `backend/.venv/bin/python -m pytest backend/tests/test_skill_normalization.py -q`; confirm new lookup behavior is missing, not a broken fixture.
- [x] **Step 3 — Implement types and shared query.** Extend the current eligible-alias query to select skill identity, corpus-pinned SkillVersion and alias source revision/hash/locators together. Group by skill ID at the first eligible language tier; sort evidence by source ID and alias text. Reuse normalize_alias and language-tag handling; do not infer assertion provenance from SkillSource locators. Copy/freeze JSON before returning.
- [x] **Step 4 — Verify GREEN and compatibility.** Run `backend/.venv/bin/python -m pytest backend/tests/test_skill_normalization.py backend/tests/test_corpus.py -q` with PostgreSQL configured. Expected: all pass, zero skips; old ID-only lookup tests unchanged.

## Task 2: Scoped batch normalization

**Interfaces:**
- Add `get_published_metadata(session: Session, index_id: UUID) -> PublishedMetadata | None` in `indexes.py`; use a fresh column-based joined SELECT over index/corpus/knowledge scope, checking matching scope ownership and eligibility. Existing `lookup_metadata_skills` delegates validation to this helper and preserves its ValueError contract.
- Add `normalize_mentions(session: Session, profile_id: UUID, extraction: MentionResult, index_id: UUID, language_tag: str = "und") -> NormalizationBatch` in `skill_normalization.py`.

Validation before DB access: maximum 256 mentions; valid language tag using current casing/rules; valid extraction status/reason consistency; mentions only for `mentions_found`. Each span has integer non-bool `0 <= start < end`, `end-start == len(text)`, nonempty text, source_kind cv/jd. Locator is exactly manual_text or page with positive integer non-bool page; revision, digest, UUID and enums conform to extractor contract. No PDF reparsing and no substring claim for untrusted client input.

Batch empty preserves extraction status/reason and returns results=(); validate tag/structure even when empty. Check each distinct source once with a fresh joined SELECT containing active profile/scope, source access/policy/kind, revision/hash and content_mode. Manual locator requires text mode; page locator requires CV file mode. Cache only within this call, never across calls.

- [x] **Step 1 — Add failing service tests.** Extend `test_skill_normalization.py`, using source input helpers and real extraction outputs:
  - `test_matched_ambiguous_unknown_statuses`: 1/2/0 candidates map to exact statuses and canonical ID only for matched.
  - `test_unknown_detection_and_negation_preserved`: alias lookup uses raw text despite null/different skill_label; all original evidence fields and polarity unchanged.
  - `test_source_denial_and_snapshot_mismatch`: distinct active owner, missing/deleting profile, blocked source, revision/hash/kind mismatch, and incompatible locator/mode yield safe source_unavailable with no mention body.
  - `test_index_and_corpus_eligibility`: missing index, wrong purpose/representation, unpublished state, inactive knowledge scope and building/failed corpus yield index_unavailable; use valid fixture lifecycles, never disable DB guards.
  - `test_retired_index_is_pinned`: old/new corpora with changed aliases/labels return their own version, including retired index.
  - `test_mixed_batch_and_reused_session`: authorized and stale/foreign sources handled independently; access revocation in another transaction observed on next call with same Session; alternate candidate/index versions never leak.
  - `test_input_limits_empty_and_invalid`: 256 accepted, 257 ValueError; malformed tags, negative/boolean/page offsets and inconsistent extraction states rejected; empty results preserve no_mentions/no_readable_text/unavailable.
  - `test_normalization_has_no_write_side_effects`: stored source/hash/row counts unchanged, no persisted aliases and no private files generated.
- [x] **Step 2 — Observe RED.** Run the new service tests with DB configured; confirm missing service/behavior is the cause. Existing guard tests may pass immediately; record these as added coverage, not fabricated RED.
- [x] **Step 3 — Implement metadata helper and normalizer.** Validate inputs; gather authorized source snapshots; load pinned metadata; call Task 1 lookup on mention.text only; map statuses and deep-read-only outputs. Preserve original trusted mention for eligible source, including candidate_version. Empty corpus match is unknown only after index/corpus validation; SQL errors are not converted to unknown/unavailable.
- [x] **Step 4 — Verify focused GREEN.** Run `backend/.venv/bin/python -m pytest backend/tests/test_skill_normalization.py backend/tests/test_corpus.py backend/tests/test_mention_extraction.py -q`. Expected: all pass, zero skipped DB tests. Fix fixture mistakes separately from actual failures.

## Task 3: Whole-feature review and verification

- [x] **Step 1 — Run full backend checks.** `backend/.venv/bin/python -m pytest backend/tests -q` with `SKILLPROOF_TEST_ADMIN_URL`; `backend/.venv/bin/python -m pip check`. Derive URL locally with SQLAlchemy URL.create and render_as_string(hide_password=False), never print credentials. Expected all pass, zero skips; record real counts.
- [x] **Step 2 — Independent read-only review.** Review changed files against approved spec, especially eligibility/provenance equality, language fallback, stale Session checks and preservation of polarity. No commit range exists in this unborn repo; provide explicit file list. Fix important findings with regression RED→GREEN, then rerun affected tests/full suite when code changed.
- [x] **Step 3 — Update delivery record.** After successful verification, mark only “Chuẩn hóa canonical skill và alias Việt/Anh” in `docs/project_plan.md`. Record command results, any limits and honest historical deviations in this plan. Inspect changed/untracked files for whitespace/private data; `git diff --check` alone does not inspect untracked files.

## Self-review and handoff

### Execution record

- Implemented exact alias normalization with pinned metadata index/corpus,
  provenance-bearing candidates, ambiguity preservation, source authorization,
  immutable outputs and no writes/network calls.
- Final verification: DB-enabled `backend/tests -q --tb=short` — **168 passed,
  0 skipped**; `pip check` passed; whitespace checks passed.
- Independent final review: **Ready**, no Critical/Important findings.
- Non-blocking observations: stricter shape/length validation for
  `source_revision`/`candidate_version` could be added later; result classes
  remain in `skill_normalization.py` rather than the shared types module.
- Work remains uncommitted on `chore/project-workflow` because the repository
  has no commit and the owner did not request commit/push.

- All approved spec requirements map to Tasks 1–2; review focus cases have named tests. Task 3 gates completion and roadmap update.
- Identity and normalization algorithms unchanged; provenance is one shared query path, not independently reconstructed metadata.
- Caller-owned extraction is internal and trusted; source authorization is rechecked. Batch normalization is bounded, but cancellation of an in-flight read after concurrent revocation is not guaranteed.
- Native execution remains selected. No worktree/commit is forced on this unborn repository. Await plan approval before implementation.
