# Profile Deletion Contract Design

## Intent

Xác định contract xóa dữ liệu CV/JD riêng tư theo từng profile, bảo đảm không
còn nội dung nguồn hoặc dữ liệu dẫn xuất có thể truy ngược sau khi xóa thành
công.

## Goals

- Xóa file CV/JD nguồn, snapshot, text extraction, skill annotations,
  embeddings, temporary files, cache và job artifacts liên quan đến profile.
- Chặn job đang chạy hoặc job mới ghi thêm dữ liệu cho profile đang xóa.
- Hỗ trợ retry an toàn và không lỗi khi gọi xóa lặp lại.
- Trả trạng thái rõ ràng: `requested`, `processing`, `completed`, `partial`,
  `failed`.
- Giữ audit tối thiểu: profile ID, request ID, thời gian, trạng thái và lỗi
  kỹ thuật; không giữ nội dung CV/JD, skill text, URL riêng tư hoặc checksum
  sau khi xóa.

## Non-goals

- Chưa triển khai API/UI xóa trong task này.
- Không xóa taxonomy, dữ liệu public đã được phê duyệt hoặc corpus không thuộc
  profile.
- Không cam kết xóa dữ liệu ngoài phạm vi local application storage mà hệ thống
  không kiểm soát.

## Contract

### Request

```json
{
  "profile_id": "profile-id",
  "request_id": "uuid",
  "requested_at": "ISO-8601 timestamp",
  "reason": "owner_request"
}
```

`request_id` là idempotency key. Cùng `profile_id` và `request_id` không được
tạo hai lần xóa.

### Lifecycle

1. `requested`: ghi nhận yêu cầu, chặn ingestion/job mới.
2. `processing`: khóa profile, hủy hoặc đánh dấu các job chưa hoàn tất.
3. Xóa theo thứ tự: job/cache/temp → derived text/annotations/embeddings →
   snapshots → source files. CV/JD `*_versions` và `cv_skills` /
   `jd_requirements` là profile-scoped snapshots and children, respectively;
   delete them before their source rows. The version tables permit confirmed
   snapshot cleanup only after the owning profile scope has entered `deleting`.
4. Quét residual theo profile ID/path/token nội bộ.
5. `completed` nếu mọi artifact đã biến mất; `partial` nếu còn artifact phải
   retry; `failed` nếu không thể tiếp tục và có lỗi được ghi audit.

Job đang chạy không được tiếp tục commit output sau khi profile chuyển sang
`processing`; worker phải kiểm tra trạng thái trước mỗi write/commit.

### Response

```json
{
  "profile_id": "profile-id",
  "request_id": "uuid",
  "status": "completed",
  "deleted_scopes": ["source", "derived", "jobs", "cache"],
  "residual_count": 0,
  "completed_at": "ISO-8601 timestamp"
}
```

`partial` hoặc `failed` phải trả `errors` dạng mã lỗi và đường dẫn kỹ thuật
đã được redaction; không trả nội dung riêng tư.

## Constraints and safeguards

- Xóa local-first, không gửi dữ liệu ra cloud.
- Không ghi nội dung CV/JD vào log, exception response hoặc audit.
- Dữ liệu held-out/dev vẫn tuân theo xóa theo profile; không dùng split để bỏ
  qua yêu cầu xóa.
- Xóa thành công phải có residual scan và test không phục hồi từ manifest,
  cache, job payload hoặc vector store.

## Acceptance evidence

- Contract schema và lifecycle được kiểm tra bằng test.
- Idempotency, job race, partial failure/ retry và residual scan có test.
- `docs/project_plan.md` chỉ đánh dấu task khi các kiểm tra trên đạt.
