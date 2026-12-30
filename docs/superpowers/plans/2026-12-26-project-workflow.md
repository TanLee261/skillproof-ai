# Project Workflow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Thiết lập quy trình project local, không duy trì hai bộ spec/plan trùng vai.

**Architecture:** Spec Kit quản lý yêu cầu feature và acceptance; Superpowers quản lý thiết kế kỹ thuật và thực thi. AGENTS.md liên kết nguồn chính hiện có.

**Tech Stack:** Markdown, Spec Kit CLI, OpenCode, Superpowers.

**Spec:** `docs/superpowers/specs/2026-12-26-project-workflow-design.md`

## Global Constraints

- Không sửa cấu hình toàn máy, tự commit hoặc publish.
- Không triển khai các task Phase 0 khác.
- Giữ nguyên REQ và quyết định chưa chốt.
- Chỉ gạch mục roadmap sau verify thành công.

## Review Focus

- CLI thiếu: dùng môi trường cô lập, không báo cài thành công nếu bị chặn.
- Init đụng file người dùng: thử trong staging trước, đối chiếu danh sách file.
- Hai workflow trùng vai: kiểm tra entry point và tài liệu không yêu cầu chạy hai bộ plan.
- Link tài liệu hỏng: kiểm tra tất cả đường dẫn local mới thêm.
- Skill chỉ tồn tại trong phiên: ghi đúng phạm vi, không cam kết global portability.

---

### Task 1: Tích hợp Spec Kit local

**Files:** Tạo `.specify/` và integration project theo định dạng upstream đã xác minh; môi trường CLI cô lập trong `.specify/` nếu cần.

**Interfaces:** Nhận REQ hiện có; cung cấp constitution và entry point yêu cầu/acceptance cho Task 2.

- [x] Kiểm tra Python/pip và tài liệu cài đặt/integration OpenCode hiện hành.
- [x] Chọn release cụ thể, tạo môi trường CLI cô lập; không dùng global installer.
- [x] Chạy version/help, thử init trong staging và xem nội dung sinh ra trước khi áp dụng.
- [x] Đưa integration vào project không ghi đè file hiện có; soạn constitution theo spec.
- [x] Kiểm tra CLI, file integration và quyền dữ liệu; ghi lệnh tái lập và phiên bản thực tế.

### Task 2: Hướng dẫn và kiểm chứng quy trình

**Files:** Tạo `AGENTS.md`, `docs/development_workflow.md`; sửa đúng dòng task trong `docs/project_plan.md`.

**Interfaces:** Tham chiếu artifact thực tế của Task 1; cung cấp hướng dẫn cho phiên OpenCode tiếp theo.

- [x] Viết AGENTS.md: nguồn yêu cầu, phân vai, privacy, không tự commit, verify và không giả định lệnh build/test đã có.
- [x] Viết development_workflow.md: đường dẫn artifact, entry point đã kiểm tra, cách dùng không tạo plan trùng và giới hạn cài đặt local.
- [x] Kiểm tra link local, placeholder và xung đột hướng dẫn; xác minh Superpowers trong phiên, không tuyên bố đã chạy end-to-end.
- [x] Ghi bằng chứng kiểm tra vào development_workflow.md; chỉ khi đạt mới đánh dấu và gạch mục tương ứng trong roadmap.
- [x] Không commit vì chủ dự án chưa yêu cầu.
