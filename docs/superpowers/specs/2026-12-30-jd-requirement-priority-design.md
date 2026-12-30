# Phân biệt requirement bắt buộc và ưu tiên trong JD

**Trạng thái:** Chủ dự án đã duyệt hướng và các điều chỉnh contract trong hội
thoại; implementation plan cần được duyệt riêng.

## Mục tiêu

Phân loại mức độ ưu tiên của các skill mention trong **JD** để các phase sau
tính coverage với mẫu số tách biệt cho requirement bắt buộc và ưu tiên.
Kết quả là đề xuất để người dùng rà soát, không tự xác nhận JD, skill hay
năng lực CV.

CV và JD có ngữ nghĩa khác nhau:

- `source_kind=jd`: priority là `mandatory`, `preferred` hoặc `uncertain`.
- `source_kind=cv`: priority luôn `not_applicable`; câu có chữ “must” hoặc
  “preferred” trong CV không biến thành requirement tuyển dụng.

## Phương án và quyết định

1. **Quy tắc local theo section + cue trong mệnh đề (đã chọn):** đọc heading
   section và các cue ngắn trong cùng mệnh đề; local, dễ kiểm thử, giữ locator
   và không gửi JD ra ngoài.
2. **Chỉ dùng heading section:** an toàn hơn nhưng bỏ sót câu như
   “Python is required” nằm ngoài section.
3. **LLM local:** linh hoạt hơn nhưng cần model, kiểm span/citation và
   benchmark; ngoài phạm vi MVP hiện tại.

## Phạm vi và non-goals

- Input là `NormalizationBatch` từ service canonical normalization, có
  `LocatedMention`, polarity, source kind, locator, revision/hash, candidate
  version, canonical mapping và normalization status. Không nhận raw text từ
  client.
- Service đọc lại nguồn đã authorize theo `source_id` trong batch: manual CV/JD
  dùng `SourceDocument.text_content`; PDF CV dùng text theo trang từ PDF
  extraction service hiện có. Repository chưa có JD-PDF upload/extraction;
  `content_mode=file` cho JD trả unavailable an toàn, không mở rộng upload trong
  task này. Revision/hash đọc lại phải khớp mention trước khi đọc heading/cue.
  Không parse URL/metadata thành nội dung.
- Không thêm API/UI, schema/migration, worker, LLM, embedding, fetch URL,
  benchmark, coverage report, draft/confirm hoặc quyết định tuyển dụng.
- Không phân loại priority cho CV, title, company name, URL, metadata hoặc
  text không có mention.

## Kết quả

Mỗi JD mention trả:

- `priority`: `mandatory`, `preferred` hoặc `uncertain`.
- `priority_reason`: enum ngắn, không chứa toàn văn JD:
  `mandatory_heading`, `required_clause`, `preferred_heading`,
  `preferred_clause`, `negated_clause`, `uncertain_conflict`,
  `uncertain_context`, hoặc `source_kind_cv`.
- `evidence_locator`: cấu trúc bounded chỉ gồm
  `{type: "line"|"span"|"page", start, end, page?}`; không có text JD.
  Giữ source ID, revision/hash trong result; mention text/offset/locator gốc
  không đổi.
- Giữ nguyên `polarity`, `normalization`, `skill_label`, canonical mapping,
  candidate/index version nếu đã có.
- Canonical mapping/candidates không được tính lại ở priority service; được
  chuyển nguyên trạng từ `NormalizationBatch`.

Mỗi CV mention trả:

- `priority=not_applicable`;
- `priority_reason="source_kind_cv"`;
- không coi cue trong CV là requirement.

Kết quả không có priority chắc chắn không được ép thành mandatory. `uncertain`
không phải preferred và không được đưa vào mẫu số mandatory/preferred cho tới
khi người dùng xác nhận hoặc rule có căn cứ đủ rõ.
Khi source/context không khả dụng, `priority` và `priority_reason` là `null`,
`reason_code` là enum lỗi an toàn; không biểu diễn lỗi nguồn thành `uncertain`.

## Quan hệ polarity và priority

- `affirmed`: áp dụng rule heading/cue.
- `uncertain`: `priority=uncertain`, không đưa vào mẫu số
  mandatory/preferred.
- `negated`: `priority=uncertain` với reason `negated_clause`, không đưa vào
  mẫu số mandatory/preferred. Điều này áp dụng cho `must not use X`,
  `X is not required` và các câu cấm/loại trừ tương đương.
- Cue không chắc chắn như `X may be required` cũng là `uncertain`.
- Mention CV ở mọi polarity luôn `priority=not_applicable`; không đưa vào
  mẫu số JD và không để cue `must/preferred` trong CV ảnh hưởng kết quả.

## Quy tắc local

### Section heading

