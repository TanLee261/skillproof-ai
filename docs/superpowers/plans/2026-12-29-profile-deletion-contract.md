# Profile Deletion Contract Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Chuẩn hóa và kiểm thử contract xóa cascade dữ liệu CV/JD riêng tư theo profile.

**Architecture:** Tạo một module policy thuần Python để mô tả các scope xóa,
trạng thái lifecycle, idempotency và residual scan; chưa kết nối API hoặc
worker thật. Test contract sẽ khóa hành vi cần giữ khi tích hợp vào các phase
upload/ingestion/job sau.

**Tech Stack:** Python standard library, pytest, JSON contract.

**Spec:** `docs/superpowers/specs/2026-12-29-profile-deletion-contract-design.md`

## Global Constraints

- Xóa local-first, không gửi dữ liệu ra cloud.
- Không ghi nội dung CV/JD vào log, exception response hoặc audit.
- Job không được ghi output sau khi profile chuyển sang `processing`.
- Idempotency key là `request_id`.
- Chỉ đánh dấu roadmap sau khi test contract đạt.

## Review Focus

- Gọi lặp cùng request ID không tạo yêu cầu xóa thứ hai.
- Job đang chạy không được commit sau khi profile bị khóa.
- Partial failure phải giữ trạng thái retryable và không báo `completed`.
- Residual scan không được bỏ sót file, cache, job payload hoặc vector.
- Audit/response không được chứa nội dung riêng tư.

---

### Task 1: Xây deletion contract policy

**Files:**
- Create: `backend/app/privacy/profile_deletion.py`
- Create: `backend/tests/test_profile_deletion_contract.py`

**Interfaces:**
- `DeletionStatus`: enum gồm `requested`, `processing`, `completed`, `partial`, `failed`.
- `DeletionRequest`: dataclass gồm `profile_id`, `request_id`, `requested_at`, `reason`.
- `DeletionResult`: dataclass gồm `profile_id`, `request_id`, `status`, `deleted_scopes`, `residual_count`, `errors`.
- `DeletionRegistry.request(request: DeletionRequest) -> DeletionResult`
- `DeletionRegistry.begin(request_id: str) -> DeletionResult`
- `DeletionRegistry.complete(request_id: str, residual_count: int, errors: list[str]) -> DeletionResult`
- `DeletionRegistry.retry(request_id: str) -> DeletionResult`
- `DeletionRegistry.fail(request_id: str, errors: list[str]) -> DeletionResult`
- `DeletionRegistry.can_write(profile_id: str) -> bool`
- `redact_deletion_error(message: str, private_values: list[str]) -> str`

- [x] Viết test lifecycle hợp lệ `requested → processing → completed`.
- [x] Viết test idempotency khi lặp `request_id`.
- [x] Viết test `can_write()` trả `False` từ `requested` trở đi.
- [x] Viết test partial failure không thể chuyển thành `completed` khi còn residual/error; retry phải qua trạng thái processing.
- [x] Viết test failure terminal giữ profile non-writable.
- [x] Viết test redaction loại nội dung CV/JD, đường dẫn private và checksum khỏi lỗi/audit.
- [x] Chạy test để xác nhận RED.
- [x] Implement enum/dataclasses/registry tối thiểu, chỉ dùng memory state và không lưu source content.
- [x] Chạy test contract để xác nhận GREEN.

### Task 2: Mô tả deletion scopes và residual scan contract

**Files:**
- Modify: `backend/app/privacy/profile_deletion.py`
- Modify: `backend/tests/test_profile_deletion_contract.py`
- Create: `docs/privacy/profile-deletion-contract.md`

**Interfaces:**
- `DELETION_SCOPES`: `jobs`, `cache`, `derived`, `snapshots`, `source`.
- `Residual`: dataclass gồm `scope`, `locator`, `redacted_identifier`.
- `scan_residual(profile_id: str, artifacts: dict[str, list[str]]) -> list[Residual]`
- `deletion_order() -> tuple[str, ...]`

- [x] Viết test thứ tự xóa là jobs/cache → derived → snapshots → source.
- [x] Viết test residual scan tìm đủ artifact theo từng scope.
- [x] Viết test scan trả locator đã redact, không trả nội dung.
- [x] Implement constants và scan contract không xóa file thật.
- [x] Viết tài liệu contract request/response, lifecycle, scopes, job race, retry và audit.
- [x] Chạy test privacy contract.

### Task 3: Verification và roadmap

**Files:**
- Modify: `docs/project_plan.md`

- [x] Chạy `backend/.venv/bin/python -m pytest backend/tests/test_profile_deletion_contract.py -q`.
- [x] Kiểm tra contract không chứa CV/JD content, secret hoặc checksum thật.
- [x] Chỉ khi toàn bộ test đạt, đổi checkbox task “Xác định contract xóa hồ sơ...” thành `[x]`.
