# Thiết kế chunk Python function/class từ snapshot đã pin

## Mục tiêu và ranh giới

Cho phép review lại bằng chứng code tại commit đã pin: với mỗi function/class
trong file `.py` đã qua kiểm inventory và SHA-256 của
`scan_pinned_repo`, trả chunk văn bản gốc cùng đường dẫn tương đối, dòng
1-based bắt đầu/kết thúc và commit SHA. Chỉ đọc snapshot fixture local đã có
quyền sử dụng; không import/chạy code repo, không tải thêm từ GitHub.

## Phương án

1. **Đã duyệt:** tạo chunk ngay trong lượt quét file Python đã xác minh của
   `scan_pinned_repo`; thêm `CodeChunk` vào `ScanResult` mà không đổi cách đọc
   inventory hoặc tạo lối đọc nguồn thứ hai. Cách này dùng chung cổng an toàn
   hiện có, nhưng class và method/nested function có thể trùng nội dung.
2. Service riêng đọc lại snapshot theo locator của AST: dễ tách module, nhưng
   có nguy cơ đọc file đã thay đổi sau lần quét và nhân đôi logic kiểm tra.
   Không chọn.
3. Chỉ lưu tên/locator không có text: thiếu nội dung để review một chunk,
   không đáp ứng mục đích; không chọn.

## Hành vi

- `CodeChunk` gồm `kind` (`function`/`class`), tên có scope (module/class/
  function lồng nhau), `text`, `path`, `line_start`, `line_end`, `commit_sha`.
  Đầu vào chỉ là bytes UTF-8 đã qua xác minh. Dùng `ast` để lấy phạm vi node,
  gồm decorator nếu có; cắt theo **dòng gốc**, giữ newline gốc, không chỉnh
  code, không ghép/nối các đoạn khác nhau. `line_end` inclusive và khớp
  line cuối có trong text. Class bao cả method; method và nested function có
  chunk riêng. Thứ tự ổn định: path rồi vị trí trong file/AST.
- Chỉ file Python parse thành công mới có chunk; file lỗi cú pháp/non-UTF8,
  file sai checksum, bị loại/không an toàn hoặc vượt giới hạn không sinh
  chunk. Giữ `issues` và `source_state: incomplete` theo scanner hiện có.
  Function/class rất dài không bị cắt tùy ý làm sai locator (giới hạn
  1,000,000 bytes/file hiện có vẫn áp dụng).
- `ScanResult.chunks` là tuple rỗng khi không có file Python phù hợp;
  facts/config hiện có không đổi. API này chỉ trả dữ liệu trong bộ nhớ local,
  không ghi DB/file, không tạo chunk dependency/config, không gán E-level,
  không đưa text vào index, log hoặc cloud.
- **Text là code thô, có thể chứa secret:** chỉ dùng local để review; chưa
  được phép index, xuất bản hoặc gửi cho dịch vụ khác. Secret exclusion là
  mục Phase 3 kế tiếp; consumer phải chặn sử dụng để retrieval cho tới khi
  bước đó hoàn thành. Fixture nào đã bị loại bởi `excluded_reason` vẫn phải
  bị loại.
- Test với file Python synthetic (decorator, nested class/method, CRLF,
  definition cùng dòng, file lỗi/chỉnh sửa/symlink) và fixture dev `micrograd`
  tại commit/locator đã biết. Không dùng test split làm dữ liệu phát triển.

## Ngoài phạm vi

Không làm DB/snapshot storage, private index, secret scrubber, AST chunk
phi-Python, endpoint, job, UI hoặc tự động chứng minh kỹ năng. Chỉ tích mục
“Chunk theo function/class và lưu file/line/commit locator” khi test xác
nhận text và locator truy ngược đúng bytes ở snapshot đã pin.
