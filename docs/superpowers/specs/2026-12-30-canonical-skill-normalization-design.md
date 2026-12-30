# Canonical skill và alias Việt/Anh — exact lookup

**Trạng thái:** Chủ dự án đã duyệt spec trong hội thoại sau builder check.
Implementation plan cần được duyệt riêng trước khi triển khai.

## Mục tiêu và phạm vi

Chuyển mention CV/JD thành đề xuất canonical skill có căn cứ để người dùng
rà soát, phục vụ task chuẩn hóa trong Phase 2 và REQ-02/REQ-05.
Giữ nguyên text, offset, locator, source revision/hash và polarity.
Mention phủ định vẫn có thể có mapping tên đúng; mapping không xác nhận
năng lực, không đổi polarity hoặc nâng E-level.

Service nội bộ local, kết quả trong bộ nhớ. Không thêm API/UI, schema,
draft/confirm, JD priority, embedding, LLM hoặc benchmark chất lượng.
Không sửa pipeline extraction hiện có và không tự tạo alias/taxonomy.

## Phương án

1. **Exact alias trên metadata index đã pin — đã chọn:** tái sử dụng dữ liệu
   có phiên bản, giữ mọi ứng viên mơ hồ; dễ kiểm tra nguồn, nhưng bỏ sót
   cách viết hoặc bản dịch chưa được khai báo.
2. **Exact + tìm gần nghĩa:** tăng khả năng gợi ý, cần benchmark và ngưỡng
   riêng; dành cho retrieval ở phase sau.

## Đầu vào và nguồn dữ liệu

- Service nhận session, `profile_id`, kết quả extraction có mention,
  `index_id` cụ thể và `language_tag` tường minh cho lần gọi (thiếu dùng
  `und`). Caller chia batch nếu cần ngôn ngữ khác nhau.
- Chỉ metadata index có purpose `skill_normalization`, state `active` hoặc
  `retired`, thuộc knowledge scope đang active; corpus tương ứng phải
  `validated` hoặc `retired`. Cho phép index retired để tái hiện phiên bản
  cũ, không tự chọn index/corpus mới nhất.
- `candidate_version` của extractor là pin nhãn detection, không chứng minh
  index/corpus normalization. Giữ riêng cả hai phiên bản trong kết quả;
  không suy rằng `known_label` đã đồng nghĩa với canonical match.
- Lookup bằng **mention.text nguyên bản**, không tin `skill_label` làm
  identity. Áp dụng `normalize_alias` hiện có (NFKC, casefold, chuẩn hóa
  khoảng trắng) trên bản sao phục vụ lookup, không dùng chuỗi đó đo offset.
- Dùng alias Việt/Anh đã được ingest có nguồn. Không tự dịch, bỏ dấu,
  fuzzy match, hoặc thêm alias vào KB trong lúc xử lý CV.

## Kiểm quyền, tính nhất quán và provenance

- Xác minh source của mỗi mention thuộc profile đang active, kind CV/JD,
  `access_state=available`, `usage_policy=user_provided`; revision/hash và
  kind phải khớp mention. Không xem UUID do caller gửi là bằng chứng quyền.
- Đầu vào là kết quả từ extractor nội bộ đáng tin cậy, không phải payload
  xác nhận tùy ý từ HTTP. Không parse PDF lại chỉ để kiểm substring; API
  tương lai phải tự tạo/kiểm extraction ở server thay vì tin span của client.
- Tái sử dụng các quy tắc eligibility của `lookup_skills` và kiểm index từ
  `lookup_metadata_skills`. Nếu cần trả provenance chi tiết, refactor chung
  truy vấn để ID, alias và nguồn xuất phát từ cùng tập ứng viên hợp lệ,
  tránh sao chép logic lọc hoặc ghép metadata “mới nhất”.
- Không dùng alias từ nguồn bị blocked. Skill chỉ eligible khi có SkillSource
  và không có contribution SkillSource bị blocked, theo contract KB hiện có.
- Mỗi ứng viên chứa `skill_id`, `canonical_key`, preferred label tại corpus
  đã pin, và danh sách assertion alias thực sự hỗ trợ mapping:
  alias gốc, ngôn ngữ, source ID/revision/hash, locators.
- Các alias khác nhau/cùng nguồn trỏ một skill được gộp theo skill ID nhưng
  giữ đủ assertion nguồn hỗ trợ. Thứ tự ứng viên ổn định theo skill ID.
