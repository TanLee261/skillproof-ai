# Database & Knowledge Base — Implementation Plan

> **For agentic workers:** Dùng `executing-plans` hoặc `subagent-driven-development` sau khi kế hoạch được duyệt. Theo dõi bằng các ô bên dưới.

**Goal:** Triển khai nền PostgreSQL Phase 1 để import một corpus pilot, publish metadata index và chứng minh worker không thể publish bằng lease cũ.

**Architecture:** SQLAlchemy ánh xạ dữ liệu, Alembic quản lý schema. PostgreSQL bảo vệ khóa, scope và snapshot; service kiểm điều kiện nghiệp vụ trong cùng transaction trước khi commit.

**Tech Stack:** PostgreSQL 17 + pgvector, Python, SQLAlchemy, Alembic, pytest.

**Spec:** [Database & Knowledge Base Design](../specs/database-knowledge-base-design.md), đã duyệt. **Đã được yêu cầu triển khai:** Task 1–5; Task 5 đã xác minh.

## Global Constraints

- Chỉ tạo 15 bảng nghiệp vụ §5 (không tính `alembic_version`); 18 bảng còn lại theo phase sở hữu.
- Dùng DB test riêng, local ARM64; không chạy migration thử trên DB người dùng. Chỉ dùng pilot local; ingest ESCO/O*NET thật phụ thuộc D4.
- Phase 1 publish `metadata`. BM25/embedding, private filesystem gateway và hard deletion có file sẽ được kiểm khi có storage/ingestion thật. Profile/Job HTTP API cần contract riêng (D9); kế hoạch này cung cấp service cho API.

## Review Focus

1. Hai FK đơn hợp lệ nhưng tổ hợp sai owner/corpus → DB từ chối (task 1).
2. Hai nguồn dùng cùng alias không đồng nghĩa hai skill → giữ provenance, dedup sau lọc quyền (task 2).
3. Hết lượt đúng lúc heartbeat đến → không hồi sinh job (task 3).
4. Hai publisher cùng kỳ vọng active cũ → tối đa một commit thành công (task 4).
5. Restore thiếu metadata hoặc pin nhầm release → kiểm bằng truy vấn lookup sau restore (task 5).

## Task 1 — Ánh xạ và migration nền

- [x] Tạo `backend/tests/test_db_schema.py`: trên DB trống, `upgrade head` phải tạo đúng tập 15 tên §5, một head; insert membership sai scope/corpus phải lỗi FK. Chạy từ `backend/`: `python -m pytest tests/test_db_schema.py -q`; xác nhận fail trước triển khai.
- [x] Cập nhật `backend/requirements.txt`; tạo `backend/app/db.py` (engine/session), `backend/app/models/{scope,corpus,index,job}.py`, `backend/alembic.ini`, `backend/migrations/env.py` và revision `backend/migrations/versions/0001_foundation.py`. Khai báo PK, composite FK, partial unique, CHECK, index theo §5–6 và guard OLD/NEW theo §7. Guard phải áp dụng cả với SQL trực tiếp.
- [x] Chạy lại test; thử UPDATE chuyển child khỏi sealed parent và DELETE trực tiếp, cả hai phải bị từ chối. Đối chiếu metadata ORM với schema sau upgrade.

## Task 2 — Import và seal corpus pilot

- [x] Tạo `backend/tests/test_corpus.py`; chạy `python -m pytest tests/test_corpus.py -q` từ `backend/` và xác nhận fail. Fixture: hai nguồn cho một alias, hai skill chung label, tiếng Việt NFC/NFD, `C++` khác `C`, một external ID ánh xạ hai skill trong cùng release.
- [x] Tạo `backend/app/corpus.py`: `import_pilot(session, manifest_path, knowledge_path) -> UUID` và `seal_corpus(session, corpus_id) -> None`. Đọc pilot hiện có; giữ locator từng nguồn; validate mapping, rights, graph và normalization theo §5, §7 và §8.7. Chỉ seal dưới parent lock sau khi xác minh toàn bộ nội dung đang seal.
- [x] Chạy lại test: mapping conflict chặn seal, ambiguous lookup giữ đủ ứng viên, block một nguồn không làm lộ merged definition. Dùng hai connection thử insert alias trong khi seal: hoặc row đã được validate, hoặc insert thất bại.

