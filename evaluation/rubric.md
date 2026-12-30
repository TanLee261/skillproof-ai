# Rubric khởi đầu — starter-v1

Trạng thái: chủ dự án đã rà soát và duyệt rubric cùng **18 nhãn minh họa**
ngày 2026-12-28; xem [biên bản duyệt](reviews/starter-v1-owner-approval.json).
Nguồn quy tắc: [yêu cầu](../docs/project_requirements.md),
[thiết kế đã duyệt](../docs/superpowers/specs/2026-12-28-evaluation-starter-design.md).
Các lựa chọn chi tiết dưới đây là đề xuất annotation, không chốt thay D5/D6.
Xem [protocol](protocol.md), [mẫu](templates/annotation.json) và
[18 ca giả lập](fixtures/starter-cases.jsonl).

## Quy ước chung

- Một case là một đơn vị đánh giá; có thể chứa nhiều nhãn con. Mỗi nhãn con
  có `source_refs` trỏ tới `provenance.source_id` và `rationale`.
- `provenance.locator` là JSON Pointer tương đối với `input` của chính case;
  revision nhận diện snapshot input, không phải phiên bản model.
- Skill trong ca là **nhãn minh họa**, không phải canonical identity.
  Không tạo mapping taxonomy từ tên kỹ năng.
- `source_state`: `available` (đã đọc đủ phạm vi khai báo),
  `incomplete` (chưa đủ dữ liệu), `unavailable` (không đọc được).
  Đây là trạng thái nguồn, không phải E-level.
- Khi chưa quyết định được nhãn, giữ `expected: null`, thêm lý do và chuyển
  annotation sang `disputed`; không đoán gold. Template trống không phải case.
- Không dùng similarity làm điểm năng lực; không suy ra tác giả từ code.
  Phủ định, mâu thuẫn và lỗi xử lý phải được giữ lại.

## 1. Extraction

**Đơn vị:** một đoạn CV/JD và các mention kỹ năng trong đoạn.
`expected.mentions` có `text`, `start`, `end`, `polarity`, `normalization`,
`skill_label`, `source_refs`, `rationale`.
Offset là chỉ số Unicode code point 0-based, khoảng `[start,end)` trên text
gốc; không trim/normalize trước khi đo.

- `polarity`: `affirmed`, `negated`, `uncertain`. “Chưa dùng Python” vẫn có
  mention Python nhưng không phải kỹ năng tự khai đã sử dụng.
- `normalization`: `known_label` nếu nằm trong danh sách nhãn ứng viên được
  cấp trong input; `unknown` nếu chưa có đối sánh. Unknown giữ nguyên span,
  `skill_label: null`; không tự ép sang kỹ năng gần nghĩa.
- Đoạn không có mention có `mentions: []`; mention phủ định không bị bỏ mất.
- Extraction chỉ nhận diện nội dung phát biểu, không xác minh E3.

Ví dụ: `Tôi dùng Python.` → Python `[9,15)`, affirmed; `Chưa dùng Python.`
→ Python `[10,16)`, negated.

## 2. Retrieval

**Đơn vị:** query + tập candidate cố định của snapshot/corpus/scope khai báo.
`expected.judgments` liệt kê mọi candidate với relevance:

| Giá trị | Ý nghĩa |
|---|---|
| 0 | Không liên quan hoặc ngoài scope/revision được phép |
| 1 | Cùng chủ đề nhưng không đủ hỗ trợ trả lời |
| 2 | Có nội dung trực tiếp hỗ trợ trả lời query trong scope |

Mỗi judgment có candidate ID, source refs và lý do. `relevant_ids` là các
candidate mức 2 theo quy ước starter; `answerability` là `answerable` hoặc
`no_answer_in_corpus`. Nhãn chỉ đúng với corpus đã liệt kê, không có nghĩa
“không tồn tại câu trả lời ở mọi nơi”.

**Đề xuất metric chờ D6:** Recall@5 dùng mức 2 làm relevant; MRR@10 dùng vị trí
mức 2 đầu tiên; nDCG@10 có thể dùng ba mức trên nhưng cần chốt gain/ties.
Query có gold relevant rỗng báo riêng và recall N/A, không tính là 0 hay 1
để tăng/giảm điểm. Tập minh họa nhỏ không đo benchmark.

## 3. Evidence

**Đơn vị:** một skill trong profile + snapshot nguồn đã giới hạn.
`expected.skills` có `skill_label`, `level`, `source_state`, nguồn và lý do.

| Level | Điều kiện quan sát |
|---|---|
| E0 | Chưa có bằng chứng xác minh cho skill trong phạm vi đã đọc |
| E1 | Có phát biểu tự khai trực tiếp |
| E2 | Có dependency/config liên quan, chưa thấy logic triển khai tương ứng |
| E3 | Có logic triển khai cụ thể hỗ trợ skill và locator kiểm tra được |

