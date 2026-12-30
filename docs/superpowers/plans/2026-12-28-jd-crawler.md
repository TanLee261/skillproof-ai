# JD Crawler Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tạo CLI local nhận danh sách URL JD, kiểm tra robots.txt, tải trang công khai có giới hạn tốc độ và ghi text/provenance vào corpus Phase 2.

**Architecture:** Một script Python độc lập đọc URL từ file, dùng `urllib` standard library để tránh thêm dependency, kiểm tra robots trước từng request, trích text HTML bằng `HTMLParser`, lưu file local và append JSONL manifest. URL bị chặn/lỗi được ghi manifest nhưng không tạo raw content.

**Tech Stack:** Python 3.11+, standard library (`urllib.robotparser`, `urllib.request`, `html.parser`, `argparse`, `hashlib`, `json`).

**Spec:** `docs/project_plan.md` Phase 2, mục “Tạo bộ CV giả lập và thu thập JD được phép sử dụng theo ba vai trò mục tiêu”.

## Global Constraints

- Không đăng nhập, vượt CAPTCHA, paywall, anti-bot hoặc robots.txt.
- Chỉ tải `http`/`https`; không truy cập file/local/network scheme khác.
- User-Agent phải định danh crawler local.
- Delay mặc định giữa các request là 2 giây; CLI cho phép tăng nhưng không giảm dưới 1 giây.
- Lưu raw text tại `data/private/jd_raw/<batch-name>/`.
- Ghi provenance tại `data/manifests/phase2-jd-collection-v1.jsonl`.
- Mặc định `permission_status=pending`, `usage_policy=local_review_only`, `allowed_for=[]`.
- Không tự gán role, Required/Preferred hoặc quyền sử dụng.

## Review Focus

- URL không hợp lệ hoặc scheme nguy hiểm → từ chối trước network request.
- robots.txt chặn URL → ghi `robots_denied`, không tạo raw file.
- HTTP lỗi/timeouts → ghi lỗi an toàn, tiếp tục URL kế tiếp.
- HTML có script/style hoặc text rỗng → loại phần không phải nội dung và ghi `empty_content` nếu không còn text.
- Chạy lại cùng batch → không ghi đè raw file ngoài ý muốn; dùng tên ổn định và ghi checksum/idempotent status.

---

### Task 1: Xây core crawler và CLI

**Files:**
- Create: `scripts/crawl_jd.py`
- Create: `scripts/tests/test_crawl_jd.py`

**Interfaces:**
- `crawl_url(url: str, output_dir: Path, manifest_path: Path, *, user_agent: str, delay_seconds: float) -> dict`
- `crawl_urls(urls: Iterable[str], batch_name: str, root: Path, *, delay_seconds: float = 2.0, dry_run: bool = False) -> list[dict]`
- CLI: `--url-file`, `--batch-name`, `--delay`, `--dry-run`, `--user-agent`.

- [ ] Viết test cho URL hợp lệ, URL `file://`, robots denied, HTML text extraction, checksum và manifest fields.
- [ ] Chạy test để xác nhận RED vì module chưa tồn tại.
- [ ] Implement `crawl_url` với `urllib.robotparser`, request timeout 30 giây, parser bỏ `script/style/noscript`, ghi UTF-8 text và checksum.
- [ ] Implement `crawl_urls` với delay tối thiểu 1 giây, thư mục batch, manifest append và tiếp tục sau lỗi.
- [ ] Implement CLI và `--dry-run` không tạo raw content.
- [ ] Chạy test để xác nhận GREEN.

### Task 2: Verification và hướng dẫn sử dụng

**Files:**
- Modify: `data/README.md`
- Create: `data/private/jd_urls.example.txt`

- [x] Chạy `python scripts/crawl_jd.py --help`.
- [x] Chạy dry-run với URL ví dụ và xác nhận không có request/raw file ngoài dự kiến.
- [x] Chạy test crawler và `scripts/tests`.
- [x] Ghi cách dùng, policy và vị trí output vào `data/README.md`.
