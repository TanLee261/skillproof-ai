# [x] Knowledge Metadata Index Worker Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a durable `metadata_index` enqueue, worker, and knowledge-scoped polling flow without changing synchronous CV/JD draft processing.

**Architecture:** A knowledge-scoped POST stages an immutable metadata candidate and enqueues its job atomically in PostgreSQL. A separate process from the existing backend image validates and publishes the candidate under the existing job lease/fencing protocol; the API exposes an allowlisted status/result projection.

**Tech Stack:** Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2, PostgreSQL 17/pgvector, pytest/TestClient, Docker Compose.

**Spec:** `docs/superpowers/specs/2026-12-30-knowledge-index-worker-design.md`

## Global Constraints

- Keep CV/JD draft creation synchronous and do not modify its routes or behavior.
- Use the existing PostgreSQL `jobs` queue; add no broker, database, schema/migration, or dependency.
- Run worker as a separate Compose service using the existing backend image and database.
- Reuse existing claim, heartbeat, recovery, metadata validation/publication, and fencing contracts.
- Do not expose raw `result_ref`, parameters, fingerprints, lease tokens, or database exception text.
- A status lookup must be for `metadata_index` jobs in the active knowledge scope; return indistinguishable `404` for missing, wrong-scope, or wrong-kind jobs.
- Keep DB transactions short; do not hold one open while sleeping or waiting between jobs.

## Review Focus

- Same idempotency key and same request races concurrently: one candidate and one job are created; both callers receive the same IDs.
- Same idempotency key with changed corpus, purpose, builder, or expected active index: return `409` and create no second candidate/job.
- Candidate validation or publication fails: previous active index remains active; terminal job has a stable safe error, or transient failure is recovered through bounded lease recovery.
- Lease expires or active index changes after a job is queued: stale worker cannot publish; status remains scoped and safe.
- Knowledge job status is read through the new knowledge route; a profile/unknown/non-metadata job never appears there.

---

### [x] Task 1: Add atomic metadata-job enqueue API and idempotency

**Files:**
- Create: `backend/app/knowledge_jobs.py`
- Create: `backend/app/api_knowledge_jobs.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_knowledge_job_api.py`

**Interfaces:**
- Consumes: `stage_metadata`, `metadata_request_fingerprint`, `enqueue`, existing `get_session`, `Scope`, `Job`, and disposable PostgreSQL fixtures.
- Produces: `enqueue_metadata_index(session: Session, corpus_version_id: UUID, purpose: str, builder_version: str, expected_active_index_id: UUID | None, idempotency_key: str) -> tuple[UUID, UUID]` returning `(job_id, index_version_id)`.
- Transaction boundary: the route owns one `session.begin()` transaction around this service call so candidate, job, and pinned operation parameters commit or roll back together.
- HTTP: `POST /api/v1/knowledge/metadata-index-jobs`, body fields `corpus_version_id`, `purpose`, `builder_version`, nullable `expected_active_index_id`, and `idempotency_key`; `202` body fields `job_id`, `index_version_id`, `status_url` (`/api/v1/knowledge/jobs/{job_id}`); `Location` and `Retry-After: 1` headers.

- [x] **Step 1: Write API tests for new request and atomic enqueue**
  - Assert an accepted request creates one building metadata candidate and one queued `metadata_index` job in the active knowledge scope; job pins `target_index_id`, `corpus_version_id`, request fingerprint, and expected active ID in parameters.
  - Assert invalid purpose/corpus, inactive or missing knowledge scope, and inconsistent expected active ID return safe client errors and leave no candidate/job.
- [x] **Step 2: Run the focused tests to verify the missing route fails**
  - Run: `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_knowledge_job_api.py -q`
  - Expected: FAIL because the route/service does not exist.
- [x] **Step 3: Write idempotency and concurrency tests**
  - Same key/request returns the original job and candidate with exactly one candidate row.
  - Same key with changed payload returns `409` and creates no additional candidate.
  - Two concurrent same-key requests serialize on the knowledge scope and return the same IDs.
