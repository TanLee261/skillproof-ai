# Rubric và mẫu đánh giá Phase 1

## Mục tiêu và phê duyệt

Ngày 2026-12-28, chủ dự án đồng ý hướng rubric + biểu mẫu + ca giả lập
được trình bày trong trao đổi. Bộ khởi đầu giúp gán nhãn nhất quán và giữ
provenance trước khi các pipeline sản phẩm được triển khai.
Phạm vi MEDIUM: tài liệu và fixture đánh giá local.

## Các hướng đã cân nhắc

- Rubric và biểu mẫu trống: ít công chuẩn bị nhưng khó phát hiện quy tắc mơ hồ.
- Rubric, biểu mẫu và ca giả lập: có ví dụ đối chiếu và kiểm tra biên.
  Chủ dự án chọn hướng này theo khuyến nghị.

## Thiết kế đã đồng ý

1. Rubric extraction, retrieval, evidence, citation và roadmap; có abstention,
   thiếu nguồn và không đủ thông tin.
2. Mẫu nhãn có input, expected result, source revision/locator, lý do,
   người gán nhãn, người rà soát và trạng thái review.
3. Ca giả lập đúng/sai/biên; nhãn ban đầu chờ người rà soát.
4. Manifest dev/test tách theo profile và repo lineage.
5. Hướng dẫn bổ sung, giải quyết bất đồng và freeze test; giữ nguyên ngưỡng
   trong `docs/project_requirements.md`.

## Quyết định triển khai của người thực hiện

- Dùng Markdown cho rubric/protocol, JSON cho mẫu và manifest, JSONL cho ca.
  Không thêm dependency.
- Tạo 18 ca minh họa: ba ca mỗi nhóm extraction, retrieval, evidence,
  citation, roadmap và abstention. Evidence bao phủ E0–E3 bằng các nhãn
  theo từng skill trong ca. Đây là quyết định kích thước bộ mẫu, không phải
  cỡ mẫu benchmark được chủ dự án chốt.
- Tất cả input giả lập nằm trực tiếp trong ca, có revision và locator JSON
  Pointer; không cần tải CV/JD hay repository bên ngoài.
- Mỗi ca có danh sách profile IDs và repo lineage IDs; giữ toàn bộ thành phần
  liên thông của hai loại liên hệ trong cùng split. Revision, fork và bản
  sao một repo phải dùng chung lineage ID.
- Manifest ban đầu `draft`, các nhãn `pending_review`, `reviewer: null`;
  người tạo nhãn ghi `ai_assistant`. Bộ test minh họa đã công khai trong
  repository không được coi là holdout kín cho nghiệm thu.
- Các ví dụ roadmap dùng graph/thời lượng giả lập khai báo trong input;
  không suy ra prerequisite hoặc thời lượng cho taxonomy thật.

## Quy tắc diễn giải

- E0 chưa xác minh; E1 tự khai; E2 dependency/config; E3 logic triển khai.
  Thiếu nguồn vì lỗi xử lý phải có trạng thái không đủ thông tin riêng,
  không tự biến thành kết luận thiếu kỹ năng.
- Evidence không chứng minh năng lực hoặc tác giả; tiến độ học không nâng E-level.
- Citation phải hỗ trợ claim cụ thể, đúng locator, scope và revision.
- Retrieval phân biệt nguồn không liên quan, nguồn liên quan và nguồn đủ
  hỗ trợ; query không có đáp án không tự đưa vào mẫu số recall thông thường.
- Roadmap kiểm prerequisite, ngân sách và nguồn tài nguyên; ca không khả thi
  cần lý do và phần chưa xếp được. Không coi lịch rỗng là thành công.
- Nhãn mơ hồ được giữ chờ phân xử; không tự đưa nhãn AI vào gold set.

## Giới hạn và quyết định mở

Đây là rubric khởi đầu, không chốt thay D5 (policy chi tiết từng feature)
hoặc D6 (Must/Should, protocol benchmark). Benchmark vẫn `Not Run`.
Không thêm scorer, pipeline, API hoặc database schema trong task này.
Không dùng bộ minh họa để tuyên bố đạt ngưỡng chất lượng sản phẩm.

## Điều kiện hoàn thành

Rubric, mẫu và ca đọc được; manifest tham chiếu đủ và không trùng case ID;
không rò profile/lineage giữa dev/test; nguồn/locator tồn tại; nhãn AI đều
chờ review. Liên kết tài liệu hợp lệ. Chỉ cập nhật checkbox Phase 1 sau khi
kiểm chứng bộ artifact; giữ nguyên trạng thái benchmark và quyết định mở.

## Nguồn yêu cầu

- [Roadmap Phase 1](../../project_plan.md)
- [Yêu cầu và ngưỡng nghiệm thu](../../project_requirements.md)
- [Thiết kế dữ liệu — D5/D6](database-knowledge-base-design.md)
