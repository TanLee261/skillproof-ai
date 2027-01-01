# Repository Secret Exclusion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Loại mọi chunk giao dòng chứa secret và chỉ cấp chunk đã qua review cho consumer index tương lai.

**Architecture:** Adapter Gitleaks local quét bytes đã xác minh; policy thuần quyết định accepted/excluded. Review và quyết định bất biến được pin theo profile/snapshot/input/policy; cổng đọc kiểm lại quyền và toàn vẹn trước trả dữ liệu.

**Tech Stack:** Python, PostgreSQL, SQLAlchemy, Alembic, pytest, Gitleaks CLI macOS ARM64; không dịch vụ cloud.

**Spec:** `docs/superpowers/specs/2026-12-31-repo-secret-exclusion-design.md`

## Global Constraints

- Native/TDD; chỉ đánh checkbox khi xong, không thêm báo cáo thực thi vào plan.
- Không sửa raw snapshot/chunk, không thực thi code repo, không dùng config/ignore từ nguồn.
- Không lưu match/secret/excerpt/stdout/stderr vào DB/log; không fallback cho phép index khi scan lỗi.
- Không làm hybrid index, HTTP route, job/UI; Phase 4 phải pin review ID và dùng cổng đọc này.
- Giữ thay đổi chưa commit khác; tạo branch `feat/phase3-repo-secret-exclusion` trước code. Không tự commit/push.
- Test dùng secret synthetic và fixture dev; PostgreSQL disposable theo fixture `backend/tests/test_db_schema.py`.

## Review Focus

- Comment `gitleaks:allow`, env config và `.gitleaksignore` không được vô hiệu hóa phát hiện (Task 1).
- Finding nhiều dòng/biên decorator phải loại cả chunk class bao ngoài nhưng giữ method sạch không giao dòng (Task 2).
- Report rỗng kèm exit code finding, vị trí hỏng hoặc output quá lớn phải chặn (Tasks 1–2).
- Source/chunk thay đổi hoặc bị block sau review phải chặn ngay cả khi ORM session đã cache (Task 4).
- Concurrent review/retry không tạo quyết định thiếu hoặc dùng lẫn scope/policy (Tasks 3–4).

## Pin công cụ và giới hạn

- Chọn Gitleaks **8.24.2** như baseline tái lập, không tuyên bố đây là bản mới nhất.
  README tag này xác nhận `stdin`, `--ignore-gitleaks-allow`, `--exit-code`,
  `--config`, `--gitleaks-ignore-path`, `--report-template` và `--redact`.
- Archive chính thức: `https://github.com/gitleaks/gitleaks/releases/download/v8.24.2/gitleaks_8.24.2_darwin_arm64.tar.gz`.
  SHA-256 từ checksum release đã đọc:
  `90d13686937ac7429b97a3acbf1e1d0ce90d92ae2d0cf46a690bd8ae5230bea0`.
- Sau khi plan được duyệt mới tải archive vào vùng local ignored `.tools/gitleaks/8.24.2/`,
  kiểm checksum, chỉ giải nén binary/LICENSE với path cố định, kiểm license trước dùng.
  Ghi hash **binary đã giải nén** vào lock file riêng; không nhầm archive hash là binary hash.
  Runtime chỉ dùng binary đúng hash/version, không dò PATH hay tự tải bản thay thế.
- `backend/config/gitleaks.toml`: extend default rules của binary đã pin; bổ sung
  credential assignment/password và URL userinfo khi test chứng minh baseline bỏ sót.
  Không có allowlist do repo cung cấp. Hash config/template và mã policy nằm trong fingerprint.
- Timeout 10 giây/file, 120 giây/review; giới hạn 1,000,000 bytes/file,
  64 MiB tổng source bytes; 1 MiB report/file và 10,000 finding/review.
  Vượt giới hạn gây lỗi, không phát hành review thành công với một phần chưa quét.

### Task 1: Adapter Gitleaks local có kiểm pin và output an toàn

**Files:** tạo `backend/app/repo_secret_detector.py`, `backend/config/gitleaks.toml`,
`backend/config/gitleaks-report.tmpl`, `backend/config/gitleaks-lock.json`,
`backend/tests/test_repo_secret_detector.py`; sửa `.gitignore` chỉ để ignore `.tools/`.

