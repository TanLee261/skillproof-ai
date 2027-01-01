# Job ingest repository, retry và trạng thái Partial

**Trạng thái:** Bản nháp, chờ chủ dự án duyệt. Phạm vi Phase 3, kết nối
repository snapshot/secret review với job processing hiện có.

## Mục đích và ranh giới

Repository là dữ liệu tùy chọn. Nếu người dùng bỏ qua repository, luồng hồ sơ
vẫn tiếp tục và không tạo job. Nếu người dùng chọn repository, thao tác đọc,
kiểm checksum, AST, lưu snapshot và secret review chạy ở worker local thay vì
giữ HTTP request.

Feature này tạo job `repo_ingest` thuộc profile scope, có idempotency,
lease/heartbeat, retry bounded và trạng thái terminal `succeeded`, `partial`
hoặc `failed`. `partial` phải giữ các file/chunk hợp lệ để người dùng review
và tiếp tục; không được hiểu là toàn repository đã được phân tích.

Không triển khai embedding, BM25/hybrid index, skill gap, cloud upload,
repository clone/network fetch, authentication đa người dùng hoặc frontend
workflow mới. Input repository vẫn phải là snapshot local đã pin và không
được thực thi.

## Hiện trạng liên quan

- `jobs.py` đã có enqueue/claim/lease/heartbeat/recovery nhưng chưa đăng ký
  handler `repo_ingest`; worker hiện chỉ xử lý `metadata_index`.
- `persist_repo_snapshot` lưu file hợp lệ và tạo snapshot `complete` hoặc
  `partial`, nhưng được gọi đồng bộ.
- `review_repo_secrets` và `get_indexable_repo_chunks` đã là cổng fail-closed;
  detector/policy lỗi không được biến thành review sạch.
- `GET /api/v1/profiles/{profile_id}/jobs/{job_id}` đã đọc trạng thái job profile
  theo scope và không lộ lease/private parameters.

## Hành vi được chọn

### Tạo job

Service/API nhận:

- `profile_id` từ path hoặc service boundary, không tin scope ID từ client;
- repository metadata đã pin: repository name, commit SHA, inventory SHA, license
  metadata nếu có;
- `project_root` local do caller cung cấp; worker không clone hoặc truy cập mạng;
- `usage_policy`, `rights_basis`, idempotency key.

Job lưu request fingerprint và parameters cần cho worker, nhưng không lưu raw
source, secret, stdout/stderr hoặc report detector. `project_root` chỉ là đường
dẫn local phục vụ worker; không đưa vào response public và error message.
Idempotency cùng scope/kind/key cùng fingerprint trả cùng job; key khác payload
trả `409`/service conflict. Scope deleting hoặc không active từ chối job mới.

### Worker pipeline

Một attempt:

1. claim job và commit lease trước I/O;
2. heartbeat độc lập;
3. gọi `persist_repo_snapshot` với session riêng, dùng bytes local đã verify;
4. gọi `review_repo_secrets` cho snapshot đó;
5. kiểm tra lease bằng `lock_active_attempt`, rồi publish `result_ref` gồm
   snapshot ID, review ID, snapshot state, file/chunk counts và issue count;
6. terminal state:
   - `succeeded`: snapshot complete, secret review thành công;
   - `partial`: snapshot partial nhưng review thành công cho toàn bộ file đã lưu;
     result vẫn có review ID và người dùng có thể lấy accepted chunks;
   - `failed`: không tạo được snapshot/review an toàn, detector/policy mismatch,
     quyền sai, input tampered, lease mất hoặc lỗi không thể retry.

Snapshot `partial` giữ issue code an toàn, không giữ exception/raw path ngoài
locator đã được phép. File lỗi không được tạo chunk; file hợp lệ không bị xóa
chỉ vì file khác lỗi. Nếu secret review lỗi, job không được trả `partial` với
review thiếu; retry hoặc `failed` sau khi hết attempts.

### Retry và recovery

- Lease hết hạn được `recover_expired` requeue với backoff hiện có và giới hạn
  `max_attempts`.
- Lỗi retryable trong attempt phải requeue cùng job, xóa lease và ghi
  `error_code` an toàn; không tạo job/snapshot mới nếu snapshot cùng
  repository/commit/inventory đã tồn tại.
- Lỗi permanent kết thúc `failed` ngay hoặc sau khi retry budget đã hết.
- Worker retry phải tái kiểm quyền, input digest và review ID; không dùng kết quả
  của policy cũ hoặc session ORM cache.
- Nếu attempt chết sau khi snapshot/review đã commit nhưng trước publish,
  attempt sau phải nhận diện kết quả idempotent và chỉ publish lại cùng IDs.
- Stale worker không được publish nhờ `lock_active_attempt`; không ghi đè kết quả
  của attempt mới.

## Trạng thái và API

`Job.state` dùng các giá trị hiện có: `queued`, `running`, `succeeded`,
`partial`, `failed`, `cancelled`. `progress_percent` phản ánh bước tổng quát,
không phải số phần trăm source chưa kiểm tra chính xác:

- queued 0
- snapshot/review đang chạy: 10–90
- terminal succeeded/partial: 100
- failed/cancelled: giá trị cuối cùng, không được giả là thành công

Endpoint tạo job trả `202`, `job_id`, status URL và `Retry-After`; endpoint
polling trả `partial` cùng `snapshot_id`, `review_id`, issue count và error
code an toàn nếu có. Không trả path local, raw issue detail, secret, token,
parameters hoặc report. Job profile chỉ đọc được trong profile active đúng scope.

## Tính bất biến và quyền

- Job, snapshot, source, chunk, review và decision phải cùng profile scope.
- Snapshot/review IDs trong `result_ref` được kiểm tra composite scope trước khi
  trả hoặc dùng cho index.
- `partial` không tự nâng thành `complete`; retry cùng input chỉ tái sử dụng
  snapshot bất biến.
- Không tạo review thành công nếu thiếu quyết định cho bất kỳ chunk nào đã lưu.
- User có thể tiếp tục bằng cách dùng review gate; feature không tự index dữ liệu.

## Kiểm thử nghiệm thu

- Enqueue cùng key/request idempotent; khác fingerprint bị từ chối.
- Worker xử lý snapshot complete thành `succeeded`, snapshot partial thành
  `partial`, giữ file/chunk hợp lệ và issue code.
- Một file lỗi không làm mất file khác; source tampered, quyền sai hoặc secret
  detector lỗi không cấp dữ liệu.
- Lease timeout requeue theo backoff; hết attempts thành `failed`; stale token
  không publish.
- Worker chết giữa persist/review/publish retry không nhân đôi snapshot/review
  và publish lại đúng IDs.
- Polling đúng scope trả `partial`/`failed` an toàn; profile khác hoặc deleting
  nhận `404`/từ chối.
- Không log/response raw source, secret, local path, stdout/stderr.
- Chạy detector thật, PostgreSQL disposable, migration/schema regression và
  full backend/evaluation suite.

## Quyết định triển khai

Tái sử dụng PostgreSQL job queue và worker hiện có, không thêm Redis/Celery.
Tách phần enqueue, handler pipeline và result publication; mỗi transaction
publish giữ scope/job lock đến commit. API chỉ là adapter mỏng; business logic
ở service/worker. `partial` là trạng thái sản phẩm có thể tiếp tục, không phải
fallback cho lỗi bảo mật.
