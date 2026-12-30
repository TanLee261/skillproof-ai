# SkillProof AI Constitution

## I. Yêu cầu có nguồn và phê duyệt

Design Brief và `docs/project_requirements.md` giữ nguồn nghiệp vụ, REQ-01–17,
ngưỡng nghiệm thu và D1–D8 còn mở. Không coi đề xuất là quyết định đã chốt;
không dùng SADD trống làm nguồn. Thay đổi phạm vi hoặc ngưỡng phải được chủ
dự án duyệt, không hạ ngưỡng để báo đạt.

## II. Local-first và quyền dữ liệu

Không gửi CV/code riêng tư lên cloud mặc định. Không đưa secret hoặc dữ liệu
cá nhân vào Git, prompt cloud, log hoặc fixture. Chỉ dùng nguồn có quyền sử
dụng, lưu provenance và rà soát license trước ingestion.

## III. Static-only và evidence có giới hạn

Không thực thi code repository; pin commit và giữ locator. Evidence E0–E3
không chứng minh năng lực hay tác giả. Thiếu evidence không đồng nghĩa thiếu
kỹ năng; thiếu nguồn đáng tin thì abstain. Citation phải hỗ trợ trực tiếp
claim; LLM chỉ diễn giải facts đã kiểm chứng và có fallback.

## IV. Scope và version xuyên hệ thống

Mọi truy xuất kiểm scope/version/locator. Snapshot confirmed bất biến;
retry idempotent; validate index mới trước activate và lỗi giữ bản ổn định.
Xóa hồ sơ phải bao phủ dữ liệu liên quan, kể cả file, SQL, vector và cache.

## V. Kiểm chứng trước hoàn thành

Hành vi mới/sửa lỗi dùng test-first, chạy kiểm tra phù hợp trước đánh dấu
hoàn thành. Ghi lệnh, kết quả và giới hạn thực tế; không biến Not Run thành
Pass. Benchmark tách dev/test, freeze test và ghi cấu hình.

## Quy trình và nguồn chính

Spec Kit quản lý `specs/<feature>/spec.md` và acceptance checklist; tham
chiếu REQ thay vì sao chép tài liệu yêu cầu cấp dự án. Superpowers quản lý
thiết kế kỹ thuật trong `docs/superpowers/specs/`, kế hoạch thực thi trong
`docs/superpowers/plans/`, triển khai và verify.

Không chạy luồng Spec Kit plan/tasks/implement/converge song song. Không
tự động đi theo handoff kỹ thuật trong command upstream. Chi tiết tại
`docs/development_workflow.md`; quy tắc tác nhân tại `AGENTS.md`.

## Governance

Đây là cách phân vai đã được chủ dự án duyệt. Thay đổi nguyên tắc phải ghi
lý do, cập nhật tài liệu liên quan và xin duyệt. Không sửa cấu hình toàn máy,
tự commit, push, publish hoặc chọn license khi chưa được yêu cầu.

**Version**: 1.0.0 | **Ratified**: 2026-12-26 | **Last Amended**: 2026-12-26
