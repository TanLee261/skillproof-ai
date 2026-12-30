# Quy trình phát triển

Quy tắc hiện hành được duy trì tại [AGENTS.md](../AGENTS.md). Tài liệu này thay thế quy trình hybrid Spec Kit bắt buộc trước đây; không duy trì thêm một bộ quy tắc song song.

- **SIMPLE:** triển khai trực tiếp, kiểm tra và báo cáo; không tạo Spec/Plan riêng.
- **MEDIUM:** phân tích dependencies, kế hoạch ngắn nếu cần, skill phù hợp, TDD cho business logic và verification; không bắt buộc file Spec/Plan.
- **COMPLEX:** brainstorming → Feature Spec → người dùng duyệt → writing-plans → người dùng duyệt Implementation Plan → triển khai/TDD → Code Review → Verification.

Roadmap ở [project_plan.md](project_plan.md); yêu cầu/ngưỡng nghiệm thu ở [project_requirements.md](project_requirements.md). Feature Spec/Plan cần thiết nằm trong `docs/superpowers/specs/` và `docs/superpowers/plans/`. Tái sử dụng thiết kế đã duyệt, không tạo tài liệu cho từng subtask nhỏ.

Các file `.specify/`, command Spec Kit, helper checklist và tài liệu workflow cũ được giữ để bảo toàn lịch sử nhưng không còn là quy trình đang áp dụng. Không chạy hoặc cài lại Spec Kit để thực hiện công việc mới. Spec/plan lịch sử không thay thế quy tắc hiện hành trong AGENTS.md.
