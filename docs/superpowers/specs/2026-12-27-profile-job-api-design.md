# Profile API và Job API đọc trạng thái — thiết kế đề xuất

**Trạng thái:** Chủ dự án duyệt thiết kế ngày 2026-12-27; implementation plan cần duyệt riêng. **Phạm vi:** Mục “Xây dựng Profile API và Job API” của Phase 1, phần có thể chạy trước khi có worker.

## Mục đích và ranh giới

Cho ứng dụng local tạo hồ sơ và đọc trạng thái job đã biết ID, luôn gắn job với đúng scope của profile. Một profile không phải tài khoản đăng nhập; UUID không phải chứng thực. API chỉ phục vụ localhost như cấu hình Compose hiện tại, không công bố lên Internet. Không nhận CV/JD, tạo job `202`, chạy worker, xóa profile, liệt kê toàn bộ profile/job, hoặc thay đổi schema. Job tạo từ service trong các task đã có chỉ được đọc khi thuộc scope của profile; job KB không đi qua endpoint này. Job enqueue/polling `202` phải được thiết kế cùng handler/worker thực sự ở task riêng; không tạo hàng đợi kẹt vô hạn.

## Phương án

1. **Chọn:** `POST/GET` profile và `GET` job theo profile. Tái sử dụng ORM/session đã có; không bổ sung dependency hoặc background runner. Đánh đổi: chưa có endpoint khởi tạo job cho UI.
2. Làm luôn `202` và worker tối thiểu: hoàn chỉnh luồng nhưng mở rộng mục worker riêng, phải chốt loại job và handler.
3. Cho enqueue `202` trước khi có worker: HTTP có vẻ xong nhưng job không có đường xử lý; loại.

## Hợp đồng HTTP đề xuất

| Route | Hành vi |
|---|---|
| `POST /api/v1/profiles` | Body JSON **chỉ** `display_name` (trim, không rỗng, tối đa 120 ký tự); `201` trả `id`, `scope_id`, `display_name`, `created_at`. Tên trùng được phép. Sinh UUID v4 và `storage_prefix` phía server; scope `profile` và profile được commit cùng transaction. |
| `GET /api/v1/profiles/{profile_id}` | `200` trả cùng metadata, chỉ nếu scope là `profile` và đang `active`; thiếu/deleting: `404`. |
| `GET /api/v1/profiles/{profile_id}/jobs/{job_id}` | `200` trả `id`, `kind`, `state`, `progress_percent`, `attempt_count`, `max_attempts`, `created_at`, `updated_at`, `started_at`, `finished_at`, `error_code`, `error_message_safe`. Chỉ trả khi job thuộc **scope của profile active này**; sai owner/không tồn tại: `404` giống nhau. Không trả `lease_token`, `idempotency_key`, `request_sha256`, `parameters` hoặc `result_ref` thô. |

Body không hợp lệ/UUID sai: `422` qua Pydantic/FastAPI. Lỗi DB không trả exception/DSN/secret cho client; trả `503` chung và rollback. Không tự chạy migration hay ghi dữ liệu vào database ứng dụng khi chạy test.

## Thiết kế triển khai và kiểm chứng

- Router HTTP mỏng, service tạo/đọc profile và đọc job dùng `Session` của `app.db`; dependency session cho phép override trong `TestClient`. Query luôn lấy owner scope từ profile trong DB, không tin scope ID do client truyền. Transaction do service/request điều khiển rõ ràng; không commit profile khi scope insert/flush thất bại.
- Kiểm thử TDD trên PostgreSQL test tạm: `201` tạo đủ hai row, trùng tên; invalid input không tạo scope; lỗi lúc ghi profile rollback scope; GET profile chỉ active; GET job đúng profile với trạng thái queued/running/terminal, profile khác hoặc job KB nhận cùng `404`; response không lộ lease/fingerprint/raw parameters; test cấu hình DB lỗi trả 503 an toàn. Chạy toàn backend suite và xác nhận teardown.
- Không thay đổi API của worker, CORS, auth đa người dùng hoặc frontend. Nếu sau này cho truy cập ngoài localhost, phải chốt xác thực/quyền trước; scope filtering không thay auth.
