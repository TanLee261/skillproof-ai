# Repository Configuration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Hoàn thiện `.gitignore` và `.env.example` an toàn cho phát triển local.

**Architecture:** Quy tắc Git theo loại artifact và thư mục runtime; template môi trường ghi rõ cấu hình dự kiến, chưa có ứng dụng đọc.

**Tech Stack:** Git, dotenv template, Python stdlib để kiểm chứng.

**Spec:** `docs/superpowers/specs/2026-12-26-repository-config-design.md`

## Global Constraints

- Không tạo `.env` thật, cài dependency hoặc tự commit.
- Không làm các task Phase 0 khác.
- Credential/token để trống; cloud tắt, host loopback.
- Chỉ thay đúng dòng hoàn thành trong roadmap sau verify.

## Review Focus

- Env lồng nhau bị lộ: kiểm `.env`, `backend/.env.local`.
- Bỏ qua nhầm nguồn: kiểm `.env.example`, source, lockfile và manifest.
- Dữ liệu nhạy cảm: kiểm các thư mục runtime nêu trong spec.
- Template gây hiểu nhầm: ghi chưa có code tiêu thụ, không chứa secret thật.
- Quy tắc quá rộng: giữ fixture hợp lệ và tài liệu nguồn.

---

### Task 1: Cấu hình và kiểm chứng

**Files:** Sửa `.gitignore`, `.env.example`; sau verify sửa đúng dòng task trong `docs/project_plan.md`.

**Interfaces:** Không thay contract ứng dụng; các biến môi trường là đề xuất cho task setup tiếp theo.

- [ ] Chạy ma trận `git check-ignore --no-index` trước thay đổi: xác nhận env/runtime hiện chưa bị bỏ qua.
- [ ] Viết `.gitignore` theo spec; không bỏ qua toàn bộ data/evaluation hoặc đuôi tài liệu.
- [ ] Viết `.env.example`, chú thích mục đích, credential trống và trạng thái dự kiến.
- [ ] Kiểm chứng lại ma trận ignored/retained, key không trùng, host loopback, cloud off và credential trống bằng Python stdlib; chạy suite scripts hiện có.
- [ ] Rà soát phạm vi, ghi bằng chứng trong plan và gạch đúng task roadmap; không commit.
