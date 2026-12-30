# Evaluation Starter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Chuẩn bị rubric, mẫu nhãn và 18 ca giả lập có provenance, chia dev/test.

**Architecture:** Artifact local trong `evaluation/`, độc lập smoke test hiện có.
Markdown mô tả quy tắc; JSON/JSONL biểu diễn mẫu và ca. Kiểm tra dữ liệu bằng
Python standard library; chưa xây framework đánh giá sản phẩm.

**Tech Stack:** Markdown, JSON, JSONL; Python standard library để kiểm chứng.

**Spec:** `docs/superpowers/specs/2026-12-28-evaluation-starter-design.md`

## Global Constraints

- Không thêm dependency.
- Benchmark vẫn `Not Run`.
- Không thêm scorer, pipeline, API hoặc database schema trong task này.
- Không dùng bộ minh họa để tuyên bố đạt ngưỡng chất lượng sản phẩm.
- Nhãn mơ hồ được giữ chờ phân xử; không tự đưa nhãn AI vào gold set.
- Không tự commit; giữ công việc hiện có.

## Review Focus

- Cùng profile hoặc repo lineage ở hai split: phải bị phát hiện khi kiểm manifest.
- Nhãn do AI tạo có reviewer giả hoặc trạng thái gold: kiểm tất cả ca pending.
- Locator sai/revision thiếu: resolve JSON Pointer trên input của từng ca.
- Evidence E0 bị lẫn với lỗi thiếu dữ liệu: rà soát rubric và ca thiếu nguồn.
- Roadmap không khả thi bị coi là pass do lịch rỗng: kiểm ca infeasible có
  lý do và danh sách chưa xếp; không ghi kết quả chạy sản phẩm.

---

### Task 1: Rubric và hướng dẫn review

**Files:**
- Create: `evaluation/rubric.md`
- Create: `evaluation/protocol.md`

**Interfaces:**
- Consumes: design đã duyệt và bảng ngưỡng trong project requirements.
- Produces: rubric version `starter-v1`, quy tắc nhãn của sáu task:
  `extraction`, `retrieval`, `evidence`, `citation`, `roadmap`, `abstention`.

- [x] Viết rubric: đơn vị gán nhãn, nhãn hợp lệ, quy tắc quyết định, trường hợp
  biên và ví dụ cho từng task. Extraction giữ span/negation/unknown;
  retrieval giữ relevance theo candidate và expected evidence;
  evidence phân loại theo skill, có E0–E3 và tình trạng nguồn;
  citation chấm từng claim-source; roadmap ghi constraint violations;
  abstention phân biệt answer/abstain/needs clarification.
- [x] Viết protocol: nguồn và quyền dùng, tác giả nhãn, reviewer thật, bất đồng,
  chia thành phần profile/lineage, bổ sung ca, freeze với checksum, quản lý
  revision. Một developer có thể tự review nhưng không ghi là review độc lập.
- [x] Đối chiếu thủ công ngưỡng/cỡ mẫu với requirements; dẫn chiếu thay vì thay
  đổi ngưỡng. Đánh dấu định nghĩa metric chi tiết là đề xuất chờ D6.

### Task 2: Biểu mẫu, ca giả lập và manifest

**Files:**
- Create: `evaluation/templates/annotation.json`
- Create: `evaluation/fixtures/starter-cases.jsonl`
- Create: `evaluation/manifests/starter-v1.json`

**Interfaces:**
- Consumes: rubric `starter-v1`.
- Produces: case với `case_id`, `task`, `rubric_version`, `profile_ids`,
  `repo_lineage_ids`, `input`, `expected`, `provenance`, `annotation`.
  Provenance chứa `source_id`, `revision`, `locator` trỏ vào input.
  Annotation có `author`, `reviewer`, `status`, `rationale`.
  Manifest có `status`, `cases_path`, `splits.dev`, `splits.test`;
  mỗi split chứa case IDs; mọi ca thuộc đúng một split.

- [x] Tạo mẫu JSON với placeholder rõ ràng; expected có hướng dẫn riêng cho
  sáu task, không nhầm mẫu trống với một ca đã được gán nhãn.
- [x] Tạo 18 ca tự chứa input, ba ca mỗi task. Bao phủ negation/unknown skill,
  retrieval không có đáp án, E0–E3, citation sai revision hoặc không hỗ trợ,
  roadmap vượt ngân sách/cycle và abstention khi thiếu hay mâu thuẫn nguồn.
  Ghi nhãn tác giả `ai_assistant`, reviewer null, status `pending_review`.
- [x] Tạo manifest draft chia dev/test; thêm ca có cùng profile hoặc lineage
  trong cùng split để thể hiện cách nhóm. Ghi test là illustrative, không phải
  holdout nghiệm thu; không khai benchmark result.
- [x] Kiểm JSON/JSONL parse được; ID duy nhất; đủ 18 ca và sáu task; mọi locator
  resolve được; không có ca mất split hoặc thuộc cả hai split.

### Task 3: Kiểm chứng và cập nhật tiến độ

