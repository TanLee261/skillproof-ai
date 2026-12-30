# Profile API và Job API đọc trạng thái — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tạo/đọc profile local và đọc job theo scope profile mà không mở endpoint enqueue khi chưa có worker.

**Architecture:** FastAPI router mỏng, service truy vấn/ghi SQLAlchemy theo owner scope; `Session` được cung cấp qua dependency để integration test override bằng database tạm. Schema foundation và job queue service đã có, không thêm migration.

**Tech Stack:** Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2, PostgreSQL 17/pgvector, pytest + TestClient.

**Spec:** [Profile API và Job API đọc trạng thái](../specs/2026-12-27-profile-job-api-design.md) (đã duyệt); kế thừa bất biến scope từ [Database & Knowledge Base Design](../specs/database-knowledge-base-design.md) §3, §5.1–5.2, §5.15.

## Global Constraints

- `POST /api/v1/profiles` trả 201, hai GET trả 200; không tạo endpoint `202`/worker, không auto-migrate DB ứng dụng, không thêm dependency.
- Client không được cung cấp `scope_id`/`storage_prefix`; UUID không phải auth, chỉ phục vụ localhost theo Compose hiện tại; query job luôn kiểm scope profile active từ DB.
- DB lỗi trả 503 chung, rollback/close session; không lộ DSN, lease, fingerprint, raw parameters hoặc result_ref.
- Integration test chỉ dùng database PostgreSQL tạm. Không tự commit/push; repository hiện chưa có commit và chứa nhiều file chưa theo dõi.

## File map

- `backend/app/profiles.py`: service tạo và đọc profile, scope filter.
- `backend/app/api_profiles.py`: models/request, response và Profile routes.
- `backend/app/api_jobs.py`: Job response allowlist và scoped GET route.
- `backend/app/api_dependencies.py`: tạo Session lazy, đóng session/rollback khi lỗi, 503 an toàn; để TestClient override.
- `backend/app/main.py`: đăng ký routers và DB exception handler chung.
- `backend/tests/test_profile_api.py`, `backend/tests/test_job_api.py`: HTTP + DB integration trên fixture migrated từ `test_db_schema.py`.
- `docs/project_plan.md`, `backend/README.md`: cập nhật đúng phạm vi sau verification.

## Review Focus

1. UUID job hợp lệ nhưng thuộc profile khác → cùng 404 như job không tồn tại (Task 2).
2. Profile đang `deleting` nhưng job còn trong DB → không lộ dữ liệu qua GET (Task 2).
3. Ghi profile thất bại sau khi tạo scope → cả hai row rollback (Task 1).
4. DB unavailable/thiếu config → 503 không kèm traceback/credentials (Task 1–2).
5. `result_ref`, `lease_token`, `parameters` chứa private data → response không có các trường này (Task 2).

## Task 1 — Profile API, session dependency

**Interfaces:** Produces `create_profile(session: Session, display_name: str) -> Profile` và `get_active_profile(session: Session, profile_id: UUID) -> Profile | None` trong `app.profiles`; `get_session() -> Iterator[Session]` trong `app.api_dependencies`. Task 2 dùng `get_active_profile` và `get_session`.

- [x] Viết `backend/tests/test_profile_api.py`: TestClient override `get_session` bằng DB `migrated`, POST 201 tạo profile+scope trong cùng transaction, tên trùng được phép, GET active 200; body trắng/dài >120/extra field trả 422 và không tạo scope; GET deleting/missing trả 404; inject lỗi lúc lưu Profile để thấy rollback scope. Ca giả lập DB unavailable/thiếu config trả 503, response không chứa DSN/secret. Integration assertions chưa chạy được do Docker.
- [x] Chạy RED không cần DB cho route đầu tiên (`test_create_profile_route_is_registered`): fail vì `/api/v1/profiles` vắng mặt; các lần thử toàn file trước đó không tính RED vì PostgreSQL fixture timeout.
- [x] Thêm `app/profiles.py` và `app/api_profiles.py` theo signatures ở trên; Pydantic v2 trim tên, yêu cầu 1–120 ký tự sau trim, `extra='forbid'`. POST sinh UUID v4 cho scope và prefix `scopes/<uuid>/`, flush scope+profile rồi commit; không thêm email/auth/CV. GET chỉ join scope `kind='profile' AND state='active'`. GET collection trả 404 rõ ràng để giữ hành vi test cũ (không liệt kê).
- [x] Thêm `app/api_dependencies.py`: lazy `database_engine`/`sessions`, Session context manager đóng/rollback đúng; dependency chuyển lỗi cấu hình DB thiếu thành 503, `app/main.py` include router và handler trả `503 {"detail":"Database unavailable"}` cho lỗi SQLAlchemy, không lộ exception text. Không tạo engine lúc import `app.main` để test metadata vẫn chạy nếu thiếu env. **Chưa xác minh rollback trên PostgreSQL**.
- [x] Chạy lại test Task 1 và suite backend; GET collection vẫn 404. Review phát hiện POST có thể đọc lại sau commit và thất bại dù profile đã lưu; ca inject lỗi SELECT hậu commit đã RED (Pydantic ValidationError) → GREEN sau khi giữ response data trước commit. Backend 51 passed, exit 0; truy vấn `pg_database` sau test không còn `skillproof_test_%`. Task 2 chưa bắt đầu.

## Task 2 — Job status đọc theo profile

**Interfaces:** Consumes `get_active_profile(session, profile_id)` và `get_session` từ Task 1; produces `GET /api/v1/profiles/{profile_id}/jobs/{job_id}`. Chỉ job có `Job.scope_id == Profile.scope_id` mới đọc được, không lấy scope từ HTTP input.

- [x] Viết `backend/tests/test_job_api.py` với hai profile và job service `enqueue`: GET đúng owner 200, các trạng thái, sai owner/KB/missing/deleting cùng 404; response chỉ 12 field, DB lỗi 503. Bổ sung ca deletion commit ngay trước SELECT job theo review.
- [x] Chạy `.venv/bin/python -m pytest tests/test_job_api.py -q` với PostgreSQL tạm: RED 5 test vì route chưa tồn tại; test race riêng RED 200 thay vì 404.
- [x] Tạo `backend/app/api_jobs.py`, đăng ký router trong `app/main.py`, truy vấn `get_profile_job` chọn chỉ các cột public. Theo review, join Job–Profile–Scope trong **một** SELECT để kiểm active scope và owner cùng snapshot, thay vì gọi `get_active_profile` rồi SELECT job riêng.
- [x] Chạy Task 2 tests và toàn backend từ `backend/`: 6 passed và 57 passed (`.venv/bin/python -m pytest -q --tb=line`, exit 0); truy vấn độc lập `pg_database` không thấy `skillproof_test_%`. Rà scope/response với spec, cập nhật `backend/README.md` và tiến độ Phase 1 trong `docs/project_plan.md`; mục worker/202 vẫn mở.

## Handoff

Chưa triển khai cho đến khi chủ dự án duyệt plan này. Execution: triển khai inline với TDD; review toàn bộ thay đổi, verification trên PostgreSQL test. Không dùng script task-start/task-done cần commit gốc vì repository chưa có commit, không tự tạo commit thay chủ dự án.
