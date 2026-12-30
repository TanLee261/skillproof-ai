# CV/JD draft editing and confirmed snapshots

**Status:** Owner-approved direction and clarifications; backend lifecycle
implementation completed and verified. HTTP/UI remain deferred.

## Intent

Allow an owner to review and edit extracted CV skills and JD requirements,
then confirm an immutable version that later analysis can pin. Confirmation
means the owner confirmed this input record, not that an inferred skill is
verified or that a person has a particular E-level.

## Approaches considered

1. **Persisted version lifecycle — selected.** Store editable draft rows and
   transition a version to confirmed atomically; confirmed rows cannot be
   changed. This matches REQ-01 and the existing database design guardrails.
2. **Edit source text and re-run extraction on confirm.** Smaller model, but
   does not let an owner correct individual extraction, canonical choice or JD
   priority. Not selected.
3. **Build UI and backend together.** A complete vertical slice, but overlaps
   the next roadmap item, “Kết nối UI S02 CV Setup và S03 JD Setup.” UI is
   deferred to that item.

## Current code and constraints

- `SourceDocument` stores immutable input payload and provenance; manual input
  strips outer whitespace and PDF upload currently supports CV only.
- `extract_source_mentions`, `normalize_mentions`, and
  `prioritize_requirements` return in-memory proposals. No CV/JD version or
  child skill/requirement tables exist in the current migration.
- Extractor candidate labels are caller-pinned; there is no approved API
  contract for a default candidate catalog. Canonical normalization requires
  a pinned metadata index/corpus.
- The existing design in `database-knowledge-base-design.md` is a guardrail,
  not finalized DDL. It requires CV/JD versions to pin source and corpus,
  drafts to be editable, confirmed versions and children to be immutable,
  and reports to use confirmed versions only.
- Stay local-first. Do not send CV/JD content to a network service or persist
  source text a second time.

## Goals

- Add backend persistence and lifecycle services for CV and JD versions.
- A draft pins the exact `SourceDocument` ID, source revision and SHA-256,
  candidate label version, and (for canonical mappings) metadata index and
  corpus version used to produce it.
- Draft child rows retain original mention text, offsets, polarity,
  normalization state, locator, source provenance and canonical candidates.
  JD rows additionally retain mandatory/preferred/uncertain priority.
- Permit editing an existing item's label, polarity, priority and canonical
  selection, and permit deleting false-positive items.
- Permit adding an item only when the submitted span exactly matches text in
  the pinned source revision and the locator is valid. An owner-added item is
  explicitly identified as owner-added; it is not presented as extractor
  output or independently verified evidence.
- A user can explicitly leave an unknown/ambiguous canonical mapping
  unresolved. The original text is retained; no alias is guessed and no
  requirement is silently removed.
- Confirm atomically after rechecking profile/source scope, source
  availability, revision/hash, pinned corpus/index eligibility and child
  invariants. Confirmation is idempotent; confirmed parent and child rows
  reject mutation.
- Creating a new draft from a confirmed version copies its reviewed items;
  it creates a new version and never changes the old snapshot.

## Non-goals

- UI implementation, report/coverage computation, E-level conclusions,
  learning roadmap, LLM, embedding, background worker or cloud integration.
- Editing or overwriting a `SourceDocument` payload. New/changed input is
  represented by a new source record using existing input operations. This
  feature pins source identity/hash; source-lineage UX is not added.
- Canonical taxonomy editing, alias creation, or silent re-normalization to a
  newer corpus. A user-selected canonical ID must belong to the pinned corpus
  and be one of the saved candidates, unless a separately specified explicit
  resolution operation is added.
- Confirmation as proof of competence, authorship or truth of a CV claim.

## Version lifecycle

Each `cv_versions` / `jd_versions` row is a version, with:

- `id`, `profile_id`, monotonic per-source `version_no`,
  `source_document_id`, `source_revision`, `source_sha256`;
- `state`: `draft` or `confirmed`; `created_at`, `updated_at`, nullable
  `confirmed_at`;