**Files:**
- Modify: `evaluation/README.md` (thêm mục bộ khởi đầu, giữ nội dung smoke)
- Modify: `docs/project_plan.md` (chỉ checkbox và ghi chú task này)
- Modify: `docs/project_requirements.md` (link artifact, giữ ngưỡng và D5/D6)

**Interfaces:**
- Consumes: artifact Tasks 1–2.
- Produces: hướng dẫn sử dụng và kết quả kiểm chứng thực tế trong báo cáo task.

- [x] Chạy kiểm bằng `backend/.venv/bin/python -` với standard library:
  parse JSON/JSONL, đối chiếu manifest, kiểm disjoint profile/lineage giữa
  splits, resolve locator, kiểm pending/null reviewer và đủ nhãn E0–E3.
  Assertion failure là lỗi; chỉ báo đạt khi mọi assertion qua.
- [x] Rà soát thủ công ca thiếu dữ liệu, ca infeasible và nhãn kỳ vọng theo
  rubric; xác nhận không có tuyên bố năng lực, tác giả code hoặc gold review.
- [x] Kiểm các Markdown relative links tồn tại, whitespace và phạm vi file.
  Không chạy model/DB vì không đổi hành vi sản phẩm.
- [x] Sau kiểm chứng, cập nhật README, checkbox roadmap và link requirements;
  kiểm lại link của phần sửa. Báo chính xác các kiểm đã chạy và giới hạn
  pending human review; không báo benchmark đã pass.

## Self-review

Kế hoạch bao phủ năm nhóm rubric cùng abstention, nguồn/người review,
ca đúng/sai/biên, split và freeze. Không có business logic mới nên không
thêm product tests chỉ để kiểm Markdown. Kiểm manifest/locator ở Task 3
bao phủ các rủi ro dữ liệu; review ngữ nghĩa giữ riêng với kiểm cú pháp.

## Execution ledger — 2026-12-28

- Chủ dự án duyệt kế hoạch và cách thực hiện inline.
- Pre-flight: Task 1 cung cấp rubric `starter-v1` cho Task 2; Task 3 kiểm
  đúng các trường case/manifest Task 2. Không có xung đột interface.
- Ruling: dùng branch hiện có `chore/project-workflow`, không tạo worktree
  hoặc commit vì repo chưa có commit và toàn bộ nền đang untracked;
  chỉ sửa đường dẫn trong kế hoạch. Rủi ro: cần review theo file, không có
  commit range riêng.
- Ruling: theo kế hoạch đã duyệt, kiểm artifact thay vì TDD sản phẩm; theo
  dõi tiến độ ngay tại đây thay cho helper phụ thuộc Git HEAD. Rủi ro:
  kiểm cú pháp không thay thế review nhãn bởi con người.
- Task 1: complete — rubric/protocol có sáu task; dẫn chiếu bảng ngưỡng gốc,
  ghi rõ các lựa chọn metric còn chờ D6, không sửa ngưỡng.
- Task 2: complete — 18 case, template và draft manifest. Lệnh
  `backend/.venv/bin/python -` (inline artifact assertions) exit 0:
  parse/IDs/counts/splits, provenance/locator, spans và E0–E3 đạt;
  toàn bộ nhãn pending_review, reviewer null.
- Task 3: complete — kiểm bằng `backend/.venv/bin/python -` exit 0:
  8 artifact files hợp lệ newline/whitespace, 20 local links tồn tại;
  link tiến độ/requirements hợp lệ; sáu ngưỡng chất lượng và Not Run giữ nguyên.
  Rà soát ca ev-03, road-02/03: nguồn lỗi không thành E0; infeasible có lý do
  và phần chưa xếp. Đã cập nhật riêng checkbox chuẩn bị rubric Phase 1.
- Product/model/DB tests: Not Run (chỉ thay tài liệu và fixture).
- Final artifact review: reviewer độc lập không phát hiện Critical/Important;
  xác nhận split, provenance, E0/nguồn lỗi và infeasible roadmap đúng phạm vi.
  Đây là AI artifact review, không phải human review để nâng nhãn thành gold.
- Final: minor (deferred): rubric chưa định nghĩa chung `unscheduled` cho
  lịch sai; road-02 đã giải thích tại ca rằng đây là module cần hoãn khi sửa
  lịch. Cần thống nhất cách diễn đạt khi người thật review rubric.
- Kết thúc trên `chore/project-workflow`, giữ toàn bộ file local; không commit,
  merge, push hoặc xóa workspace. Không có thay đổi hành vi sản phẩm.

### Owner review — 2026-12-28

- Chủ dự án xác nhận đã rà soát và “tôi duyệt hết”: rubric, 18 nhãn mẫu và
  định nghĩa `unscheduled`. Đã bổ sung định nghĩa chung vào rubric, giải quyết
  minor deferred ở trên.
- Phê duyệt được lưu riêng trong `evaluation/reviews/starter-v1-owner-approval.json`,
  pin checksum cases/rubric và danh sách case IDs. Giữ JSONL nguyên vẹn để
  bảo toàn lịch sử AI soạn nhãn; protocol mô tả trạng thái hiệu lực reviewed.
- Đây là duyệt bộ minh họa, không freeze benchmark hoặc chốt thay D5/D6.
