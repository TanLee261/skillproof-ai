# Protocol chuẩn bị nhãn — starter-v1

## Dùng bộ khởi đầu

1. Đọc [rubric](rubric.md); copy [template](templates/annotation.json).
2. Điền một task, input, expected đúng cấu trúc task; mỗi nhãn con có
   `source_refs` và `rationale`. Xóa `_instructions` khi tạo case.
3. Chọn case ID duy nhất, ghi profile IDs và repo lineage IDs (dùng `[]`
   nếu không liên quan; không dùng ID giả để che quan hệ).
4. Ghi snapshot nguồn, locator, tác giả nhãn thật và review status.
5. Thêm case vào manifest draft sau khi kiểm leakage.

Các ca [starter](fixtures/starter-cases.jsonl) là nội dung tổng hợp do
`ai_assistant` tạo, không có CV/JD cá nhân hoặc repository bên ngoài.
Nguồn inline có revision `synthetic-v1`. Citation/resources trong ca là
fixture nội bộ, không phải tài liệu học đã được duyệt để ingest.

## Review và bất đồng

Luồng: `pending_review` → `reviewed` hoặc `disputed` → `adjudicated`.
Template dùng `template`, không được đưa vào manifest.

- Author và reviewer phải là danh tính thực của người/công cụ thao tác.
  AI tạo nhãn: author `ai_assistant`; reviewer null đến khi người thật đọc.
- Reviewer đối chiếu trực tiếp source/locator, kiểm scope/revision, ghi
  thời điểm, quyết định và lý do trong `review_history`.
- Bất đồng giữ cả nhãn cũ và đề xuất cùng tác giả/lý do trong history; không
  ghi đè im lặng. Người phân xử ghi quyết định cuối và căn cứ.
- Một developer có thể tự review nhãn mình tạo: ghi `review_mode: self`;
  không gọi là independent review. Review bởi AI không thay gold human review.
- Chỉ nhãn reviewed/adjudicated bởi người thật và không còn bất đồng mới
  đủ điều kiện đề xuất vào gold set.

### Ghi nhận duyệt starter-v1

Chủ dự án xác nhận “tôi đã rà soát xong”, sau đó “tôi duyệt hết” khi được hỏi
về toàn bộ rubric, nhãn 18 ca và định nghĩa `unscheduled`.
[Biên bản duyệt](reviews/starter-v1-owner-approval.json) ghi reviewer
`project_owner`, ngày ghi nhận, phạm vi case IDs và checksum artifact đã duyệt.
Đây là owner review, không tuyên bố có hội đồng hay reviewer độc lập khác.

Giữ nguyên `annotation` trong JSONL như lịch sử lúc AI soạn nhãn. Trạng thái
**hiện tại** được xác định từ `review_record` trong manifest: chỉ khi checksum
file case và rubric khớp biên bản, case ID thuộc danh sách được duyệt thì áp
dụng `effective_annotation` (`reviewed`, reviewer `project_owner`).
Nếu thiếu/sai checksum hoặc case không được liệt kê, không áp dụng phê duyệt
này; dùng trạng thái gốc và yêu cầu review mới. Không được chỉ đọc
`pending_review` lịch sử để kết luận các ca đã duyệt vẫn đang chờ.
Các nhãn con trong `expected` đều nằm trong phạm vi duyệt của case tương ứng.

## Nguồn và quyền sử dụng

Với dữ liệu thật, ghi quyền sử dụng/consent, origin, scope, content SHA-256,
revision, locator và tình trạng đọc được. Không commit CV/private code hoặc
log nhạy cảm. Source text ở kho local được phép; metadata công khai không
được làm lộ PII. Nhãn thiếu nguồn giữ pending/disputed, không tự tái dựng nguồn.
Đổi nội dung nguồn tạo revision mới và yêu cầu review lại nhãn phụ thuộc.

## Tách dev/test không rò dữ liệu

Manifest [starter-v1](manifests/starter-v1.json) chứa danh sách case IDs.
Đường dẫn `cases_path` tính từ root repository.

1. Liên kết các case nếu chung bất kỳ profile ID **hoặc** repo lineage ID.
2. Lấy thành phần liên thông (kể cả nối bắc cầu qua hai loại ID).
3. Gán cả thành phần vào duy nhất một split. Các revision, fork, mirror,
   bản sao repo giữ cùng lineage; các bản CV của cùng người giữ cùng profile.
4. Deduplicate cả nội dung/paraphrase trước chia; không dùng cùng fixture
   đổi tên ID để lách split. Với ca nhiều nguồn, liệt kê tất cả owner/lineage.
5. Kiểm giao profile và giao lineage của dev/test đều rỗng; mỗi case xuất
   hiện đúng một lần. ID chưa biết: giữ ngoài tập đến khi xác minh quan hệ.

Starter có 12 dev + 6 test minh họa, ba ca mỗi task. Các case dùng chung
profile/lineage được giữ cùng split. “test” ở đây minh họa định dạng,
**không phải holdout kín**, vì nội dung và nhãn được cung cấp cho phát triển.
Trước nghiệm thu phải lập test set mới, độc lập và được bảo vệ khỏi tuning;
không chuyển bộ starter đã xem thành holdout bằng cách đổi tên.

## Bổ sung và freeze trước benchmark

- Thêm ca dần ở các phase tương ứng; phủ cả ba vai trò mục tiêu AI/LLM
  Engineer, Backend Developer, Data Engineer và các tình huống biên.
- Chốt D5 cho policy feature, D6 cho Must/Should, đơn vị metric/mẫu số và
  protocol; giữ nguyên [ngưỡng và cỡ mẫu](../docs/project_requirements.md#ngưỡng-nghiệm-thu-từ-brief).
- Review nhãn bằng người thật, xử lý disputed và leakage trước freeze.
- Manifest frozen phải pin SHA-256 của files case, rubric, corpus/snapshot,
  split, taxonomy/index versions; ghi reviewer và frozen_at. Hash **bytes**
  UTF-8 thực tế, không hash JSON sau reserialize. Không tự sửa bản frozen.
- Chạy benchmark ghi model/runtime/config, hardware/RAM, seed nếu có,
  warm/cold, từng output, từng metric, ca excluded và lý do. Lưu predictions
  tách khỏi expected. Kết quả thiếu thành phần phải báo Not Run/partial.
- Sửa nhãn sau freeze tạo revision mới, changelog và review lại; công bố
  ảnh hưởng tới kết quả cũ. Không tune trên lỗi test rồi báo cùng holdout.

## Trạng thái hiện tại

Artifact preparation không đồng nghĩa benchmark hoàn thành. D5/D6 còn mở;
manifest draft; 18 nhãn đã được chủ dự án duyệt, đủ điều kiện làm nhãn tham
chiếu minh họa. Chưa freeze hoặc lập gold holdout nghiệm thu; benchmark **Not Run**.
Đánh dấu xong task Phase 1 chỉ xác nhận đã có rubric, mẫu và ca để bổ sung dần.