- pinned `candidate_version`, `index_id`, and `corpus_version_id`. The index
  and corpus pins are both required for this draft pipeline; they identify the
  exact interpretation basis even when all child mappings remain unresolved;
- an optimistic `edit_version` integer incremented by each successful edit.

There is at most one draft per source and source kind. Confirmed versions are
retained. Initial draft creation consumes a trusted in-process extraction and
normalization proposal; JD creation can additionally consume priority
proposals. It validates that every proposal refers to the same authorized
profile/source revision and uses at most 256 mentions. It does not accept
client-supplied source bodies or blindly trust client-supplied canonical IDs.

The service can create the next draft from a confirmed version by copying its
child rows. The caller then edits that draft. A changed source must first be
stored as a new immutable `SourceDocument`; it receives its own draft and
source pin. `revision_key`/hash are rechecked at create, edit and confirm.

## Child row contracts

`cv_skills` and `jd_requirements` are scoped to their owning version with
composite foreign keys. Each row stores:

- exact source mention text, `start`/`end`, bounded locator;
- `origin`: `extracted` or `owner_added`;
- normalization (`known_label` / `unknown`), mapping status
  (`matched` / `ambiguous` / `unknown`), resolution state
  (`pending` / `selected` / `unresolved`), polarity
  (`affirmed` / `negated` / `uncertain`), editable label;
- nullable `canonical_skill_id` and an immutable candidate-ID snapshot;
- stable row ID and display/order position.

JD rows also store priority (`mandatory` / `preferred` / `uncertain`) and a
bounded priority reason. CV rows do not store JD priority.

The display `label` is editable but is not source evidence. Existing row
`source_text`, span and locator are immutable. To correct a span, delete the
draft item and add a new owner-added item; the service derives `source_text`
from the pinned source after validating the submitted exact span. Canonical
selection must be from the saved, eligible candidates in the pinned corpus.
Unresolved items remain present.
Deleting a draft item removes it from that draft only; it does not delete
source data or a confirmed version.

`origin` records how a row entered the draft, not its last editor. Initial
pipeline rows use `extracted`; an item explicitly added by the owner uses
`owner_added`. Editing fields of an extracted row does not rewrite its origin.
Existing row source span/locator are immutable; correcting a span means
deleting that item and adding a new owner-added row with a verified exact
source substring. `source_revision` and `source_sha256` are stored once on the
parent version; the child’s composite FK to parent/scope ties its excerpt and
locator to that source pin.

## Editing and confirmation rules

- `edit_version` is required for each draft mutation. A stale edit returns a
  conflict instead of overwriting a newer draft.
- Only `draft` versions are mutable. Every mutating operation locks the parent
  version row and checks profile ownership and active scope.
- Confirm checks the caller's expected `edit_version`, verifies the source
  remains available and identical, validates all children and the pinned
  corpus/index. It changes state and `confirmed_at` in one transaction.
- The first confirmation requires the current `edit_version`. Confirmation
  does not increment `edit_version` (it counts content edits only). Repeating
  confirmation with the same current version returns the same immutable
  snapshot; a mismatching version returns conflict.
- Initial exact matches have `resolution_state=selected` and their canonical
  ID; initial ambiguous/unknown items have `pending`. Before confirmation,
  every pending item must be explicitly resolved to a saved candidate or
  marked `unresolved`. `unresolved` requires a null canonical ID. A selected
  ID must be one of the frozen candidates and a skill in the pinned corpus.
- A repeated confirm rechecks profile/source authorization before returning a
  snapshot. If the source is blocked, the profile is deleting, or source
  revision/hash no longer matches, privacy fail-closed behavior takes
  precedence over idempotent return.
- Any attempt to edit/delete a confirmed version returns conflict. DB guards
  enforce the same rule, not just application code.
- Ambiguous and unknown mentions are retained. Confirmation requires the
  owner to either select an eligible candidate or explicitly leave the item
  unresolved; no default candidate is inferred. `uncertain` JD priority may
  be confirmed as uncertain and is not converted into mandatory/preferred.
