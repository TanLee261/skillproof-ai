# Knowledge Metadata Index Worker — Design

## Intent

Complete the first real worker/API/polling flow without changing the synchronous
CV/JD draft workflow. Use the existing PostgreSQL `jobs` queue and metadata
publication services to validate and publish a staged knowledge metadata index.

## Approaches

1. **Selected: `metadata_index` job.** Enqueue a staged metadata candidate,
   validate and publish it in a separate Python worker process, and expose
   job status under the knowledge scope. This reuses existing queue,
   validation, publication, and fencing code and provides a real, bounded
   handler.
2. **Profile deletion job.** This is also a real profile-scoped operation, but
   it crosses private SQL/filesystem/cache deletion and requires the full
   deletion workflow. It is a larger and riskier first worker.
3. **Generic worker runner without a handler.** Rejected: it would claim work
   without completing a user-visible operation and could strand jobs.

## Goals

- Add a durable HTTP enqueue contract returning `202 Accepted` for a staged
  metadata index candidate.
- Run `metadata_index` jobs in a dedicated Compose worker process using the
  existing backend image, PostgreSQL queue, and no new broker/dependency.
- Validate and publish only the candidate bound to the claimed job, with the
  existing scope/lease fencing and atomic publication semantics.
- Provide a knowledge-scope job-status endpoint and a polling contract with
  safe terminal result information.
- Exercise idempotency, scope isolation, worker restart/recovery, safe errors,
  and a local Compose smoke flow.

## Non-goals

- Do not change CV/JD synchronous draft creation, add frontend polling UI, or
  implement profile deletion.
- Do not add Redis/Celery, a new database, a new schema/migration, a generic
  plugin framework, or an unbounded in-process FastAPI background task.
- Do not expose raw `result_ref`, parameters, fingerprints, lease tokens, or
  database errors through HTTP.
- Do not change the existing profile-scoped job-status route.

## Proposed contract

- A profile-independent knowledge route stages a metadata candidate and
  enqueues `metadata_index` in the same transaction. The request includes
  purpose, pinned corpus version, builder version, expected active index ID,
  and an idempotency key. Candidate identity/config and expected active ID
  participate in a canonical request fingerprint.
- Same scope/kind/key/fingerprint returns the original job; same key with a
  different fingerprint returns `409`. Validation or scope failures do not
  leave a queued job or partially staged candidate.
- Accepted response is `202` with `job_id`, candidate `index_version_id`,
  `status_url`, and `Retry-After: 1`. The status URL addresses the
  knowledge-scoped job route.
- The worker claims and commits a job before doing work; validates the pinned
  candidate; then publishes it with the expected active ID and claimed lease
  token. Successful publication and `succeeded` state commit atomically.
  Stale lease, changed active index, blocked source, or invalid candidate must
  never replace the active index.
- Poll status exposes only allowlisted job fields. Terminal states are
  `succeeded`, `failed`, `partial`, and `cancelled`; clients stop polling at a
  terminal state. A successful status exposes only the safe candidate/index
  ID needed to continue, never raw `result_ref`. Non-retryable failures use
  stable safe error codes/messages; transient failures use the existing
  bounded retry/recovery behavior.
- The status lookup must verify that the job belongs to an active knowledge
  scope and has kind `metadata_index`; unknown, wrong-scope, and wrong-kind
  jobs return the same `404`.

## Worker and transaction boundaries

- Run one or more worker processes through a Compose `worker` service built
  from `backend/`, dependent on healthy PostgreSQL; worker lifetime is separate
  from the API process.
- Each claim, heartbeat, recovery, validation, and publication transaction is
  short. No DB transaction stays open while the worker waits or sleeps.
- The runner uses a bounded idle wait, renews live leases while work is active,
  and runs expired-job recovery. Shutdown stops new claims and lets an active
  attempt finish only while its lease remains valid.
- No new schema is expected. Existing `jobs.target_index_id`,
  `jobs.corpus_version_id`, `jobs.request_sha256`, and `result_ref` carry the
  pinned operation identity; all writes remain behind existing fencing.

## Constraints and open implementation details

- Keep local-only deployment assumptions and current API error redaction.
- Reuse existing `enqueue`, `claim`, `heartbeat`, `recover_expired`,
  `lock_active_attempt`, `metadata_request_fingerprint`, and publication code
  where their contracts fit.
- The implementation plan must pin the exact HTTP path/body/response models,
  retryable-vs-terminal exception mapping, worker heartbeat cadence, and test
  strategy. Do not add frontend work unless the owner expands scope.