**Interfaces:** `DetectorFingerprint(version: str, binary_sha256: str, config_sha256: str, template_sha256: str)`;
`SecretFinding(rule_id: str, line_start: int, line_end: int)`;
`scan_secret_bytes(content: bytes, *, tool_root: Path, scratch_root: Path) -> tuple[SecretFinding, ...]`;
`SecretScanError(code: str)` không có text input.

- [x] Viết tests RED: missing binary, hash/version mismatch, timeout, exit code lỗi,
  invalid JSON/line types, report quá lớn và finding-exit nhưng report rỗng đều raise
  `SecretScanError`; không có secret trong log/error. Test subprocess failure bằng fake executable
  chỉ cho boundary tests; integration bắt buộc dùng Gitleaks thật.
- [x] Chạy `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_secret_detector.py -q`; xác nhận RED do adapter thiếu.
- [x] Provision công cụ đã pin ở trên sau kiểm license; tạo lock hash thực.
  Implement adapter dùng stdin, `shell=False`, cwd scratch 0700, env tối thiểu không kế thừa
  GITLEAKS_CONFIG/GITLEAKS_CONFIG_TOML. Config absolute, ignore file rỗng do app tạo,
  `--ignore-gitleaks-allow --redact=100 --no-banner --no-color --log-level=fatal --exit-code=23`.
  Template chỉ xuất RuleID/StartLine/EndLine; không xuất Match/Secret/Line.
  Thu output có giới hạn và kill process khi vượt timeout/output; không dùng capture không giới hạn.
  Exit 0 + report rỗng là sạch; 23 + report có finding là phát hiện; còn lại lỗi.
  Không dùng git mode, baseline hay archive expansion; không có network operation trong adapter.
- [x] Test detector thật: provider token giả, password literal, private key nhiều dòng,
  URL credentials và ca `os.environ["API_KEY"]` sạch; suppression comment/env không bỏ finding.
  Kiểm private key finding bao phủ toàn block; nếu detector chỉ báo header thì policy phải
  mở rộng đến END hoặc loại toàn file. Chạy lại suite adapter: PASS, không skip detector thật.

### Task 2: Policy loại chunk và metadata nhạy cảm

**Files:** tạo `backend/app/repo_secret_policy.py`, `backend/tests/test_repo_secret_policy.py`.

**Interfaces:** `ChunkDecision(chunk_id: UUID, decision: Literal["accepted","excluded"], reason_code: str)`;
`decide_chunks(chunks: Sequence[RepoCodeChunk], findings: Sequence[SecretFinding], *, line_count: int, deny_file: bool) -> tuple[ChunkDecision, ...]`.
`policy_fingerprint(detector: DetectorFingerprint) -> str` pin detector, rules và `repo-secret-policy-v1`.

- [x] Viết RED: overlap inclusive, decorator/nested/class, sạch không overlap,
  CRLF/Unicode line counting, finding ngoài chunk, finding vượt dòng/thiếu vị trí,
  toàn bộ excluded và denylist. Assert tập chunk IDs và mã lý do, không assert secret text.
- [x] Chạy `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_secret_policy.py -q`; xác nhận RED.
- [x] Implement intersection `start <= finding.end AND end >= finding.start`.
  Vị trí không đáng tin loại toàn file (`unmapped_finding`); detector report không xác định
  được cấu trúc thì scan lỗi. Denylist case-insensitive theo basename/path segment:
  `.env`, `.env.*`, `id_rsa`, `id_dsa`, `id_ecdsa`, `id_ed25519`, `*.key`,
  `*.p12`, `*.pfx`, `.aws/credentials`, `.netrc`; PEM có private-key marker cũng bị loại.
  File `credentials.*`/`secrets.*` bị loại bảo thủ kể cả đuôi Python.
  Quét path/name bằng detector như payload metadata riêng, thêm rule token đứng độc lập;
  metadata finding loại toàn file, không lưu raw metadata finding.
  Xử lý key block không có END theo fail-closed toàn file.
- [x] Chạy suite policy và adapter: PASS. Ghi rõ giới hạn nhận diện, không gọi accepted là secret-free.

### Task 3: Schema review và quyết định bất biến

**Files:** tạo `backend/app/models/repo_secret_review.py`,
`backend/migrations/versions/0004_repo_secret_reviews.py`;
sửa `backend/app/models/__init__.py`, `backend/app/models/repository.py`;
tạo `backend/tests/test_repo_secret_schema.py`; sửa tập TABLES trong `backend/tests/test_db_schema.py`.

