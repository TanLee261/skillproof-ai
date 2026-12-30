# Kế hoạch triển khai API nhập CV/JD

> **Dành cho agent triển khai:** BẮT BUỘC dùng skill `superpowers:executing-plans` để thực hiện từng task. Các bước dùng checkbox (`- [ ]`) để theo dõi.

**Mục tiêu:** Cung cấp API cục bộ để tải CV PDF lên hoặc nhập văn bản CV/JD theo hồ sơ, lưu tài liệu nguồn ở trạng thái bản nháp cùng thông tin nguồn gốc.

**Kiến trúc:** Dùng bảng `source_documents` và phạm vi hồ sơ hiện có; thêm ánh xạ ORM, dịch vụ riêng để xác thực/tính mã băm/lưu trữ và hai endpoint cho PDF/văn bản. Tệp PDF được ghi dưới vùng lưu trữ riêng theo phạm vi, văn bản lưu trong DB; không tải URL, không OCR/trích xuất.

**Công nghệ:** FastAPI, Pydantic, SQLAlchemy, PostgreSQL, hệ thống file local, pytest.

**Spec:** `docs/superpowers/specs/2026-12-30-cv-jd-input-api-design.md`

## Ràng buộc chung

- CV PDF tải lên tối đa **10 MiB**; văn bản nhập thủ công tối đa **1 MiB UTF-8**.
- Giới hạn toàn bộ request trước khi phân tích multipart: **10 MiB + 64 KiB** cho PDF; JSON thủ công **1 MiB + 16 KiB**.
- API tiếp nhận PDF kiểm tra bytes không rỗng và chữ ký `%PDF-`; phân tích cấu trúc PDF thuộc task PyMuPDF tiếp theo.
- Văn bản CV/JD nhập thủ công phải không rỗng sau khi bỏ khoảng trắng đầu/cuối.
- `source_url` chỉ là provenance; API không gửi request tới URL.
- Chỉ lưu dưới phạm vi hồ sơ đang hoạt động; khóa lưu trữ do máy chủ tạo.
- `usage_policy=user_provided`; không để lộ nội dung/đường dẫn/chi tiết SQL trong phản hồi.
- Nếu thêm bản ghi DB thất bại sau khi ghi tệp thì phải xóa tệp vừa tạo.
- Không triển khai OCR, trích xuất, gán nhãn kỹ năng, xác nhận snapshot hoặc API xóa.

## Trọng tâm rà soát

- Bytes không phải PDF, PDF rỗng và upload quá giới hạn phải bị từ chối trước khi lưu; lỗi cấu trúc PDF sẽ được kiểm tra ở task trích xuất tiếp theo.
- Body multipart vượt giới hạn phải bị chặn trước khi parser nhận body; body streaming không có `Content-Length` cũng phải bị giới hạn.
- Giới hạn kích thước UTF-8 phải đo theo byte, không theo số ký tự.
- Hồ sơ không tồn tại/đang xóa không được ghi tệp hoặc DB.
- URL nhập vào không được gây yêu cầu mạng ra ngoài/SSRF.
- DB thất bại không để lại tệp riêng tư mồ côi; lỗi không lộ nội dung/đường dẫn.

---

### Task 1: Ánh xạ SourceDocument và triển khai service tiếp nhận đầu vào

**File:**
- Sửa: `backend/app/models/scope.py` (mapping `SourceDocument` đã nằm ở đây)
- Tạo: `backend/app/document_inputs.py`
- Tạo: `backend/tests/test_document_inputs.py`

**Giao diện:**
- `MAX_CV_PDF_BYTES = 10 * 1024 * 1024`
- `MAX_MANUAL_TEXT_BYTES = 1024 * 1024`
- `create_manual_source(session, profile_id, source_kind, title, text_content, rights_basis, source_url=None, language_tag=None) -> SourceDocument`
- `save_cv_pdf(session, profile_id, title, filename, content: bytes, rights_basis) -> SourceDocument`

- [x] Viết test dịch vụ cho văn bản CV/JD, bỏ khoảng trắng/rỗng, giới hạn kích thước UTF-8, xác thực loại nguồn, hồ sơ không hoạt động, chữ ký PDF/rỗng/quá lớn và mã kiểm tra toàn vẹn/khóa lưu trữ.
- [x] Chạy `backend/.venv/bin/python -m pytest backend/tests/test_document_inputs.py -q` để xác nhận RED.
- [x] Ánh xạ ORM vào bảng schema hiện có; không tạo migration nếu schema không đổi.
- [x] Triển khai dịch vụ với tra cứu phạm vi, tính mã băm, khóa lưu trữ do máy chủ tạo và dọn tệp khi giao dịch DB thất bại.
- [x] Chạy test service để xác nhận GREEN.

### Task 2: Cung cấp API tải PDF lên và nhập văn bản thủ công

**File:**
- Tạo: `backend/app/api_document_inputs.py`
- Sửa: `backend/app/main.py`
- Tạo: `backend/tests/test_document_input_api.py`
- Tạo: `backend/tests/test_document_input_body_limit.py`

**Giao diện:**
- `POST /api/v1/profiles/{profile_id}/documents/cv-pdf` — multipart: `file`, `title`, `rights_basis`; response `201`.
- `POST /api/v1/profiles/{profile_id}/documents/manual` — JSON: `source_kind`, `title`, `text_content`, `rights_basis`, `source_url`, `language_tag` tùy chọn; response `201`.
- Response trả `id`, `profile_id`, `source_kind`, `title`, `content_mode`, `source_url`, `content_sha256`, `created_at`; tuyệt đối không trả text hoặc storage key.

- [x] Viết test API cho PDF/văn bản CV/JD thành công, hồ sơ không hợp lệ, đầu vào sai, nội dung quá giới hạn, bảo vệ dữ liệu phản hồi và URL không bị tải.
- [x] Viết test giới hạn body có `Content-Length` và body streaming.
- [x] Chạy test API để xác nhận RED.
- [x] Thêm router và Pydantic schema, ánh xạ lỗi xác thực dịch vụ thành phản hồi 4xx an toàn.
- [x] Chạy test API để xác nhận GREEN.

### Task 3: Kiểm chứng và tài liệu

**File:**
- Sửa: `data/README.md`
- Sửa: `docs/project_plan.md`

- [x] Thêm ví dụ request API đã kiểm thử và mô tả rõ URL không được fetch.
- [x] Chạy `backend/.venv/bin/python -m pytest backend -q --tb=line`.
- [x] Xác minh không tạo file riêng tư trong đường dẫn fixture được Git theo dõi.
- [x] Chỉ khi kiểm chứng đạt, đánh dấu mục API upload/nhập liệu thủ công `[x]` trong `docs/project_plan.md`; không thêm ghi chú mới ở roadmap.
