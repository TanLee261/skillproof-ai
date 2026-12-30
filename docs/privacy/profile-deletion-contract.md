# Profile Deletion Contract

## Scope

This contract defines profile-scoped deletion policy for private CV/JD data.
It is a policy/test contract only: the current in-memory registry does not
delete files, database rows, vectors, caches, or jobs.

## Request

```json
{
  "profile_id": "profile-id",
  "request_id": "uuid",
  "requested_at": "ISO-8601 timestamp",
  "reason": "owner_request"
}
```

`request_id` is the idempotency key. Repeating a request with the same key and
profile returns the existing lifecycle result. Reusing the key for another
profile is rejected.

## Lifecycle and job race

The states are `requested`, `processing`, `completed`, `partial`, and `failed`.
The profile becomes non-writable as soon as the state is `requested`. In a
future worker integration, writes must check this gate before commit; a worker
that observes deletion in progress must not publish output.

`begin()` transitions a request to `processing`. A zero-residual scan with no
errors can become `completed`. Any residual or error results in `partial`,
which remains non-writable and may be retried. An unknown request or invalid
transition is rejected. `retry()` explicitly transitions `partial` to
`processing`; the caller must rerun deletion and residual scanning before
calling `complete()`. `fail()` records a terminal `failed` state and keeps the
profile non-writable.

## Deletion scopes and order

The policy order is:

1. `jobs`
2. `cache`
3. `derived` (extracted text, annotations, embeddings)
4. `snapshots`
5. `source` (uploaded CV/JD files)

`scan_residual()` is an illustrative policy helper: it only reports supplied
artifact strings containing the literal profile ID. Its output is redacted,
but it cannot prove complete coverage of paths, aliases, indirect references,
or storage not supplied to it. It does not access or delete storage itself;
the helper is not evidence that real stores have been fully scanned.

## Response and audit

A future API response should include profile/request IDs, lifecycle status,
deleted scopes, residual count, generic error codes and completion time. It
must not contain CV/JD text, skill text, raw private paths, private URLs or
content checksums. The current in-memory registry replaces arbitrary exception
messages with the fixed code `deletion step failed`.

Audit may retain request ID, profile ID, timestamps, status and redacted
technical error codes only. No source or derived content is retained in the
audit trail.

## Retry and limitations

The request ID makes duplicate requests idempotent. A `partial` request can be
transitioned through `retry()` and remains blocked from writes. The registry
cannot verify that a caller actually reran deletion or scanned every store
before reporting completion. The current in-memory implementation does not
persist state across restarts and does not perform deletion; durable storage,
transactions, cancellation and residual scanning against real stores must be
implemented and tested when profile upload/ingestion is added.
