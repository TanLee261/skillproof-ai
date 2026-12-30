# Thiết kế trích xuất văn bản PDF

## Mục đích

Trích xuất nội dung text từ CV PDF đã tải lên để các bước CV processing tiếp theo
có thể phân tích và dẫn chứng về đúng trang nguồn. Phạm vi là text có sẵn trong
PDF; không OCR.

## Các phương án

- **Service nội bộ, kết quả tạm trong bộ nhớ (đã chọn):** đọc PDF từ storage
  theo scope, trả text riêng theo từng trang và locator trang. Không sửa nguồn
  gốc, không lưu thêm bản text, không tạo endpoint trả nội dung CV.
- **Lưu text trích xuất thành một source revision riêng:** thuận tiện cho việc
  đọc lại nhưng cần quan hệ provenance/revision và chính sách lưu/xóa dữ liệu
  phái sinh; chưa cần cho bước này.
- **Endpoint trả text cho client:** giúp UI xem kết quả nhưng mở rộng bề mặt lộ
  dữ liệu riêng tư; chưa có yêu cầu UI cho bước này.

## Mục tiêu và ngoài phạm vi

- Mở PDF bằng PyMuPDF, xác thực cấu trúc thực tế thay vì chỉ dựa vào chữ ký file.
- Trả kết quả theo từng trang, locator dùng số trang bắt đầu từ 1.
- Giữ nguyên PDF, row `source_documents`, checksum và storage key hiện có.
- Xử lý PDF lỗi, mã hóa không mở được, file không có text và trang rỗng bằng
  lỗi/kết quả an toàn, không ghi nội dung riêng tư hoặc đường dẫn vào log.
- Không OCR, không trích xuất kỹ năng, không dựng lại cấu trúc bảng/hàng/cột,
  không tạo DB migration hay API mới.

## Ràng buộc và quyết định

- Dịch vụ chỉ nhận source PDF đang thuộc profile scope và có `content_mode=file`;
  chỉ đọc key do server lưu, không nhận filesystem path từ caller.
- Nội dung trích xuất chỉ tồn tại trong bộ nhớ của lần gọi; caller nội bộ chịu
  trách nhiệm dùng ngay, không persist hay log.
- Dùng text extraction theo thứ tự đọc được của PyMuPDF; thứ tự cột phức tạp
  có thể không hoàn hảo. Locator tối thiểu là page number, chưa thêm bounding box.
- Giới hạn upload PDF hiện tại là 10 MiB. Giới hạn số trang/thời gian xử lý cần
  được chọn từ acceptance tests và review trước khi triển khai.
- PyMuPDF được cấp phép theo AGPL hoặc license thương mại theo tài liệu chính
  thức. Trước khi thêm dependency, cần rà soát license và xác nhận cách dùng
  của dự án tuân thủ điều kiện phù hợp; không giả định “local-only” tự động
  giải quyết nghĩa vụ license.

## Bằng chứng nghiệm thu dự kiến

- PDF hợp lệ trả nội dung riêng theo đúng số trang; locator giữ chính xác trang.
- PDF sai cấu trúc, rỗng, bị khóa/không đọc được được xử lý an toàn.
- PDF scan hoặc trang không có text trả trạng thái rỗng rõ ràng, không tự OCR.
- Có kiểm tra profile/scope và storage key; không trả hoặc ghi log đường dẫn,
  text riêng tư trong lỗi.
- Unit tests dùng PDF fixture tổng hợp, không đưa dữ liệu cá nhân vào repository.
