# Thiết kế kiểm thử input lifecycle và extraction dev diagnostic

## Ý định

Hoàn tất bước kiểm thử Phase 2 cho CV/JD input lifecycle và kiểm tra hành vi
extractor trên phần extraction hiện có của `starter-v1`, không biến bộ mẫu nhỏ
thành benchmark nghiệm thu.

## Phương án đã cân nhắc

1. Dùng hai case extraction hiện có (`ext-01`, `ext-02`) để chẩn đoán nhanh,
   đồng thời rà lại lifecycle tests và bổ sung regression test chỉ ở nhánh còn
   thiếu. **Đã chọn** vì tận dụng dữ liệu đã owner-review, không mở rộng scope
   hoặc làm thay đổi held-out.
2. Tạo thêm synthetic dev cases rồi mới đo. Có thể cung cấp tín hiệu rộng hơn,
   nhưng cần công việc soạn và review nhãn riêng; chưa chọn trong task này.
3. Dùng split test minh họa (`ext-03`) để tăng cỡ mẫu. Không chọn vì đã xem
   và không được dùng làm dev data hay holdout nghiệm thu.

## Phạm vi và cách làm

- Chạy lifecycle unit/API/integration tests với PostgreSQL disposable; kiểm tra
  draft, edit version/conflict, add/delete, confirm, next-draft, profile/source
  isolation và safe error handling theo contract hiện có.
- Rà coverage của lifecycle tests hiện hành trước khi thêm test. Không lặp test
  chỉ để phản chiếu implementation; mọi test mới phải kiểm một hành vi/edge case
  đang thiếu.
- Đánh giá đúng hai case `task=extraction` trong manifest dev split. Chạy
  deterministic matcher trên `input.text` và `input.known_labels`; không chạy
  normalization/priority hoặc dùng test split.
- So exact mention tuple theo rubric: `text`, `[start,end)`, `polarity`,
  `normalization`, và `skill_label`. Báo theo từng case số gold, predicted,
  exact matches, false positives và false negatives; tổng hợp mention-level
  precision/recall/F1 nếu mẫu số xác định được. Nếu không có predicted/gold
  mention, ghi `N/A` cho metric tương ứng thay vì tự gán 0 hoặc 1.
- Ghi rõ cỡ mẫu `n=2`, fixture là synthetic/illustrative, metric diagnostic
  không đại diện benchmark và không kết luận đạt ngưỡng Macro F1 `0.85 / 150`
  đoạn. Không đọc hoặc dùng `ext-03` trong lần đánh giá.

## Ngoài phạm vi và ràng buộc

- Không sửa extractor để tune theo các case này; nếu phát hiện lỗi, ghi nhận
  và đề xuất task sửa riêng theo test-first.
- Không sửa nhãn/rubric hay manifest đã được owner-review trong task này.
- Không freeze hoặc đổi trạng thái bộ dữ liệu; không tạo claim benchmark.
- Không thêm dependency. Artifact report chỉ chứa ID synthetic, tuple mention
  và metric; không chứa CV/JD riêng tư.

## Bằng chứng mong đợi

- Kết quả lệnh lifecycle test với PostgreSQL disposable và toàn bộ test liên quan.
- Kết quả extraction diagnostic tái chạy được, kèm exact case IDs, định nghĩa
  metric và giới hạn nêu trên.
- Roadmap chỉ được cập nhật khi lifecycle verification hoàn tất; extraction
  benchmark chính thức vẫn mở.
