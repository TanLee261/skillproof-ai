# Thiết kế pilot nhãn skill–evidence trên repository fixture

## Ý định

Tạo pilot nhỏ để kiểm tra quy tắc gán nhãn evidence cho code repository đã pin
commit, trước khi mở rộng nhãn Phase 3. Pilot chỉ là dữ liệu phát triển minh
họa; không đánh giá chất lượng sản phẩm và không chứng minh kỹ năng hay tác giả.

## Các phương án đã cân nhắc

1. Gán nhãn vài repo dev đại diện, bao phủ dependency/config-only, logic code
   và phạm vi không có evidence. **Đề xuất chọn** vì kiểm tra được các ranh giới
   E2/E3/E0 với công review nhỏ, không chạm held-out test.
2. Gán nhãn toàn bộ 20 repo dev ngay. Cho độ phủ repo rộng hơn nhưng tốn review
   trước khi xác nhận cách hiểu rubric trên code thật; chưa chọn cho pilot.
3. Dùng cả dev và test để đa dạng repo. Không chọn vì rò held-out và trái split
   policy của fixture.

## Thiết kế đề xuất

- Tạo 4 case evidence, mỗi case từ một repository thuộc `dev` split và một
  `repo_lineage_id` khác nhau trong `phase3-repo-fixtures-v1`.
- Phân bổ nhãn: một cặp skill–evidence E2 chỉ có dependency/config trong phạm
  vi nguồn đã đọc; hai cặp E3 có logic triển khai cụ thể; một cặp E0 khi nguồn
  được khai báo là đã đọc đủ nhưng không có evidence cho skill đó.
- Không gán E1 cho repository. Không tìm thấy evidence không có nghĩa người dùng
  thiếu kỹ năng; nếu nguồn thiếu hoặc không truy cập được thì dùng
  `source_state: incomplete/unavailable` và `level: null`, không gán E0.
- Theo schema `evaluation/templates/annotation.json` và quy tắc
  `evaluation/rubric.md`: giữ `source_refs`, `rationale`, `repo_lineage_ids`,
  commit revision, repo path và line locator có thể truy vết. Nhãn ban đầu có
  `status: pending_review`, `reviewer: null`; không tự nhận là owner-reviewed.
- Lưu trong fixture và manifest pilot riêng dưới `evaluation/`; không sửa
  `starter-v1`, manifest Phase 3 gốc hoặc nguồn upstream. Không thực thi repo,
  cài dependency từ repo hoặc tạo claim benchmark.
- Chỉ đánh dấu mục roadmap hoàn tất sau khi các cặp/locator được kiểm tra và
  owner review đã được ghi nhận; trước đó chỉ ghi trạng thái pilot đang chờ
  review, giữ nguyên mọi benchmark ở `Not Run`.

## Ngoài phạm vi

Không xây ingestion/AST pipeline, không tạo taxonomy mapping, không đánh giá
toàn bộ 20 repo dev, không dùng 10 repo test, không thêm dependency và không
đổi E-level policy đã có.

## Cần xác nhận

Xác nhận thiết kế pilot 4 case nêu trên trước khi lập plan và tạo annotation.
