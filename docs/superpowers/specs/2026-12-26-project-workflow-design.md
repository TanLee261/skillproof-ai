# Thiết lập quy trình dự án

## Phạm vi đã duyệt

Thiết lập mục tiếp theo của Phase 0: project_plan.md, AGENTS.md, Spec Kit và
Superpowers. Không triển khai môi trường backend/frontend hoặc các task khác.
Không sửa cấu hình toàn máy, tự commit hoặc publish.

## Phân vai

- `docs/project_plan.md`: roadmap và trạng thái task; sau khi hoàn thành chỉ
  gạch mục tương ứng, không bổ sung báo cáo vào roadmap.
- `docs/project_requirements.md`: nguồn yêu cầu và nghiệm thu cấp dự án hiện có;
  giữ nguyên các REQ và quyết định còn mở.
- Spec Kit: constitution, đặc tả yêu cầu từng feature và acceptance checklist.
  Đặc tả feature tham chiếu REQ trong tài liệu hiện có, không sao chép toàn bộ.
- Superpowers: thiết kế kỹ thuật, implementation plan, triển khai và verify.
  Không chạy thêm luồng Spec Kit plan/tasks/implement tạo tài liệu trùng vai.
- `AGENTS.md`: hướng dẫn ngắn ở root, trỏ tới nguồn chính và quy trình.

## Phương án

Chọn tích hợp Spec Kit với OpenCode ở phạm vi project, dùng CLI trong môi
trường cô lập nếu cần. Superpowers đã có trong phiên hiện tại nên không cài lại
hoặc sửa global config. Không chọn hai workflow đầy đủ song song vì sẽ sinh
hai bộ plan/tasks; không chỉ viết hướng dẫn thay cho cài đặt rồi báo hoàn tất.

## Kiểm chứng và giới hạn

- Kiểm tra phiên bản CLI và integration OpenCode chính thức trước khi init.
- Kiểm tra file sẽ sinh trong staging directory trước khi đưa vào workspace,
  không ghi đè tài liệu có sẵn.
- Chỉ giữ hoặc tùy biến entry point phù hợp phân vai đã duyệt; ghi rõ phần tùy
  biến local, không trình bày như hành vi mặc định của upstream.
- Constitution phải giữ local-first, static-only, scope/version, citation,
  quyền dữ liệu và yêu cầu bằng chứng kiểm thử.
- Xác minh file/link/template, CLI và tính sẵn có của Superpowers; không coi
  việc có file skill là bằng chứng đã chạy thành công toàn bộ workflow.
- Nếu thiếu dependency hoặc không tải được công cụ, ghi blocker và không
  gạch hoàn thành.

## Hiện trạng khảo sát

- Có roadmap, requirements và repository_conventions; chưa có AGENTS.md hoặc
  `.specify` trong workspace.
- `opencode` có trên PATH; `specify`, `uv`, `uvx` không có trên PATH.
- Superpowers đang được harness cung cấp và đã gọi được skill.
- Đã đối chiếu hướng dẫn chính thức:
  https://opencode.ai/docs/rules và
  https://github.com/github/spec-kit/blob/main/README.md.
