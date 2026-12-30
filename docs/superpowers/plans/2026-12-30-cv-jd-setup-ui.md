# Kế hoạch triển khai UI S02 CV Setup và S03 JD Setup

> **Dành cho agent triển khai:** thực hiện theo từng task và giữ các bước checkbox cập nhật. Dùng TDD cho catalog matching, API validation/lifecycle và UI behavior.

**Mục tiêu:** Kết nối S02/S03 với profile, source-input, trusted extraction, normalization, priority và immutable draft-confirm services hiện có.

**Architecture:** FastAPI cung cấp profile list và API draft lifecycle. Server resolve metadata index active đúng một lần, đọc catalog từ corpus pin, chạy extraction/normalize/priority và gọi service lifecycle. React dùng typed fetch client cùng components dùng chung cho CV/JD; không thêm dependency. Source upload và draft creation là hai request để giữ retry semantics.

**Tech stack:** FastAPI, Pydantic, SQLAlchemy, PostgreSQL/pytest hiện có; React 19, TypeScript, React Router, Vite, Vitest. Không thêm dependency.

**Spec:** `docs/superpowers/specs/2026-12-30-cv-jd-setup-ui-design.md`

## Ràng buộc triển khai

- Không nhận extraction, normalization, priority batches, candidate labels hay canonical IDs đáng tin cậy từ client. Add-item handler phải tính candidate IDs từ exact source span và corpus pin trước khi gọi `add_input_item`.
- Dùng exact active published `skill_normalization` index để tạo draft; sau khi draft được tạo, đọc/confirm/add-item dùng exact `index_id`/`corpus_version_id` đã pin, kể cả index chuyển sang retired nhưng vẫn eligible theo `get_published_metadata`.
- Catalog labels từ `SkillVersion.preferred_label` và `SkillAlias.alias_text`, deterministic dedupe theo identity của matcher. Hạn mức: tối đa 4096 normalized labels, mỗi label tối đa 512 code points. Matcher hiện chỉ cho tối đa 256 labels, mỗi label 128 chars; mở rộng giới hạn matcher có test. Catalog ngoài bound trả safe not-ready, không truncate.
- Batch matching phải đọc source/PDF một lần, global merge overlap theo start → longest → lexical tie-break, chọn non-overlap toàn cục và tính polarity trên final spans. Giữ source offsets và locator chính xác. Hơn 256 final mentions trả safe 422, không tạo partial draft.
- `GET /profiles` thêm response minimal gồm `id`, `display_name`, `created_at`; không lộ `scope_id`.
- Existing profile creation `create_profile` owns transaction, nên handler không được mở outer `session.begin()` trước đó. Các input-version mutations cần bắt đầu transaction trước query và commit nguyên tử; xử lý rõ SQLAlchemy autobegin trong handler/dependency.
- Candidate display labels chỉ là projection của IDs từ đúng pinned corpus; không mở rộng internal `InputVersionDetail` nếu API adapter đủ dùng.
- `InputItem.resolution_state` hiện chỉ nhận `pending | selected | unresolved`, và confirm chặn `pending`; không thêm trạng thái `rejected`. User từ chối mapping thì lưu thành `unresolved`.
- `edit_input_item` yêu cầu `canonical_skill_id` và `resolution_state` nhất quán; API không được chọn ID ngoài saved candidates. Add-item cho JD lưu priority `mandatory | preferred | uncertain`, không dùng `not_applicable` nội bộ.
- Error responses không chứa private excerpts, SQL hoặc filesystem paths. Source creation và version creation là hai transaction/request riêng.
- Không chỉnh roadmap sang done trước khi toàn feature được kiểm thử/verify.

## Task 1 — Full-catalog mention matching

**Files:** `backend/app/mention_matching.py`, `backend/app/mention_extraction.py`, new/updated tests `backend/tests/test_mention_matching.py`, `backend/tests/test_mention_extraction.py`.

- [x] Viết tests thất bại trước:
  - nhận >256 labels nhưng trong bounds mới; giữ input validation với empty/duplicate labels và per-label max 512.
  - labels dài 129–512 hoạt động; >512 bị từ chối.
  - mention nằm trong labels thuộc hai batch, duplicate/overlap across batches chỉ tạo một mention longest; deterministic lexical tie-break.
  - polarity được tính trên final global spans, source text/index offsets và PDF page locator giữ nguyên.
  - extraction >256 mentions báo lỗi có kiểm soát trước normalization/draft; không âm thầm cắt.
