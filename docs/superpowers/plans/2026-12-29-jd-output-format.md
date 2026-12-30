# JD Structured Output Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Mở rộng crawler để tạo file JD có phần metadata/header và nội dung section rõ ràng như mẫu LinkedIn đã cung cấp.

**Architecture:** Crawler giữ nguyên việc kiểm tra robots và provenance, nhưng nhận metadata tùy chọn theo URL từ JSON. Formatter đặt metadata ở đầu file, thêm source note và sau đó giữ nội dung HTML đã làm sạch. Các trường không được cung cấp không được tự suy đoán.

**Tech Stack:** Python 3.11+ standard library, `HTMLParser`, JSONL.

**Spec:** `data/private/jd_raw/batch-2026-12-28/linkedin-applied-ai-engineer-intern-4494808609.txt`

## Global Constraints

- Không tự bịa company, location, employment type hoặc work arrangement.
- Metadata không có trong JSON phải ghi `Unknown` hoặc bỏ qua, không suy luận.
- Giữ URL nguồn, thời điểm thu thập và permission status.
- Không thay đổi robots, delay hoặc privacy policy hiện tại.
- Nội dung raw vẫn lưu local; manifest vẫn giữ checksum của output cuối.

## Review Focus

- Metadata thiếu một phần → header vẫn hợp lệ và ghi `Unknown`.
- URL không có metadata → output cũ vẫn hoạt động.
- Ký tự Unicode/emoji trong metadata → output UTF-8 không lỗi.
- Nội dung HTML rỗng sau lọc → không tạo file giả.
- Metadata URL không khớp URL crawl → không áp dụng nhầm metadata.

---

### Task 1: Thêm metadata header và formatter

**Files:**
- Modify: `scripts/crawl_jd.py`
- Modify: `scripts/tests/test_crawl_jd.py`

**Interfaces:**
- `format_jd_text(url: str, body: str, metadata: dict | None) -> str`
- `crawl_url(..., metadata: dict | None = None) -> dict`
- CLI thêm `--metadata PATH`.

- [x] Viết test cho header giống mẫu: title, company, location, work arrangement, employment type, source và URL.
- [x] Viết test metadata thiếu và URL không có metadata.
- [x] Chạy test để xác nhận RED.
- [x] Implement formatter và truyền metadata từ `crawl_urls`/CLI.
- [x] Chạy test để xác nhận GREEN.

### Task 2: Verification

**Files:**
- Modify: `data/README.md`
- Create: `data/private/jd_metadata.example.json`

- [x] Thêm ví dụ metadata và lệnh chạy vào README.
- [x] Chạy `--help`.
- [x] Chạy test crawler và toàn bộ suite.
- [x] Chạy dry-run với metadata example, xác nhận không tạo raw file.