Chuẩn hóa so sánh bằng NFC/casefold/whitespace trên bản sao, không dùng chuỗi
chuẩn hóa để tính offset. Heading được nhận diện theo dòng hoặc đoạn ngắn,
giữ locator gốc:

- Mandatory: `mandatory`, `required`, `must have`, `essential`, `minimum
  qualifications`, `basic qualifications`, `requirements`.
- Preferred: `preferred`, `nice to have`, `good to have`, `desired`,
  `bonus`, `plus`, `would be a plus`.

Heading có cả tín hiệu bắt buộc và ưu tiên, hoặc heading không đủ ranh giới,
trả `uncertain`. Plain text không có khái niệm “cùng cấp”: heading là dòng
hoặc đoạn ngắn khớp pattern; context áp dụng từ heading đó đến heading kế
tiếp được nhận diện. Nếu không xác định được boundary, trả `uncertain`.

### Cue trong cùng mệnh đề

- Mandatory cue: `must`, `required`, `require`, `need to`, `essential`,
  `minimum`, và mẫu Việt tương ứng được chốt trong plan.
- Preferred cue: `preferred`, `ideally`, `nice to have`, `plus`, `bonus`,
  `would be a plus`, và mẫu Việt tương ứng được chốt trong plan.
- Cue phải khớp biên không liền kề chữ/số/`_`, hỗ trợ tên có dấu câu, và phải
  nằm trong cùng câu/mệnh đề với mention hoặc trong heading của
  section đang bao phủ mention. Cue ở câu khác không được áp dụng.
- Cue phủ định hoặc điều kiện không chắc chắn (`not required`, `optional`,
  `may`, `could`, `would be nice`) không tạo mandatory; trả `uncertain`
  hoặc `preferred` chỉ khi chính cue preferred đủ rõ.
- Nếu mandatory và preferred cùng áp dụng cho một mention, hoặc cue mâu thuẫn
  với section, trả `uncertain` và giữ cả lý do/locator liên quan.
- Không suy từ động từ công việc (`build`, `work with`), số năm kinh nghiệm,
  mức độ senior, tên role hoặc thứ tự bullet nếu không có cue/heading.

### Nhiều skill trong một câu

Mỗi mention được phân loại độc lập nhưng dùng cùng section context. Cue trong
liệt kê cùng mệnh đề (`Python and FastAPI are required`) áp dụng cho từng
mention; cue thuộc vế khác không lan qua dấu câu/contrastive clause. Nếu không
thể xác định phạm vi cue, tất cả mention bị ảnh hưởng trả `uncertain`, không
đoán từng skill.

## An toàn và provenance

- Re-validate bằng query join `Profile → Scope → SourceDocument`:
  `source_kind=jd`, profile/scope active, source `available`,
  `usage_policy=user_provided`, revision/hash và locator trước khi phân loại.
  CV cũng phải thuộc profile active/nguồn hợp lệ để trả `not_applicable`;
  không bao giờ đọc text của profile khác.
- Không trả source body, URL, đường dẫn hoặc parser error trong lỗi.
- Không ghi row/file; kết quả immutable và không cache giữa các lần gọi.
- Nguồn không đọc được trả trạng thái nguồn hiện có, không biến thành
  `uncertain` hay thiếu requirement.
- Heading/cue locator phải là locator nội bộ bounded tương đối với cùng source
  revision; nếu không có locator đáng tin, priority `uncertain`. Không trả
  source body, URL, đường dẫn hoặc parser error.

## Nghiệm thu

- JD pilot: section `Mandatory requirements` → mandatory; `Preferred
  requirements` → preferred; locator/offset giữ nguyên.
- JD có cue ngoài section: `is required` → mandatory; `preferred`/`nice to
  have` → preferred.
- Câu không có cue/heading, cue ở câu khác, cue phủ định/điều kiện,
  heading mâu thuẫn → uncertain.
- CV chứa “must”, “required”, “preferred” → not_applicable, không ảnh hưởng
  mẫu số JD.
- Multi-skill clauses, Việt/Anh NFC/NFD, punctuation skill names, repeated
  mentions và source revision/hash.
- Unauthorized/blocked/wrong source kind, invalid locator/input, empty
  extraction, no writes/network calls và output không làm lộ private text.
- Dữ liệu synthetic/disposable PostgreSQL; không dùng CV riêng tư hoặc
  held-out để điều chỉnh; không tuyên bố benchmark.

## Tích hợp và quyết định để plan

Service đặt trong module riêng, tái sử dụng `LocatedMention`,
`MentionResult` và canonical normalization result. Plan sẽ chốt function
signature, giới hạn batch, enum reason/status, biểu diễn section context,
locator cue và danh sách mẫu Việt đầu tiên. Không thay đổi extractor hoặc
canonical normalization đã hoàn thành.