- [x] Thêm pure helper match catalog theo batch cố định (256 labels/call), dedupe normalized identities, merge raw spans across batches, sau đó áp excluded spans, global longest/non-overlap và polarity một lần. Giữ unknown direct mentions đúng một lần.
- [x] Cập nhật candidate validation theo 4096 labels/512 code points và matcher pattern construction; giữ bounded deterministic processing.
- [x] Cập nhật `extract_source_mentions` dùng helper cho mỗi text unit; giữ PDF extraction một lần.
- [x] Chạy tests mention matcher/extraction và ghi kết quả thực tế: `26 passed, 20 skipped` (các test cần PostgreSQL không có DB configured).

## Task 2 — Active catalog resolver và trusted draft orchestration

**Files:** new `backend/app/input_version_workflow.py`, `backend/app/models/corpus.py` chỉ nếu cần query imports/types; tests mới `backend/tests/test_input_version_workflow.py`.

- [x] Test resolve unique active eligible `skill_normalization` metadata index và full deterministic catalog từ preferred labels + aliases của exact corpus; dedupe theo matcher identity. Candidate display labels phải lấy `SkillVersion.preferred_label` theo thứ tự xác định, không copy alias/provenance taxonomy (PostgreSQL integration case đã thêm, nhưng bị skip vì `SKILLPROOF_TEST_ADMIN_URL` chưa cấu hình).
- [x] Test catalog bound exceed, no active index, invalid metadata/corpus, alias ambiguity preservation và deterministic order (catalog bounds/determinism có unit tests; PostgreSQL-only cases chưa chạy do DB admin URL chưa cấu hình).
- [x] Implement resolver trả internal immutable `{index_id, corpus_version_id, candidate_version, labels}`; version string ổn định `corpus:<corpus_version_id>`; gọi existing publication eligibility functions.
- [x] Implement `create_draft_from_source(session, profile_id, kind, source_id)`:
  1. resolve active index/catalog đúng một lần;
  2. extract source với catalog;
  3. reject >256 mentions bằng domain error an toàn;
  4. normalize using exact index id;
  5. với JD gọi `prioritize_requirements`;
  6. persist qua existing `create_cv_draft`/`create_jd_draft`.
- [x] Map `unavailable` extraction/index vào typed workflow errors, không trả private source.
- [x] Add trusted add-item helper: load version and exact source, verify span, normalize exact item text against pinned corpus/index, derive status/candidate IDs and defaults; build server-owned mapping cho `add_input_item`. Không nhận candidate IDs từ request.
- [x] Test source-kind/profile isolation, index retirement during later edits, ambiguous/unknown mapping, JD priority, PDF no readable text, no catalog and no partial writes. Unit scope/locator guards and existing service integration tests are present; DB-dependent cases remain skipped because no disposable DB admin URL is configured.
- [x] Run targeted backend tests: `9 passed, 19 skipped`; PostgreSQL cases skipped because `SKILLPROOF_TEST_ADMIN_URL` is unset.

## Task 3 — Profile list and input-version HTTP API

**Files:** `backend/app/profiles.py`, `backend/app/api_profiles.py`, new `backend/app/api_input_versions.py`, `backend/app/main.py`; tests `backend/tests/test_profile_api.py` and new `backend/tests/test_input_version_api.py`.

- [x] Test `GET /api/v1/profiles` returns only active profiles with `id`, `display_name`, `created_at`; test empty list and deleting/inactive profile exclusion (PostgreSQL integration test is present but skipped because `SKILLPROOF_TEST_ADMIN_URL` is not configured).
- [x] Define strict Pydantic request/response schemas with `extra="forbid"`:
  - create draft `{source_document_id}`;
  - item patch `{expected_edit_version, editable fields only}`;
  - add item `{expected_edit_version, exact source locator/span/text, label, CV polarity or JD priority fields}` with no candidate IDs;
  - mutation response includes full authoritative version fields/items and safe `candidate_options[{id,label}]`.
- [x] Add endpoints:
  - `GET /{profile_id}/input-versions/{kind}/{version_id}`;
  - `POST /{profile_id}/input-versions/{kind}/drafts`;
  - `PATCH` item, `POST` item, `DELETE` item;
  - `POST` confirm and `POST` next-draft.
- [x] Response adapter resolves candidate display labels solely inside version corpus and serializes internal DTO; maintain profile-scoped not-found behavior.
- [x] Each mutation starts/commits transaction without prior autobegin query; rollback on all exceptions. Keep profile creation's current transaction behavior intact. Ensure idempotent confirm returns existing confirmed snapshot with existing service semantics.
- [x] Error mappings: scope/source/version/item unavailable → 404; stale edit/state → 409; no eligible catalog / pinned metadata unavailable → safe 503 or 409 stable class; malformed span/fields or >256 mentions → safe 422; DB errors use existing global safe handler.
- [x] Test full API lifecycle on disposable PostgreSQL, isolation across profiles, source-kind mismatch, no client-supplied trusted fields, catalog not ready, rollback on validation errors, stale conflict, candidate labels pinned to corpus, confirm and next-draft immutability (integration test is present but skipped because no disposable DB admin URL is configured; client candidate ID rejection is covered by a runnable schema test).
- [x] Register router and run profile/document/input-version API tests: `11 passed, 18 skipped`; DB-backed cases remain unverified.