- CV `negated`/`uncertain` polarity remains distinct; confirming a CV snapshot
  does not upgrade polarity or E-level.
- Source/profile revocation or hash mismatch fails closed and does not return
  private mention bodies in error results.

## Service and API boundary

This item adds persistence and backend domain services, not HTTP endpoints or
UI. The following UI integration item will expose the service lifecycle over
HTTP after the candidate/index provider is decided. This separation is needed
because the current extraction service accepts caller-pinned candidate labels,
but the repository has no server-owned candidate catalog or extraction API.
Adding an endpoint that accepted arbitrary client mentions would weaken
provenance; inventing a default catalog would silently change extraction
semantics.

The service operations are:

1. create an initial draft from internally generated `MentionResult`,
   `NormalizationBatch`, and (for JD) priority proposals;
2. read a draft or confirmed version and child rows;
3. edit/add/delete draft items with optimistic version checks;
4. create the next draft from a confirmed version;
5. confirm a draft idempotently.

The service boundary must not accept arbitrary user-created extraction
proposals. Candidate labels and a published metadata index are explicitly
pinned in trusted server-side inputs. If no authorized pin is available,
draft creation fails safely rather than choosing “latest” silently.

## Persistence and privacy

- Add new Alembic migration and SQLAlchemy models for CV/JD versions and child
  rows; do not rewrite the foundation migration.
- Add DB constraints/triggers for state transitions, unique version numbers,
  one draft per source, immutable confirmed parent/children, and same-scope
  source/version ownership. `index_id` and `corpus_version_id` are both
  non-null; a composite FK pins the pair, and eligibility accepts published
  active or retired skill-normalization metadata indexes with a validated or
  retired knowledge corpus. `canonical_skill_id` is nullable; when set, it
  must belong to the pinned corpus by composite FK and to the saved candidate
  set by a DB guard. Candidate IDs are a JSON array of UUID strings.
- Profile deletion must include both version and child tables in its deletion
  contract. The repository has a deletion contract and job enqueue/fencing
  primitives, but no deletion worker/service; this feature does not claim or
  implement a complete deletion path. It only allows snapshot cleanup after
  the profile scope is marked `deleting`.
- Do not persist raw source text in version rows; preserve source locator,
  revision/hash and mention text only.
- No raw source content, absolute path, database exception, URL or parser error
  appears in API error messages.
- No outbound network or additional dependency.

## Acceptance criteria

- Initial extraction creates an editable CV/JD draft with exact source,
  candidate/index/corpus pins and child provenance.
- User can edit/delete draft items and add an item only with an exact span in
  the pinned source. Reject stale edit versions, invalid locators, foreign
  profile/source, mismatched revision/hash and non-candidate canonical IDs.
- Unknown/ambiguous items remain visible and can be explicitly left unresolved;
  pending unresolved items block confirmation. No automatic canonical choice
  or silent drop.
- JD priority and CV polarity are preserved as distinct fields.
- Confirm produces an immutable snapshot; repeated confirm is idempotent;
  later edits create a new draft and leave prior confirmed data unchanged.
- DB constraints protect concurrent confirm/edit and direct SQL update paths.
- A direct confirmed-row delete is blocked for an active profile scope; version
  and child cleanup is permitted only while the owner scope is `deleting`.
  This tests the DB guard, not a profile-deletion workflow.
- Tests use synthetic fixtures and disposable PostgreSQL only. No CV/JD
  private text is added to fixtures or logs.

## Remaining implementation decisions

- Choose precise DDL and trigger functions during the plan, following these
  invariants. HTTP routes and request/response schemas remain deferred to UI
  integration.
- The internal caller supplies current candidate/index pins; no new catalog or
  implicit “latest” selection is introduced.
- Decide whether draft creation and extraction run synchronously or use the
  existing job model; prefer synchronous service composition for the current
  bounded extraction path unless existing API limits require a job.
