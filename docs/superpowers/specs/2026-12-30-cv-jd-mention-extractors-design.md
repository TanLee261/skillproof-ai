# Thiết kế CV Skill Extractor và JD Requirement Extractor

## Mục đích

Tạo đề xuất mention kỹ năng trong CV và JD để người dùng rà soát trước khi
xác nhận. CV mention là **phát biểu trong CV**, không chứng minh năng lực;
JD mention là **điều được nêu trong JD**, chưa phải kết luận mức độ bắt buộc.
Mỗi mention phải trỏ về chính xác source revision và vị trí trong text gốc.

## Phương án và quyết định

1. **Quy tắc cục bộ + danh sách nhãn ứng viên phiên bản xác định (đã chọn):**
   phát hiện nhãn hiện diện nguyên cụm trong văn bản, giữ span nguyên bản,
   dùng ngữ cảnh gần để phân biệt phủ định/chưa chắc chắn; có thể bỏ sót
   cách diễn đạt mới nhưng dễ kiểm thử và không gửi dữ liệu ra ngoài.
2. **LLM local ngay từ đầu:** linh hoạt hơn với câu dài và tên lạ, nhưng cần
   model, tài nguyên và cơ chế kiểm span/citation chống suy diễn; để phase
   adapter/benchmark sau.
3. **Tự gán canonical skill bằng taxonomy/embedding:** ít thao tác hơn nhưng
   trộn detection với normalization và dễ gán sai khi alias mơ hồ; roadmap
   dành mục riêng để chuẩn hóa và hỏi người dùng.

## Đầu vào và ranh giới

- Service nội bộ nhận `profile_id`, `source_id`, session và **snapshot nhãn ứng
  viên đã pin** (`candidate_labels`, kèm `candidate_version` do caller cung
  cấp). Không âm thầm đọc corpus/index mới nhất hoặc thay đổi giữa các lần
  phân tích. Nhãn là chuỗi hiển thị, không phải canonical ID.
- Chỉ nguồn `source_kind=cv` hoặc `jd`, thuộc profile đang hoạt động và còn
  `access_state=available`, `usage_policy=user_provided` được đọc; CV nhận
  `content_mode=text` hoặc `file` (PDF); JD chỉ nhận `text`. Không dùng URL làm
  nội dung, không crawl, không gửi text tới dịch vụ/model ngoài.
- Đọc `revision_key`, `content_sha256` và nội dung từ **cùng một bản ghi nguồn
  được kiểm scope/quyền**. Với PDF, cần điều chỉnh `extract_cv_pdf_text` để
  lọc `usage_policy=user_provided`, trả provenance từ bản ghi đã kiểm và
  kiểm hash trên chính bytes của file được parse; không query metadata lần
  hai sau khi parse để tránh ghép nhầm revision/hash với nội dung. Nếu nguồn
  thay đổi giữa các bước hoặc hash không khớp, fail-closed.
- Với CV PDF, tái dùng service sau điều chỉnh trên; trang trống vẫn được tính
  là trang nguồn, không OCR. Với text thủ công, dùng nguyên chuỗi
  `source_documents.text_content` đã lưu: thao tác nhập hiện `.strip()` trước
  khi lưu và tính hash, nên offset **không** tính trên request ban đầu. Không
  trim/normalize thêm trước khi đo offset.
- Không thêm endpoint, bảng, migration, worker, snapshot confirmed, E-level,
  hay dữ liệu riêng tư vào knowledge base. Extraction trả kết quả tạm trong
  bộ nhớ; bước draft/confirm có task riêng.

## Kết quả và locator

- Mỗi mention gồm `source_id`, `source_revision`, `source_sha256`, `source_kind`,
  `candidate_version`, `text` (substring nguyên gốc), `start`, `end` theo
  Unicode code point 0-based `[start,end)` trên **một** text unit,
  `locator`: `{type: "page", page: N}` với PDF hoặc `{type: "manual_text"}`
  với text thủ công; `normalization` là `known_label` hoặc `unknown`,
  `skill_label` là nhãn ứng viên khớp hoặc `null` khi unknown,
  `polarity` thuộc `affirmed`, `negated`, `uncertain`. Các field
  `normalization`, `skill_label` tuân theo `evaluation/rubric.md`; chúng
  không xác nhận canonical skill. `source_revision` là `revision_key` của
  nguồn, `source_sha256` là `content_sha256` của nguồn đã kiểm.
- Nhãn chưa có trong danh sách chỉ được nhận diện nếu thuộc **mẫu tự khai/
  yêu cầu trực tiếp giới hạn** (ví dụ “Tôi dùng X”, “Yêu cầu X”), trả nguyên
  span với `normalization=unknown`, `skill_label=null`; không tự suy alias,
  canonical ID hay kỹ năng từ chức danh/đường dẫn. Nếu không đủ căn cứ
  nhận diện X, bỏ qua thay vì đoán. Mọi kết quả chỉ là đề xuất cho review.