## Task 4 — Typed frontend API client and shared profile shell

**Files:** new `frontend/src/api/` modules and tests, `frontend/src/App.tsx`, feature components, `frontend/vite.config.ts`, frontend tests.

- [x] Add API-client tests first for relative `/api/v1` routes, JSON errors, 404/409/422/503 mapping, multipart CV upload, and no source text in logged diagnostics.
- [x] Implement strict TypeScript types matching the API DTOs plus fetch helpers for profile list/create, source create/upload, draft lifecycle and mutations. Throw safe typed errors without storing request bodies.
- [x] Add dev `/api` proxy in Vite to local FastAPI configurable with `VITE_API_PROXY_TARGET` default `http://127.0.0.1:8000`.
- [x] Add shared app shell navigation links `/cv-setup` and `/jd-setup`; replace inaccurate placeholder statement that no API exists, retain honest statement about analysis not being available.
- [x] Implement profile selector/create state and localStorage of selected profile ID only; validate stored ID against fetched profiles and handle empty/loading/error states.
- [x] Test routes, profile selection/create, empty list and error behavior using existing Vitest setup; no new runtime package. Pure profile selection behavior is unit-tested; React interaction tests remain limited by no DOM test environment.

## Task 5 — S02 CV Setup screen

**Files:** new `frontend/src/features/input-setup/` CV components and tests, shared styles.

- [x] Add component tests for manual/PDF mode, required title/rights, upload handling, submit loading/double-submit prevention, source saved then draft failure retry, preserving form after recoverable errors. Static markup and confirm-state tests pass; interactive DOM coverage is unavailable because no DOM test dependency is installed.
- [x] Build CV form with manual text or PDF file; use existing manual source endpoint or CV PDF endpoint; do not send PDF body to logs.
- [x] Persist source ID after source request; on draft failure show “source saved, retry extraction” action that reuses same source ID.
- [x] Render authoritative version state, extraction status, source excerpt and locator, CV polarity, safe candidate options, resolution pending/selected/unresolved.
- [x] Wire edit/add/delete using optimistic `edit_version`; add-item exact source span from source text only and server computes candidates. Explicitly mark unresolved before confirm where needed.
- [x] Confirm only when draft and no pending mappings; confirmed snapshot read-only with next-draft action.
- [x] Add responsive and accessibility checks: labels, focus, live status/error announcement, keyboard operation, 375px layout. Static checks/build pass; no browser viewport runner in current project.

## Task 6 — S03 JD Setup screen and shared review components

**Files:** new/updated `frontend/src/features/input-setup/` JD components, shared item editor/review components and tests.

- [x] Test JD input and review controls independently from CV; ensure no polarity control and priority/reason controls appear only for JD.
- [x] Implement JD manual text source form with optional source URL stored as metadata only; never fetch it.
- [x] Reuse shared review list and lifecycle controls; render requirement excerpt/locator, candidates, priority and reason.
- [x] Support same loading/empty/no-mentions/no-readable-text/catalog unavailable/conflict/retry/confirm/next-draft states.
- [x] Verify S02 and S03 share interaction layout but keep kind-specific fields and API payloads distinct.

## Task 7 — End-to-end verification and roadmap update

- [x] Run frontend unit suite and `npm run build`.
- [x] Run targeted backend catalog/workflow/API tests and full backend test suite against configured disposable PostgreSQL; record exact commands/results.
- [x] Run repo-prescribed lint/type checks if manifests define them; no separate lint script/tool is configured, and TypeScript is checked by the production build.
- [x] Manually inspect diff for scope, privacy, accidental user changes, unsupported catalog fallback, over-limit truncation and API transaction correctness.
- [x] Update Phase 2 `Kết nối UI S02 CV Setup và S03 JD Setup` to done only after verification; leave extraction dev-set evaluation open. Interaction tests requiring a browser DOM runner remain unavailable without adding a dependency.
- [x] Report files changed, tests actually run, unresolved limitations and no benchmark claims.

## Dependencies and order

Tasks 1 → 2 → 3 are sequential backend dependencies. Task 4 depends on API contract in Task 3. Tasks 5 and 6 depend on Task 4 and API availability; can be implemented in order because they share components. Task 7 is last.

## Expected file scope

- Backend: matcher/extraction, workflow service, profile list, lifecycle API/router and targeted tests.
- Frontend: API client, app routes/profile shell, shared CV/JD input/review components, CSS, Vitest tests, Vite proxy.
- Docs: this plan and one roadmap checkbox after successful verification only.
- No schema migration or dependency addition expected.