- Đây là kiểm quyền tại lúc đọc; không cam kết hủy tức thời kết quả đã
  tính trong bộ nhớ nếu có thu hồi quyền đồng thời.

## Quy tắc đối chiếu và trạng thái

Theo thiết kế KB đã duyệt: exact language tag → ngôn ngữ gốc (nếu tag
có vùng/biến thể) → `und`. Dừng ở tầng đầu có ứng viên eligible, trả tất cả
skill DISTINCT tại tầng đó. Không tự fallback từ `vi` sang `en`; alias
Việt/Anh hoặc alias dùng chung cần được khai báo với ngôn ngữ phù hợp.

Mỗi kết quả giữ nguyên mention, thêm `index_id`, `corpus_version_id`,
ngôn ngữ yêu cầu, tầng ngôn ngữ đã khớp và:

| Status | canonical_skill_id | candidates | Ý nghĩa |
|---|---|---|---|
| `matched` | ID duy nhất | Một skill | Đề xuất exact match, chưa phải người dùng xác nhận |
| `ambiguous` | null | Nhiều skill | Cần người dùng chọn; không chọn theo thứ tự |
| `unknown` | null | Rỗng | Nguồn/index đọc hợp lệ nhưng không có mapping eligible |
| `unavailable` | null | Rỗng | Nguồn mention hoặc index/corpus không được phép/không còn đọc được |

Giữ `normalization=known_label|unknown` gốc bên trong mention; trạng thái
mapping riêng không ghi đè enum của rubric extraction.
Skill được match không đồng nghĩa người dùng biết kỹ năng đó.

Lỗi input (tag sai, cấu trúc locator sai, batch vượt giới hạn) là `ValueError`
an toàn; không biến thành `unknown`. Lỗi DB bất ngờ được propagate.
`unavailable` có reason code gọn `source_unavailable` hoặc
`index_unavailable`, không tiết lộ nguồn thuộc profile khác.

Batch giới hạn đề xuất cho plan: 256 mentions/lần; caller có thể chia batch.
Index invalid làm các mention trong batch unavailable; source invalid chỉ
ảnh hưởng mention tương ứng. Batch rỗng trả kết quả rỗng, không suy thiếu skill.
Kết quả extraction không có mentions (`no_mentions`, `no_readable_text`,
`unavailable`) giữ nguyên trạng thái nguồn ở lớp orchestration; không tạo
canonical result giả. Plan chốt tên type/signature và validation cụ thể.

## Kiểm thử nghiệm thu

- Alias Việt/Anh khai báo hợp lệ trỏ cùng canonical ID trong cùng corpus;
  NFKC/casefold/whitespace match nhưng không đổi text/span/locator gốc.
- C++, C#, .NET giữ ký hiệu; từ không dấu không tự khớp từ có dấu.
- Exact tag/base/und: dừng tầng đầu có kết quả; không tự vi→en.
- Một alias nhiều skill trả ambiguous và đủ provenance; nhiều assertion
  cùng skill trả một ứng viên; unknown không ép sang skill gần nghĩa.
- Mention phủ định/uncertain và detection unknown vẫn được đối chiếu tên,
  giữ nguyên polarity; mapping không tạo xác nhận hoặc E-level.
- Profile khác/missing/deleting, source blocked/revision-hash lệch, index
  sai purpose/representation/state, corpus building/failed, knowledge scope
  inactive đều fail-closed theo loại lỗi nêu trên.
- Nguồn alias hoặc SkillSource bị blocked được lọc đúng; không trả assertion
  blocked như provenance. Retired index dùng đúng corpus cũ.
- Hai lần gọi với index/candidate version khác nhau không trộn kết quả;
  batch rỗng/quá giới hạn/tag lỗi; không ghi SQL/file hoặc gọi mạng.
- Dữ liệu tổng hợp trong disposable PostgreSQL. Không dùng CV riêng tư hoặc
  held-out để điều chỉnh. Chỉ báo số test thực chạy, không tuyên bố benchmark.

## Tích hợp và quyết định cho plan

Tái sử dụng `backend/app/corpus.py`, `backend/app/indexes.py`,
`backend/app/models/corpus.py`, `backend/app/mention_extraction.py`.
Service normalization đặt trong module riêng; refactor lookup chung nếu
cần provenance, giữ backward compatibility của hai hàm lookup hiện có.
Không thay định nghĩa canonical identity hoặc thuật toán normalize_alias.
Giới hạn batch, kiểu kết quả, lỗi validation và cách giữ kết quả read-only
được cụ thể hóa trong plan sau khi spec này được duyệt.