- [x] **Step 4: Implement the service and route**
  - Acquire the active knowledge scope lock before checking the idempotency key; on a replay compare the stored candidate identity/config and expected active ID to the request before returning the original IDs.
  - For a new key, verify that `expected_active_index_id` equals the current active index ID for the requested purpose, then call `stage_metadata`, enqueue `metadata_index` using `metadata_request_fingerprint`, bind target/corpus/expected active ID, and commit candidate plus job in one transaction.
  - Map idempotency mismatch to `409`; validation errors to safe `422`/`404`; database failures remain covered by the existing safe `503` handler.
- [x] **Step 5: Run the focused enqueue tests**
  - Run: `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_knowledge_job_api.py -q`
  - Expected: all enqueue, rollback, replay, and concurrency assertions pass.

### [x] Task 2: Add knowledge-scoped polling status contract

**Files:**
- Modify: `backend/app/jobs.py`
- Modify: `backend/app/api_knowledge_jobs.py`
- Test: `backend/tests/test_knowledge_job_api.py`

**Interfaces:**
- Consumes: Task 1 route and active knowledge scope.
- Produces: `get_knowledge_job(session: Session, job_id: UUID) -> Job | None` and `GET /api/v1/knowledge/jobs/{job_id}`.
- Status response exposes public job fields plus optional `result_index_version_id`; it never serializes `result_ref` directly. Nonterminal responses include `Retry-After: 1`; terminal states are `succeeded`, `failed`, `partial`, and `cancelled`.

- [x] **Step 1: Write status route tests**
  - Assert queued/running/failed/succeeded states return the allowlisted fields; successful metadata result exposes its index version ID only.
  - Assert unknown, profile-scoped, and non-`metadata_index` IDs all return the same `404`.
  - Assert response JSON never contains `result_ref`, `parameters`, `request_sha256`, or lease fields.
- [x] **Step 2: Run the focused status tests and verify they fail**
  - Run: `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_knowledge_job_api.py -q`
  - Expected: new status tests fail before implementation.
- [x] **Step 3: Implement the status projection and route**
  - Query only a job joined to the unique active knowledge scope and filtered to `kind='metadata_index'`.
  - Project the safe result index ID from the known result shape only for succeeded jobs; do not expose raw JSON.
  - Return identical `404` for every non-matching job and add retry header only while nonterminal.
- [x] **Step 4: Run status and enqueue tests**
  - Run: `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_knowledge_job_api.py -q`
  - Expected: all focused API tests pass.

### [x] Task 3: Implement metadata worker handler and runner

**Files:**
- Create: `backend/app/worker.py`
- Modify: `backend/app/jobs.py`
- Modify: `backend/app/indexes.py`
- Test: `backend/tests/test_metadata_worker.py`
- Modify: `backend/tests/test_metadata_publication.py`

**Interfaces:**
- Consumes: Task 1/2 API and existing `claim`, `heartbeat`, `recover_expired`, `validate_metadata`, `publish_metadata`, and `lock_active_attempt`.
- Produces: `metadata_request_fingerprint(index: IndexVersion, expected_active_index_id: UUID | None) -> str`; publication verifies this full fingerprint, including the expected active ID pinned in job parameters.
- Produces: `claim(session: Session, kinds: set[str] | None = None) -> tuple[UUID, UUID] | None`, `recover_expired(session: Session, kinds: set[str] | None = None) -> int`, `fail_active_attempt(session: Session, job_id: UUID, token: UUID, error_code: str, safe_message: str) -> bool` in `app.jobs`; `process_next_job(session_factory: sessionmaker[Session], heartbeat_interval_seconds: float = 15.0) -> bool`, `run_worker(stop_event: threading.Event | None = None, poll_interval_seconds: float = 1.0) -> None`, and a module entry point `python -m app.worker`.

