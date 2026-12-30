# Thiết kế GitHub public metadata và commit pin — Phase 3

## Mục đích

Chuẩn bị bước đọc repository công khai cho static analysis: lấy metadata tối
thiểu và SHA đầy đủ của commit được chọn bằng GitHub REST API, không tải hoặc
thực thi code. Kết quả là một tham chiếu bất biến để tác vụ snapshot về sau
không vô tình dùng đầu nhánh mới.

## Phương án

- **Đã chọn:** Public-only, gọi GitHub API từ service Python của backend. Đầu
  vào là `owner/repo` và một ref tùy chọn (mặc định nhánh mặc định lấy từ
  metadata); đầu ra gồm repository identity, URL canonical, nhánh mặc định,
  trạng thái public và SHA commit 40 ký tự. Không thêm HTTP route/DB/job ở
  bước này; UI và việc lưu snapshot thuộc các mục Phase 3 kế tiếp.
- Public + private bằng token: không chọn vì quyết định quyền truy cập private
  và quản lý credential chưa được duyệt; tránh nhận token trong URL/log.
- Tận dụng `git fetch` cũ: không chọn vì đây là bước tích hợp GitHub API của
  ứng dụng, fixture Git hiện có chỉ là dữ liệu kiểm thử.

## Quy tắc

- Chỉ chấp nhận tên `owner/repo` hợp lệ, không chấp nhận URL tùy ý; ghép URL
  cố định dưới `https://api.github.com`, chống gửi request đến host khác.
- Truy vấn `GET /repos/{owner}/{repo}` để lấy owner/name, `full_name`,
  `html_url`, `default_branch`, `private`; từ chối repo private, không tự
  chuyển sang gọi API có token. Truy vấn
  `GET /repos/{owner}/{repo}/commits/{ref}` (ref explicit hoặc default branch)
  để lấy full `sha` trước khi trả kết quả. Không lưu branch ref làm định danh
  snapshot: consumer về sau phải dùng SHA đã pin.
- Ref có thể là branch/tag hoặc SHA. Segment ref được encode an toàn; giới
  hạn độ dài/ký tự đầu vào, không cho redirect HTTP sang host lạ và đặt timeout
  hữu hạn. Chỉ gửi header GitHub API + User-Agent, không gửi token, CV hay code.
- Với 404/private, rate limit, timeout, JSON thiếu/sai và SHA không đúng
  định dạng: trả lỗi an toàn, phân biệt trường hợp có thể thử lại; không trả
  exception chứa URL nhạy cảm/response body. Không tự suy ra license hay
  quyền sao chép code từ metadata; quyền sử dụng cần được kiểm riêng trước khi
  tải nội dung ở subtask khác.
- Test dùng HTTP stub local/injected transport để chứng minh URL/request,
  default/explicit ref, public-only, invalid input, malformed responses và
  lỗi mạng; không cần credential, không phụ thuộc GitHub đang online. Không
  thêm dependency mới; dùng Python standard library.

## Giới hạn

Không hỗ trợ private repository, OAuth/PAT, GitHub Enterprise, clone/source
download, storage/migration, AST/chunk/index, worker retry hoặc UI. Không thay
đổi code/manifest fixture đang chờ commit. Chỉ tích mục roadmap tương ứng sau
khi test và kiểm chứng service.
