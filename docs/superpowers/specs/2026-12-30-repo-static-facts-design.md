# Thiết kế đọc AST, dependency và cấu hình từ snapshot repo — Phase 3

## Ý định và phạm vi

Thu **dữ kiện tĩnh** từ các file đã được phép và pin trong manifest Phase 3
để bước evidence/chunk sau có thể truy vết về file, dòng, commit. Không đưa
code từ repo lên dịch vụ ngoài, không chạy/import repo, không kết luận E-level,
không suy ra năng lực hay tác giả. Đây là bộ đọc backend, chưa có API/job/UI.

## Các cách đã cân nhắc

1. **Đã chọn — đọc snapshot local hiện có** trong
   `data/repositories/phase3-fixtures-v1` bằng manifest và inventory SHA-256.
   Ưu điểm: không tải thêm source, tận dụng quyền sử dụng/split/commit đã ghi;
   giới hạn: chưa tự phục vụ repo GitHub mới.
2. Tải source qua GitHub rồi phân tích: dùng ngay cho repo mới, nhưng trộn
   ingestion/kiểm quyền/snapshot với bước phân tích này; để cho mục roadmap
   lưu snapshot sau.
3. Import repo hoặc cài dependency để introspect: không chọn vì chạy code không
   đáng tin cậy, trái yêu cầu static-only.

## Hợp đồng đề xuất

- Một hàm service nhận metadata của **một** repo từ manifest fixture, đường
  dẫn manifest/inventory đáng tin cậy, và root snapshot local; xác minh commit
  SHA 40 hex, inventory checksum và SHA-256 của từng file cần đọc. Chỉ đọc
  regular file nằm bên trong root, thuộc inventory; không đi theo symlink,
  không dùng raw path từ repo làm đường dẫn tuyệt đối/`..`. Không sửa snapshot.
- Chỉ xét file `.py`, `pyproject.toml`, `setup.cfg`/INI và `requirements*.txt`
  thuộc inventory. Giới hạn tổng file/kích thước từng file theo chính sách
  fixture; file không UTF-8, thay đổi checksum, hoặc vượt giới hạn phải báo
  lỗi/`incomplete`, **không** cho kết quả “đã đọc đủ”. Không mở file ngoài
  inventory. YAML được ghi nhận là định dạng cấu hình **chưa parse** (không
  đoán cấu trúc bằng regex và không thêm parser/dependency trong mục này).
- Python: `ast.parse` trên bytes/text, không import. Thu import module và
  function/class definitions (kể cả nested, method), vị trí start/end từ AST;
  syntax error được ghi là file chưa đọc được, không dừng việc đọc các file
  còn lại. Chỉ facts, không tự gắn skill label hoặc E3.
- Dependency: nhận diện khai báo package trong `pyproject.toml` (`project`
  dependencies/optional-dependencies, và trường khai báo đã biết của tool
  nếu có), `setup.cfg` (`install_requires`, `extras_require`) và
  `requirements*.txt`; giữ tên package và vị trí dòng của khai báo. Không cài,
  resolve, truy cập URL hay đoán package từ import. Với dòng URL/editable,
  nested `-r` hay cú pháp lạ, báo skipped/incomplete thay vì đọc ngoài phạm
  vi hoặc lộ credential. Không trả raw dòng dependency chứa URL/token.
- Cấu hình: với TOML/INI hợp lệ, lấy section/key (không trả **giá trị**
  config vì có thể chứa secret), path và dòng nguồn khi xác định được.
  Nếu không xác định được locator chắc chắn thì không tạo fact đó và ghi
  cảnh báo; không tự bịa line hoặc nâng E2.
- Mỗi fact có `kind`, dữ kiện tối thiểu, repo id/commit, path và line
  1-based; kết quả có danh sách file đã đọc, file lỗi/không hỗ trợ, trạng thái
  `complete` hoặc `incomplete` **trong phạm vi snapshot đã chọn**, không phải
  toàn repo upstream. Thứ tự facts/file ổn định. Consumer về sau quyết định
  E2/E3 bằng rubric và kiểm citation; parser không tự chấm nhãn.
- Test bằng file synthetic và repo fixture dev được pin (ví dụ
  `pudo/dataset` config E2, `micrograd` logic AST), kiểm đường dẫn độc hại,
  symlink, checksum, syntax error, dependency nhiều định dạng và không thực
  thi code; không dùng test split làm input phát triển, không gọi mạng.

## Ngoài phạm vi

Không có GitHub source download, DB/snapshot write, AST chunking, secret
exclusion cho index, job/retry/UI, taxonomy mapping hoặc benchmarking. Việc
đọc facts tĩnh **không chứng minh** đủ điều kiện cấp nhãn E2/E3 nếu thiếu
review nguồn và quyền sử dụng.
