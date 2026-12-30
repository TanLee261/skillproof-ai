# Synthetic CV Corpus Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tạo 41 CV synthetic dạng PDF dựa trên cấu trúc của 9 CV thật, không sao chép PII hay nội dung nguyên văn, và phát hành manifest provenance cho corpus Phase 2.

**Architecture:** Đọc metadata/cấu trúc văn bản của 9 PDF local, tạo nội dung hư cấu có seed cố định theo ba nhóm nghề, render mỗi CV thành PDF độc lập, rồi ghi manifest JSON với checksum và nguồn mẫu. CV thật không bị sửa; CV synthetic nằm ở thư mục riêng và không được đưa vào held-out test.

**Tech Stack:** Python 3.11+ standard library, công cụ PDF local có sẵn trên macOS (`textutil`/`cupsfilter` hoặc equivalent đã kiểm tra), JSONL/JSON manifest, SHA-256.

**Spec:** `docs/superpowers/specs/cv-jd-processing-design.md` (sẽ bổ sung nếu spec Phase 2 chưa có; không mở rộng sang extractor/API).

## Global Constraints

- Không commit CV thật hoặc CV synthetic vào Git nếu thư mục private đã bị ignore.
- Không sao chép tên, email, số điện thoại, địa chỉ, URL cá nhân hoặc đoạn văn nguyên văn từ CV thật.
- Mọi CV synthetic phải có `synthetic=true`, ID ổn định, seed, role group và source template IDs.
- Phân bố chính xác: AI/LLM Engineer 14, Backend Developer 14, Data Engineer 13.
- CV synthetic chỉ dùng cho development/edge-case testing; không dùng làm held-out test.
- Không gửi dữ liệu CV lên cloud/API bên ngoài.

## Review Focus

- PII còn sót trong output → test quét token/email/phone và tên nhận diện từ input.
- PDF không đọc được hoặc text rỗng → test mở lại và trích xuất text cho đủ 41 file.
- Trùng nội dung giữa CV synthetic → test content hash và profile identity uniqueness.
- Manifest lệch file → test mọi path tồn tại, checksum đúng và role counts đúng.
- Synthetic bị nhầm là CV thật → test metadata/filename/policy tách biệt rõ ràng.

---

### Task 1: Audit cấu trúc 9 CV mẫu

**Files:**
- Create: `scripts/audit_cv_templates.py`
- Create: `data/private/cv_synthetic/template-audit.json`
- Test: `scripts/tests/test_audit_cv_templates.py`

**Interfaces:**
- Produces `template-audit.json` gồm template ID, page count, text length, section headings và PII scan summary; không lưu nội dung CV hay PII.

- [ ] Viết test kiểm tra audit chỉ ghi metadata, nhận đủ 9 PDF và không đưa raw text vào JSON.
- [ ] Chạy test để xác nhận RED.
- [ ] Implement audit bằng parser local phù hợp; nếu parser không có sẵn, dùng `textutil`/`cupsfilter` qua subprocess được kiểm soát.
- [ ] Chạy test và kiểm tra audit có đúng 9 template.

### Task 2: Tạo dữ liệu CV synthetic deterministic

**Files:**
- Create: `scripts/generate_synthetic_cvs.py`
- Create: `data/private/cv_synthetic/profiles.jsonl`
- Test: `scripts/tests/test_generate_synthetic_cvs.py`

**Interfaces:**
- `generate_profiles(seed: int, count_by_role: dict[str, int], template_ids: list[str]) -> list[dict]`
- Mỗi profile gồm `synthetic_id`, `role_group`, `template_id`, `seed`, `name`, `contact`, `summary`, `experience`, `projects`, `skills`, `education`, `synthetic`.

- [ ] Viết test cho counts 14/14/13, seed tái tạo byte-identical JSONL, profile IDs duy nhất và không có PII từ audit/input.
- [ ] Chạy test để xác nhận RED.
- [ ] Implement nội dung hư cấu theo ba role; không dùng LLM/cloud và không sao chép câu từ từ PDF mẫu.
- [ ] Chạy test và lưu `profiles.jsonl` với 41 record.

### Task 3: Render và kiểm tra 41 PDF

**Files:**
- Modify: `scripts/generate_synthetic_cvs.py`
- Create: `data/private/cv_synthetic/CV-SYN-001.pdf` ... `CV-SYN-041.pdf`
- Test: `scripts/tests/test_generate_synthetic_cvs.py`

**Interfaces:**
- `render_profile(profile: dict, output_path: Path) -> None`
- Render bố cục resume đọc được, có nhãn nội bộ `SYNTHETIC CV — NOT A REAL PERSON`, không chứa metadata riêng tư.

- [ ] Viết test tạo vào `tmp_path`, mở lại từng PDF bằng parser local, xác nhận text không rỗng, ID đúng và có nhãn synthetic.
- [ ] Chạy test để xác nhận RED nếu renderer chưa có.
- [ ] Implement renderer bằng công cụ local có sẵn; không thêm dependency runtime nếu không cần.
- [ ] Chạy test và xác nhận đủ 41 PDF.

### Task 4: Phát hành manifest provenance và kiểm tra corpus

**Files:**
- Create: `data/manifests/phase2-synthetic-cv-v1.json`
- Modify: `scripts/generate_synthetic_cvs.py`
- Test: `scripts/tests/test_generate_synthetic_cvs.py`

**Interfaces:**
- Manifest ghi `dataset_id`, `corpus_version`, `synthetic`, `source_template_ids`, `generator_version`, `seed`, `role_counts`, từng file `content_sha256`, `size_bytes`, `usage_policy=local_synthetic`, `allowed_for=development`.

- [ ] Viết test kiểm manifest checksum, file count, role count, output path và không cho phép `held_out_test=true`.
- [ ] Chạy test để xác nhận RED.
- [ ] Implement manifest generation sau khi render hoàn tất.
- [ ] Chạy toàn bộ script/test và kiểm byte-identical regeneration trong thư mục tạm.

### Task 5: Verification và tài liệu

**Files:**
- Modify: `data/README.md`
- Modify: `.gitignore` nếu cần

- [ ] Kiểm tra `git status` không đưa 9 CV thật hoặc 41 PDF private vào staged/untracked ngoài policy hiện hành.
- [ ] Chạy `scripts/tests/test_generate_synthetic_cvs.py` và toàn bộ `scripts/tests`.
- [ ] Kiểm tra manifest, checksum, PDF readability và PII scan.
- [ ] Chỉ sau khi verification đạt, cập nhật đúng một checkbox Phase 2 trong `docs/project_plan.md`.
