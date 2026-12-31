# Thiết kế lưu repository snapshot và dữ liệu chờ private index

**Trạng thái:** Đã được chủ dự án duyệt. Phạm vi Phase 3, mục “Lưu
repository snapshot và dữ liệu cho private index”. Hướng 1 đã được chọn:
lưu trong profile scope, **chưa cho code thô vào index**.

## Mục tiêu và điều kiện đầu vào

- Lưu một **bản sao bất biến của tập file được chọn** tại commit 40 ký tự đã
  pin, cùng inventory/checksum, metadata quyền sử dụng và các chunk
  function/class có locator `commit/file/start_line/end_line`. Đây không phải
  mirror đầy đủ của Git repository; không gọi tên nó là full snapshot.
- Chỉ nhận snapshot local có inventory SHA-256 hợp lệ, từng file qua cổng
  kiểm tra path/symlink/size/checksum hiện có. Không tải lại HEAD, không
  import/chạy code hoặc thực thi hook của repository.
- Caller cung cấp profile đang active và căn cứ được phép sao chép/lưu local
  (manifest có license/rights basis đáng tin, hoặc xác nhận quyền của người
  dùng); metadata không đủ hoặc `link_only` thì từ chối lưu bytes. Không suy
  ra quyền từ việc repo public. Chỉ lưu nguồn đã được chọn và đủ quyền;
  kiểm tra license/notice và exclusions từ manifest trước khi ghi.
- Dùng fixture **dev** được cấp phép cho test phát triển; không dùng test split
  làm dữ liệu thiết kế.

## Mô hình dữ liệu đề xuất

Migration mới (không sửa migration nền đã chạy):

- `repositories`: thuộc `profile_id` và `scope_id` cùng owner, canonical
  repository URL/name, rights basis/provenance; không dùng shared
  knowledge scope.
- `repo_snapshots`: FK `(repository_id, scope_id)` → `repositories`,
  `commit_sha`, inventory hash, storage prefix do server sinh, trạng thái
  `complete`/`partial`, số file đã lưu và issues dạng mã lỗi an toàn.
  Snapshot ID bất biến sau khi công bố; khóa duy nhất trong scope theo repo,
  commit và inventory hash để retry không tạo bản sao trùng. Thay đổi nội
  dung/quyền tạo revision mới hoặc bị chặn; không cập nhật âm thầm bản cũ.
- `source_documents` loại `code`: mỗi file được lưu có `repo_snapshot_id`
  typed FK cùng `scope_id`, đường dẫn POSIX tương đối duy nhất trong snapshot,
  file hash và `storage_key` dưới `scopes/<scope-id>/repos/<snapshot-id>/`.
  `content_mode=file`, `text_content=NULL`, rights basis và provenance
  ghi theo nguồn; không tạo `code` source cho file thiếu/sai checksum hay
  `excluded_reason`. Giữ inventory và manifest tham chiếu bằng checksum, không
  biến JSON metadata thành đường truy cập file tùy ý.
- `repo_code_chunks`: staging **private, không phải index entry**. Mỗi hàng
  tham chiếu source file/snapshot cùng scope, thứ tự chunk, kind/name, text
  gốc, start/end 1-based inclusive, commit SHA, chunker version và trạng thái
  `pending_secret_review`. Duy nhất `(source_document_id, ordinal)`; immutable
  text/locator. FK/check ràng buộc cùng scope và snapshot; truy vấn/service
  luôn bắt buộc profile/scope và snapshot ID.

Không tái sử dụng `rag_chunks`/`index_entries` cho raw code: ranh giới này
ngăn đường index hiện hữu vô tình nhận code chưa lọc. Bước lọc secret sau này
phải tạo dữ liệu được phép index từ snapshot đã pin, có provenance ngược
đến source/chunk và version riêng; không chỉnh raw chunk tại chỗ. Không tạo
`IndexVersion` hoặc `IndexSource` cho code ở task này.