## Task 3 — Job idempotent và lease recovery

- [x] Tạo `backend/tests/test_jobs.py`; chạy `python -m pytest tests/test_jobs.py -q` từ `backend/`, xác nhận fail. Hai client enqueue cùng fingerprint phải nhận cùng ID, khác fingerprint phải conflict.
- [x] Tạo `backend/app/jobs.py`: `enqueue(session, scope_id, kind, key, fingerprint) -> UUID`, `claim(session) -> tuple[UUID, UUID] | None` (job, token), `heartbeat(session, job_id, token) -> bool`, `recover_expired(session) -> int`. Dùng transaction/clock/lock order §8.5; lỗi terminal xóa lease, ghi `finished_at`.
- [x] Chạy lại test với hai connection, barrier và deadline điều khiển trong fixture: token A không gia hạn sau expiry; sau claim B chỉ B được ghi; attempt cuối chuyển failed, không claim lại; scope deleting không nhận job nghiệp vụ mới. `lock_active_attempt` là guard scope→job cho transaction writer của Task 4; Task 3 chưa publish kết quả. Toàn bộ suite PostgreSQL chạy và teardown hoàn tất sau khi service `db` hoạt động lại.

## Task 4 — Publish metadata nguyên tử

- [x] Tạo `backend/tests/test_metadata_publication.py`; chạy `python -m pytest tests/test_metadata_publication.py -q` từ `backend/`, xác nhận fail. Chuẩn bị corpus đã seal, hai candidate và một active; thiếu một corpus source phải chặn validation.
- [x] Tạo `backend/app/indexes.py`: `publish_metadata(session, candidate_id, expected_active_id, job_id, token) -> None`. Dùng cùng scope/job locks với task 3; validate membership, rights, expected active; retire, activate và hoàn tất job trong một transaction (§7.3, §8.5). Có thêm `stage_metadata` cấp version_no dưới scope lock.
- [x] Chạy lại test: lỗi sau retire giữ active cũ; publisher thua không overwrite; lease hết hạn không publish; reader pin bản cũ vẫn đọc đúng release. Ca người gọi bắt lỗi publish rồi commit được xác nhận RED trước khi sửa và GREEN sau khi thêm savepoint; toàn bộ backend 37 tests pass với teardown PostgreSQL.

## Task 5 — Diễn tập migration và recovery

- [x] Tạo `backend/tests/test_foundation_recovery.py` dùng hai DB test riêng; DB đích trống bị phát hiện chưa restore. Kiểm thử RED trước bước restore, GREEN sau khi dùng pg_dump/pg_restore 17 trong container.
- [x] Upgrade DB trắng, import pilot, publish metadata, backup và restore sang DB thứ hai. So sánh Alembic head, active ID, fingerprint, source membership và lookup theo corpus đã pin. Không giả lập revision sản phẩm cũ chưa tồn tại; từ revision kế tiếp thêm ca upgrade có dữ liệu và resume backfill theo §8.9.
- [x] Chạy toàn bộ `python -m pytest -q` từ `backend/`. Review Task 5 với §5–9; sau review bổ sung so sánh dữ liệu 15 bảng và constraint/index/trigger, thử thiếu mapping và mất partial unique index trên DB restore tạm. Lần cuối 38 passed, exit 0, teardown sạch (không còn `skillproof_test_%`). Đây là test schema/service và backup/restore metadata, **chưa có API, hybrid, private storage hoặc backfill revision kế tiếp**.
