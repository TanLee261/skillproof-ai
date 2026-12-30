# Thiết kế API nhập CV/JD

## Mục đích

Tiếp nhận CV/JD vào hồ sơ cục bộ để các tác vụ Phase 2 sau xử lý/trích xuất và
cho người dùng rà soát. Đây là API tiếp nhận dữ liệu đầu vào, không phải API
trích xuất kỹ năng.

## Các phương án

- **PDF/văn bản + URL nguồn tùy chọn (đã chọn):** CV có thể tải lên PDF hoặc dán
  văn bản; JD nhận văn bản được dán và URL nguồn tùy chọn. Nội dung gốc được giữ cục bộ,
  không phụ thuộc việc website có cho phép tải trang hay không.
- **Tự nhập từ URL:** tiện khi được phép, nhưng cần xử lý `robots.txt`, điều
  khoản và cơ chế chống bot riêng cho từng trang; để sau như một connector được
  phê duyệt riêng.
- **Tải ảnh lên và OCR:** hữu ích khi JD chỉ có dạng ảnh, nhưng cần xử lý độ
  chính xác OCR và bước rà soát; để sau.

## Mục tiêu

- Nhận PDF CV gắn với một hồ sơ đang hoạt động.
- Nhận văn bản CV hoặc JD được dán vào, gắn với một hồ sơ đang hoạt động.
- Lưu URL JD tùy chọn làm siêu dữ liệu nguồn gốc; không tải nội dung từ URL.
- Kiểm tra loại, tiêu đề, nội dung và định dạng đầu vào; từ chối dữ liệu rỗng
  hoặc không hỗ trợ, không lưu dữ liệu dở dang.
- Lưu tệp riêng tư bên dưới tiền tố phạm vi hiện có của hồ sơ và lưu siêu dữ liệu
  nguồn trong mô hình/bảng `source_documents` hiện có.
- Giữ dữ liệu cục bộ; trả về ID tài liệu nguồn ở trạng thái bản nháp cùng siêu dữ liệu
  an toàn.

## Ngoài phạm vi

- Không OCR, thu thập URL tự động, trích xuất văn bản/kỹ năng, triển khai vòng đời chỉnh
  sửa/xác nhận, tạo snapshot hoặc API xóa.
- Không thêm MCP hoặc dịch vụ mới.
- Không đưa dữ liệu riêng tư vào index tri thức công khai hoặc bằng chứng code.

## Contract đầu vào

- API PDF: tải lên theo multipart với `source_kind=cv`, có tiêu đề và căn cứ quyền sử dụng.
  Chỉ nhận dữ liệu byte không rỗng có chữ ký PDF; giới hạn tải lên tối đa có thể cấu
  hình (mặc định ban đầu: 10 MiB). Việc phân tích/xác thực cấu trúc PDF đầy đủ
  thuộc tác vụ trích xuất PyMuPDF tiếp theo.
- API nhập thủ công: nhận JSON với `source_kind` (`cv` hoặc `jd`), tiêu đề,
  `text_content` không rỗng, `rights_basis`, `source_url` tùy chọn và mã ngôn ngữ
  tùy chọn. Yêu cầu không được tự cung cấp đường dẫn lưu trữ, ID phạm vi hoặc
  mã kiểm tra toàn vẹn.
- Cả hai API yêu cầu `profile_id` đang hoạt động; hồ sơ không tồn tại hoặc
  không hoạt động trả 404. Văn bản và PDF được lưu thành tài liệu nguồn ở trạng thái bản nháp
  với `usage_policy=user_provided`.
- Với PDF, API lưu tệp gốc và SHA-256, `content_mode=file`; chưa trích xuất
  văn bản. Với văn bản nhập thủ công, lưu văn bản UTF-8 và SHA-256 với
  `content_mode=text`.

## Ràng buộc và an toàn

- Không bao giờ tải `source_url`; trường này chỉ dùng làm thông tin nguồn gốc.
- Kiểm tra phạm vi hồ sơ ở phía máy chủ và để máy chủ tự tạo khóa lưu trữ.
- Kiểm tra kích thước trước khi ghi; xóa tệp ghi dở nếu lưu DB thất bại.
- Giới hạn toàn bộ request ở lớp ASGI trước khi phân tích multipart: tối đa
  10 MiB + 64 KiB cho upload PDF và 1 MiB + 16 KiB cho nhập JSON thủ công.
- Không đưa nội dung riêng tư, đường dẫn cục bộ hoặc lỗi SQL vào phản hồi/nhật ký.
- Giới hạn tệp và văn bản phải là hằng số/có thể cấu hình, có kiểm thử; giới hạn văn bản
  ban đầu là 1 MiB UTF-8.

## Bằng chứng nghiệm thu

- Kiểm thử API bao phủ tải PDF thành công, PDF không hợp lệ/rỗng/quá lớn, văn bản
  CV/JD nhập thủ công, văn bản rỗng/quá dài, URL tùy chọn không tạo yêu cầu gửi ra
  ngoài và cách ly hồ sơ.
- Siêu dữ liệu trong kho lưu trữ và DB phải nhất quán về phạm vi hồ sơ, loại nguồn,
  chế độ nội dung, mã kiểm tra toàn vẹn, chính sách `user_provided` và khóa lưu trữ do máy chủ tạo.
- Kiểm thử dùng kho lưu trữ cục bộ tạm thời và cơ sở dữ liệu kiểm thử; không sao chép tệp dữ liệu riêng
  tư vào đường dẫn được Git theo dõi.

## Quyết định giao cho người triển khai

- Theo mẫu FastAPI/SQLAlchemy hiện có; chỉ thêm ánh xạ ORM và migration
  tối thiểu nếu cần cho `source_documents`.
- Dùng thành phần cung cấp thư mục cục bộ có thể kiểm thử làm gốc lưu trữ tệp tải lên;
  khi chạy thật, tệp nằm dưới `data/private` và tiền tố phạm vi của hồ sơ.