## Luồng lưu và lỗi

1. Service nội bộ nhận profile ID, repository entry và project root đã được
   phép; xác minh scope active, provenance/license/rights và tính hợp lệ
   manifest. Chỉ caller nội bộ local, chưa thêm HTTP/job/UI hoặc private
   GitHub token.
2. Sử dụng cùng cổng kiểm inventory/file của `scan_pinned_repo` để lấy bytes
   **đã xác minh trong lượt đọc** và chunks từ đúng bytes đó; tránh đọc lần
   hai sau scan (TOCTOU). Refactor hẹp scanner nếu cần để trả bytes cho
   persistence, không thêm lối đọc file vượt guard. Lưu tập file được chọn
   hợp lệ (Python + config được hỗ trợ); giấy phép/notice thuộc inventory cần
   được giữ trong phạm vi quyền tương ứng bằng **cùng** kiểm path, size và hash
   (mở rộng tập file được phép lưu, không đưa vào AST/index). File unsupported,
   excluded, quá lớn, parse lỗi: ghi issue; file đã kiểm hash nhưng parse lỗi
   có thể lưu bytes với trạng thái partial, nhưng không tạo chunk từ file lỗi.
3. Ghi file vào thư mục staging riêng dưới private root, permission 0700/0600,
   tên server sinh và path không thoát scope; kiểm lại hash sau ghi. Không
   theo symlink tại nguồn hoặc đích; không log bytes/secret. Chỉ công bố row
   hoàn chỉnh và file khi cả hai có thể đọc được. Lỗi DB/file phải dọn staging
   riêng của attempt; retry dưới cùng khóa scope/repo/commit/inventory trả
   snapshot cũ nếu đã hoàn chỉnh, hoặc tiếp tục an toàn, không sửa file cũ.
   Không để bản ghi trỏ tới file chưa có hay dùng file từ scope khác.
4. Với lỗi một phần, chỉ lưu file/chunk đã xác minh; snapshot `partial` và
   issue codes tương ứng, không tự chuyển thành `complete`. Nếu không còn
   file hợp lệ, trả lỗi an toàn/không công bố snapshot rỗng. Đọc lại kiểm
   hash/scope/commit khi lấy nội dung để review; không mở đường đọc raw code
   cho retrieval. Xóa profile sau này phải xóa toàn bộ SQL/file private;
   ghi nhận phụ thuộc cleanup nhưng không mở rộng sang feature xóa ở task này.

## Ranh giới an toàn và nghiệm thu

- Code thô có thể chứa secret dù fixture đã loại bằng Gitleaks; **không**
  xuất vào response/log/embedding/BM25/vector/LLM/cloud/index trong task này.
  Chỉ staging trong local PostgreSQL + storage riêng, chưa truy vấn retrieval.
  Quyền đọc raw chỉ qua service nội bộ có kiểm profile/scope; không cung cấp
  API công khai ở bước này.
- Test: cùng repo ở hai profile không chia sẻ dữ liệu/đường dẫn; retry cùng
  snapshot không nhân đôi, thay inventory tạo revision riêng hoặc từ chối có
  lý do; tamper/unsafe/excluded file không được lưu/chunk; partial giữ issue;
  lỗi ghi file/DB không để hàng mồ côi; locator/chunk đối chiếu bytes đã lưu
  ở commit đã pin; quyền thiếu/link-only bị từ chối; không tạo index row.
  Migration upgrade/downgrade trên DB disposable và regression backend.

## Ngoài phạm vi / quyết định còn chờ

- Không làm lọc secret, `rag_chunks`, embedding/hybrid index, E-level, worker,
  API GitHub private, UI, xóa profile end-to-end hoặc cấp quyền mới.
- Chưa chốt schema/migration chi tiết, transaction file–DB và error contract
  cho implementation plan; quyết định thực thi phải giữ các bất biến trên.
- Chỉ đánh dấu checkbox roadmap sau khi đã triển khai, test và xác minh.