**Interfaces:** ORM `RepoSecretReview`, `RepoSecretDecision`, `RepoSecretFinding`.
Review: UUID, scope/snapshot, input_sha256, policy_sha256, created_at và counts.
Decision: review/chunk/scope/snapshot, accepted/excluded, reason_code.
Finding: review/source/scope/snapshot, rule_id, dòng nullable chỉ khi unmapped.

- [x] Viết RED: composite FKs chặn khác scope/snapshot, unique review
  `(snapshot_id, input_sha256, policy_sha256)`, unique `(review_id, chunk_id)`,
  enum/checks, UPDATE bất biến và không ghi secret text. Migration upgrade/downgrade
  `0003 ↔ 0004` trong DB disposable riêng, `command.check` không drift.
- [x] Chạy `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_secret_schema.py backend/tests/test_db_schema.py -q`; xác nhận RED.
- [x] Implement migration/mappings; thêm unique composite keys cho FK chunk→decision.
  Không sửa migration 0003 đã commit. Chỉ lưu review hoàn chỉnh trong một transaction;
  scan lỗi raise mã an toàn, không tạo row successful. Row review và children chỉ
  INSERT trong cùng transaction tạo review, chặn thêm/sửa/xóa membership sau commit
  (cho phép xóa khi scope deleting). Raw chunks vẫn `pending_secret_review`.
- [x] Chạy suite schema: PASS, gồm SQL trực tiếp thử thay đổi membership sau commit.

### Task 4: Review service và cổng cấp chunk cho index

**Files:** tạo `backend/app/repo_secret_reviews.py`, `backend/tests/test_repo_secret_reviews.py`;
sửa `backend/README.md`, `docs/project_plan.md` sau verify.

**Interfaces:** `review_repo_secrets(session: Session, profile_id: UUID, snapshot_id: UUID, *, storage_root: Path, tool_root: Path) -> UUID`;
`get_indexable_repo_chunks(session: Session, profile_id: UUID, snapshot_id: UUID, review_id: UUID, *, storage_root: Path, tool_root: Path) -> tuple[CodeChunk, ...]`.
Service review sở hữu transaction; yêu cầu session chưa có transaction, như persistence hiện tại.

- [x] Viết RED integration: synthetic snapshot có secret trong method loại method/class,
  method sạch được nhận; raw chunks không đổi; same-scope retry và concurrent review trả cùng ID.
  Khác profile/snapshot/policy, blocked/deleting, tamper bytes/chunk/locator,
  lỗi detector và review thiếu quyết định đều không cấp dữ liệu.
  Kiểm stale session đọc lại quyền bằng `populate_existing`, không dựa ORM cache.
- [x] Chạy `PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_secret_reviews.py -q`; xác nhận RED.
- [x] Implement đọc bytes qua guard snapshot hiện có, so hash và tái chiết xuất AST để
  đối chiếu đầy đủ chunk text/name/ordinal/locator/commit. Quét toàn file và metadata,
  tính input digest canonical theo IDs/hash/locator/text; lỗi một file chặn cả review.
  Lock scope khi publish, revalidate quyền/membership/digest sau scan; chỉ công bố khi
  có quyết định cho toàn bộ chunk. Retry verify đầu vào và policy, không bỏ revalidation.
  Cổng đọc dùng review ID cụ thể, kiểm policy hiện hành và input digest mới, trả chỉ accepted
  theo thứ tự ổn định. Không cấp raw file, finding payload hoặc fallback chưa review.
- [x] Chạy detector thật + DB integration, backend/evaluation regression:
  `PYTHONPATH=backend:evaluation backend/.venv/bin/python -m pytest backend/tests evaluation/tests -q`
  với `SKILLPROOF_TEST_ADMIN_URL` theo README. Xác nhận không skip detector/migration.
  Chạy `git diff --check`, review toàn bộ feature, sửa lỗi quan trọng bằng RED→GREEN.
  Sau PASS mới đánh checkbox “Loại secret khỏi dữ liệu index”; README ghi công cụ đã pin,
  cách provision, giới hạn false negatives và contract Phase 4 phải dùng cổng review.

## Self-review

Các yêu cầu spec có task sở hữu: detector/pin/output (1), overlap/denylist/metadata (2),
scope/immutability (3), quyền/digest/retry/cổng đọc (4). Không cài binary lúc viết plan.
Hash binary/config/template sẽ được tính từ artifact thật khi triển khai, lưu lock file,
không bịa giá trị trong plan. Full private index và end-to-end retrieval vẫn thuộc Phase 4.