- Polarity chỉ xét vế/mệnh đề chứa mention: “Không biết Docker, chỉ dùng
  Python” → Docker `negated`, Python `affirmed`; “Chưa dùng Redis hay Kafka”
  → cả Redis và Kafka `negated`. Liên từ nối các đối tượng trong cùng vế
  (`hay`/`or`) giữ phạm vi phủ định; dấu câu hoặc vế đối lập (`nhưng`, `chỉ
  dùng`/`but`) chặn lan truyền. Câu hỏi/diễn đạt không chắc chắn trong
  cùng vế có thể là `uncertain`; không rõ ranh giới hoặc mẫu không hỗ trợ
  thì dùng `uncertain`, không mặc định suy năng lực/requirement đã xác nhận.
  Không suy priority JD ở bước này.
- Có thể có nhiều mention cùng nhãn ở các vị trí/trang khác nhau; không gộp
  mất locator. Không trả text nguyên CV/JD trong lỗi; chỉ dữ liệu nội bộ
  được caller có quyền sử dụng.
- Kết quả có `status`: `mentions_found` (thành công có mention),
  `no_mentions` (đọc được nhưng không có mention), `no_readable_text`
  (PDF không có text đọc được) hoặc `unavailable` (không thể đọc nguồn).
  Với `unavailable` có `reason_code` an toàn, ít phân loại:
  `source_unavailable` (không đủ quyền/scope, nguồn thiếu/bị chặn, file
  thiếu/hash sai) hoặc `pdf_unprocessable` (file đã kiểm nhưng PDF lỗi,
  mã hóa, vượt giới hạn parse). Không trả nguyên văn lỗi parser, đường
  dẫn hoặc nội dung. Cả hai tương ứng `source_state=unavailable` trong
  rubric; các trạng thái thành công tương ứng nguồn đọc được, không phải
  kết luận “thiếu kỹ năng”. Nhãn ứng viên lỗi/mơ hồ là lỗi validation
  riêng, không giả làm nguồn unavailable.

## Quy tắc nhận diện và giới hạn

- Match label không phân biệt hoa/thường; tại **hai đầu toàn cụm**, ký tự
  liền kề (nếu có) không được là chữ Unicode, số hoặc `_`, thay vì dùng
  `\b`. Cho phép dấu câu bên trong tên như `C++`, `C#`, `.NET`, `Node.js`;
  không bắt `SQL` trong `NoSQL` hoặc `Go` trong `Google`. Đối chiếu
  NFC/NFD tương đương bằng chuỗi so sánh chuẩn hóa kèm ánh xạ vị trí
  về **text gốc**, rồi kiểm span/biên trên gốc; không gọi
  `normalize_alias` và không trả offset của chuỗi chuẩn hóa (casefold
  cũng có thể làm đổi độ dài). Sắp xếp tie theo vị trí, cụm dài hơn thắng
  overlap; validate toàn bộ nhãn trước khi quét và raise `ValueError`
  fail-closed nếu có nhãn trùng sau NFC + casefold, kể cả khác dạng
  Unicode/hoa thường. Không tự chọn một nhãn.
- Polarity dựa trên mẫu Việt/Anh ngắn và ranh giới vế/mệnh đề như ví dụ
  trên; không áp dụng phủ định ở câu khác hoặc cho mọi mention trên trang.
  Quy tắc công khai, nhỏ, có test, không cam kết xử lý mọi cấu trúc CV.
- Không trích xuất từ header/footer nguồn khác, tên tệp, URL hoặc metadata.
  Text từ PDF nhiều cột có thể không đúng thứ tự đọc; giữ locator trang và
  ghi trạng thái/giới hạn cho người review.
- Quy tắc nguồn riêng tư của project giữ nguyên: không log text, token,
  đường dẫn hoặc trả lỗi parser; không ghi ra file ngoài vùng test tạm.

## Nghiệm thu và bằng chứng

- Test CV text/PDF nhiều trang và JD text kiểm span nguyên gốc, locator,
  source revision/hash nhất quán với nội dung; text manual đã `.strip()`
  khi lưu, NFC/NFD; không trộn scope/phiên bản.
- Test phủ định có liên từ/vế đối lập, chưa chắc chắn, biên chữ/số/`_`,
  nhãn có dấu câu, overlap, nhãn trùng NFC + casefold fail-closed,
  nhãn unknown đúng mẫu trực tiếp và trường hợp không có candidate/mention.
- Test PDF scan/no text, nguồn blocked/inactive/wrong kind/usage_policy
  không hợp lệ, JD URL chỉ metadata, file đổi/hash sai, PDF parse lỗi an
  toàn và `reason_code` tương ứng; kết quả không tạo row/file mới.
- Dùng fixture tổng hợp có quyền sử dụng và rubric
  `evaluation/rubric.md` để tham chiếu. `starter-v1` chỉ minh họa, không
  tune/khẳng định benchmark hoặc đạt metric chưa đo; held-out còn để sau.

## Quyết định còn lại cho kế hoạch triển khai

- Chốt giới hạn số nhãn và chiều dài chuỗi/đoạn phù hợp 1 MiB manual,
  100 trang/2 MiB PDF để tránh regex quá tốn tài nguyên; chọn ngưỡng có test.
- Chọn tập mẫu trực tiếp và polarity Việt/Anh đầu tiên trong plan từ rubric
  và fixture tổng hợp, không tự mở rộng thành từ điển toàn diện.
- Cần mô tả rõ `candidate_version` là key nguồn caller pin, không suy được
  tính hợp lệ của corpus chỉ từ chuỗi nhãn; nguồn ứng viên được kiểm quyền/
  phạm vi trước khi cấp cho service ở task kết nối sau.