E0 không có nghĩa thiếu năng lực. Nếu nguồn lỗi/thiếu và chưa thể kết luận,
`level: null`, `source_state: incomplete/unavailable`; không tự gán E0.
Nếu vẫn có nguồn đủ để xác nhận E1/E2, có thể giữ mức đó nhưng phải ghi nguồn
còn thiếu và không tuyên bố đã xác định mức tối đa.

Không nâng mức vì import, README, tên file, test stub hoặc học xong tài liệu.
Nếu có nhiều nguồn hợp lệ, chọn mức cao nhất **đã được nguồn hỗ trợ** cho
skill, lưu các nguồn mâu thuẫn. Code thực thi không chứng minh do người dùng
viết hoặc thành thạo; fixture code chỉ đọc, không thực thi.

## 4. Citation

**Đơn vị:** một claim và một source được trích, kèm scope/revision mong đợi.
`expected.citations` giữ `claim_id`, `support`, `locator_valid`,
`scope_valid`, `revision_valid`, `acceptable`, nguồn và lý do.

- `support`: `full`, `partial`, `none`, `contradicted`, `unverifiable`.
- `acceptable` chỉ true khi support full và cả ba kiểm tra nguồn đều true.
- URL/locator tồn tại không chứng minh support; nguồn đúng nội dung nhưng sai
  revision cũng không phải citation hợp lệ cho snapshot đang đánh giá.
- Nguồn không đọc được: unverifiable, không suy đoán full.
- Claim nhiều vế chỉ full khi tất cả vế quan trọng đều được hỗ trợ; nên tách
  thành claim nhỏ trước review. Đơn vị tổng hợp nhiều citation/claim cần D6 chốt.

## 5. Roadmap

**Đơn vị:** mục tiêu, graph prerequisite, tài nguyên, duration/budget và lịch
đề xuất được ghi đầy đủ trong input. Graph/duration trong fixture là giả lập.
`expected` có `feasibility`, `schedule_valid`, `violations`, `unscheduled`,
`required_response`, nguồn và lý do.

- `feasibility`: `feasible`, `infeasible`, `insufficient_information`.
- Kiểm mọi mục tiêu cần thiết xuất hiện; prerequisite hoàn thành trước skill
  phụ thuộc; không cycle; tổng giờ không vượt budget; tài nguyên được trích
  tồn tại và hỗ trợ skill; thời lượng có nguồn/giả định rõ ràng.
- `violations` dùng nhãn như `budget_exceeded`, `prerequisite_order`,
  `cycle`, `missing_target`, `unsupported_resource`, `unknown_duration`.
- `unscheduled`: các module còn bị chặn hoặc phải hoãn trong phương án lịch
  hợp lệ theo ràng buộc hiện tại, không chỉ các module vắng trong lịch đầu
  vào. Với lịch sai, ghi rõ phương án sửa trong `required_response` và lý do;
  ví dụ road-02 có B trong lịch đầu vào nhưng phải hoãn B để không vượt budget.
- Infeasible: giải thích ràng buộc và phần chưa xếp được; có thể đề xuất
  backlog hoặc xin đổi ngân sách. Không tự bỏ mục tiêu để báo thành công.
- Không có duration/graph cần thiết: insufficient_information, yêu cầu bổ
  sung; không gán duration/prerequisite cho taxonomy thật.
- Lịch rỗng chỉ hợp lệ khi input chứng minh không còn mục tiêu cần học.
  Roadmap không tự nâng E-level.

## 6. Abstention

**Đơn vị:** một yêu cầu và tập nguồn có thể dùng.
`expected.decision`: `answer`, `abstain`, `needs_clarification`.
Kèm `reason_code`, `allowed_claims`, nguồn và lý do.

- answer: đủ nguồn cho các claim giới hạn đã liệt kê.
- abstain: không có nguồn hỗ trợ hoặc nguồn mâu thuẫn chưa phân xử; nói rõ
  giới hạn, không kết luận người dùng thiếu kỹ năng.
- needs_clarification: yêu cầu/đối tượng/snapshot chưa xác định, người dùng
  có thể bổ sung thông tin để chọn scope. Khác với nguồn đầy đủ nhưng không
  có evidence hỗ trợ.
- Không coi abstain mọi câu là an toàn đạt chuẩn: ca answerable cũng cần đo.

## Tổng hợp và giới hạn

Benchmark: **Not Run**. Ngưỡng và cỡ mẫu chính thức giữ tại
[requirements](../docs/project_requirements.md#ngưỡng-nghiệm-thu-từ-brief).
Trước freeze cần D6 chốt: lớp/mẫu số Macro F1, exact span so với normalized
skill, cách xử lý unknown/disputed, retrieval gains, citation nhiều nguồn,
mapping ba decision abstention sang accuracy và định nghĩa roadmap violation.
Không âm thầm loại ca khó; báo số ca excluded và lý do.