- [x] **Step 1: Write worker handler integration tests**
  - Enqueue a staged candidate, run one worker iteration, and assert validation, atomic activation, `succeeded`, 100% progress, cleared lease, and safe result index ID.
  - Assert invalid membership records stable safe failure without changing the current active index.
  - Assert a changed active index, expired token, or blocked source prevents publication and does not let a stale worker overwrite the active index.
  - Assert worker-scoped recovery requeues expired `metadata_index` jobs without changing an expired `profile_ingest` job.
- [x] **Step 2: Run focused worker tests to verify missing behavior**
  - Run: `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_metadata_worker.py -q`
  - Expected: FAIL because no worker handler/runner exists.
- [x] **Step 3: Implement one-job processing**
  - Add an optional kind allowlist to `claim`; `process_next_job` must request only `metadata_index` so it never consumes `profile_ingest` jobs that this worker cannot handle. Claim and commit before handling.
  - Add the same optional kind allowlist to `recover_expired`; this runner must only recover `metadata_index` jobs.
  - Read the job's pinned candidate/corpus/expected active ID, validate in a short transaction, then publish in a separate short transaction with the claimed token.
  - Extend `metadata_request_fingerprint` to include `expected_active_index_id`; make `publish_metadata` recompute and verify that exact fingerprint, and update existing publication-test job setup to pin the expected active ID before enqueue.
  - Mark deterministic non-retryable validation failures with stable safe codes under an active-attempt fence. For transient DB/process failures, rollback and let existing lease recovery apply bounded backoff; never log source text or credentials.
- [x] **Step 4: Implement the long-running loop**
  - Use the existing environment-backed session factory; recover expired jobs and claim work in short transactions; sleep only after transaction close.
  - Renew a live attempt at the configured heartbeat cadence using a separate session; stop attempting writes if heartbeat fails.
  - Stop accepting claims on shutdown and dispose the engine cleanly.
- [x] **Step 5: Run worker and existing publication tests**
  - Run: `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_metadata_worker.py backend/tests/test_metadata_publication.py backend/tests/test_jobs.py backend/tests/test_foundation_recovery.py -q`
  - Expected: all pass against disposable PostgreSQL.

### [x] Task 4: Wire the Compose worker and verify end-to-end behavior

**Files:**
- Modify: `docker-compose.yml`
- Modify: `docs/project_plan.md`
- Modify: `docs/architecture/system-architecture.md`
- Modify: `backend/README.md`
- Test: `backend/tests/test_knowledge_job_api.py`, `backend/tests/test_metadata_worker.py`

**Interfaces:**
- Consumes: `python -m app.worker`, the existing backend image, and PostgreSQL service.
- Produces: `python -m app.worker --once` processes at most one ready metadata job and exits cleanly for deterministic local smoke/tests.
- Produces: local Compose `worker` service with no published port, dependency on healthy `db`, and restart-on-failure behavior.

- [x] **Step 1: Add the Compose worker service**
  - Reuse the backend build context and database environment; set command to `python -m app.worker`; do not add dependencies or a new network-facing port.
- [x] **Step 2: Add end-to-end process-boundary/poll verification**
  - With disposable PostgreSQL, submit a metadata job, run `python -m app.worker --once` in a separate subprocess, and verify the durable job is published and observable through polling.
  - Run a second one-shot process and verify the terminal result/index is not duplicated or changed.
  - Verify no migration or application database is used by tests.
- [x] **Step 3: Run full backend verification and Compose config validation**
  - Run: `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests -q`
  - Run: `docker compose config -q`
  - Expected: all tests pass; Compose config exits 0.
- [x] **Step 4: Update the roadmap with verified scope only**
  - Mark `Xây worker, job status và polling contract` complete only if the API, worker, polling, and Compose smoke checks pass. Keep unrelated Phase 2/3 tasks unchanged.
- [x] **Step 5: Check the final diff**
  - Run: `git diff --check`
  - Verify no secrets, generated private data, or unrelated files are staged or modified.

## Handoff

Implementation was approved and completed inline with TDD on branch `feat/worker-job-polling`. All tasks in this plan are marked complete; no commit or push was made.
