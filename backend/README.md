# Backend — FastAPI local

Có endpoint metadata `GET /api/v1`, tạo/đọc profile tại
`POST /api/v1/profiles` và `GET /api/v1/profiles/{profile_id}`, đọc trạng thái
job theo profile tại `GET /api/v1/profiles/{profile_id}/jobs/{job_id}`. Metadata
index job được tạo qua `POST /api/v1/knowledge/metadata-index-jobs`, theo dõi tại
`GET /api/v1/knowledge/jobs/{job_id}` và xử lý bởi worker Compose riêng. Có
health endpoint và Compose local, chi tiết tại [local_compose.md](../docs/local_compose.md).
Yêu cầu Python 3.11+; thiết lập này đã kiểm chứng bằng Python 3.13.5 trên
macOS ARM64. Phiên bản cho toàn bộ stack AI sẽ được kiểm tra khi thêm dependency.

Từ thư mục gốc dự án:

```sh
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
backend/.venv/bin/python -m pytest backend
```

Không cần activate hoặc cài package vào Python global. `.venv/` và cache
pytest đã được Git bỏ qua. Không dùng môi trường công cụ cũ cho backend.

`requirements.txt` pin FastAPI/Pydantic/Uvicorn và psycopg; `requirements-dev.txt` thêm pytest và
httpx2 cho TestClient của Starlette hiện tại. Dependency gián tiếp chưa lock.
`pytest.ini` giới hạn discovery vào `tests/`, kiểm tra marker/config nghiêm
ngặt và coi warning là lỗi. Integration test tạo database PostgreSQL tạm để
kiểm schema, corpus, job service, metadata publication, worker, Profile API
và job status API. Không chứng minh dependency AI hoạt động.

Có thể chạy từ thư mục `backend/` bằng `.venv/bin/python -m pytest`.

## Lưu source, provenance, scope và version — Phase 1

Nền lưu trữ đã có trong `app/models/{scope,corpus,index}.py`,
`app/corpus.py`, `app/indexes.py` và migration nền:

- `source_documents` lưu revision nguồn, checksum, nội dung/metadata, quyền
  sử dụng và owner scope. Nội dung revision bất biến; chỉ đổi `access_state`
  để chặn nguồn có chủ đích.
- `corpus_sources`, `skill_sources` và alias locator giữ chuỗi provenance
  theo corpus đã pin, không đọc nguồn “latest”.
- `index_versions` pin corpus, config/Unicode version, builder và checksum;
  `index_sources` giữ membership chính xác. Metadata index đã publish vẫn
  đọc theo phiên bản được chỉ định, kể cả khi có bản mới.
- Composite FK và trigger tách knowledge/profile scope. Cùng checksum nhưng
  khác profile vẫn là hai nguồn riêng; nguồn private không được vào corpus KB.

Kiểm chứng bổ sung tại [test_provenance_persistence.py](tests/test_provenance_persistence.py):
đọc lại sau commit bằng session mới, đối chiếu hash/locator/quyền sử dụng
với fixture, từ chối sửa revision và kiểm nguồn bị chặn trên index đã publish.
Đây là acceptance test cho hành vi đã triển khai, không phải tính năng mới
hay một chu kỳ RED/GREEN mới.

Chạy từ root với `SKILLPROOF_TEST_ADMIN_URL` trỏ tới PostgreSQL local có quyền
tạo/xóa **database test tạm** (thiếu biến này, các test PostgreSQL sẽ skip):

```sh
backend/.venv/bin/python -m pytest backend/tests/test_provenance_persistence.py backend/tests/test_db_schema.py backend/tests/test_corpus.py backend/tests/test_metadata_publication.py -q
```

Lần kiểm chứng 2026-12-28: **28 passed** ở nhóm trên; toàn bộ
`backend/.venv/bin/python -m pytest backend scripts/tests -q --tb=line`
đạt **132 passed**, không skip. Dữ liệu kiểm thử nằm trong DB tạm và được
teardown; không nạp taxonomy r4 vào DB ứng dụng. Phạm vi hiện tại là KB pilot,
metadata index và worker cho publication metadata; hybrid index và ingestion
private thực tế thuộc các task tiếp theo.

## Chạy API local

Chạy server từ root project:

```sh
backend/.venv/bin/python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

API: `http://127.0.0.1:8000/api/v1`; OpenAPI UI: `http://127.0.0.1:8000/docs`.
Profile API tạo scope riêng tư và profile cùng transaction; GET theo profile ID
chỉ trả khi scope còn active, còn `GET /api/v1/profiles` liệt kê metadata tối
thiểu của profile active. API input-version cung cấp draft, review mutations,
confirm và next-draft cho CV/JD. GET job theo profile ID chỉ đọc job thuộc scope
profile active, trả trạng thái công khai; không trả lease, tham số hoặc result
thô. API knowledge tạo metadata-index job theo idempotency key; request cần
`corpus_version_id`, `purpose`, `builder_version` và giá trị hiện tại của
`expected_active_index_id` (null nếu chưa có active index). Cùng key/request trả
lại cùng job; key dùng lại với payload khác trả 409. `202` gồm `job_id`,
`index_version_id`, `status_url`; status endpoint chỉ đọc metadata job trong
knowledge scope active và chỉ đưa `result_index_version_id` đã allowlist ra
ngoài. Client polling khi trạng thái chưa terminal, tôn trọng `Retry-After: 1`,
rồi dừng ở `succeeded`, `failed`, `partial` hoặc `cancelled`.

Compose chạy worker riêng từ cùng backend image, không mở port. Để chạy một job
và thoát (smoke/test), dùng `python -m app.worker --once`; mặc định module chạy
liên tục, recover lease hết hạn và claim metadata-index job. CV/JD draft API
vẫn chạy đồng bộ và không enqueue job.
UUID không phải cơ chế xác thực; chỉ sử dụng API local/localhost.

## GitHub public metadata (Phase 3)

`app.github_public.resolve_public_repository("owner/repo", ref=None)` đọc
metadata qua GitHub REST API và trả URL canonical, nhánh mặc định, **full commit
SHA** cho ref được chọn (mặc định nhánh mặc định). Bước này không tải code,
không ghi DB, không mở HTTP route và không hỗ trợ private repo/token. Việc
đọc/copy code và kiểm quyền sử dụng trước ingest thuộc các bước Phase 3 sau;
consumer phải dùng SHA đã pin, không đọc lại HEAD của nhánh.

Input chỉ nhận `owner/repo` và ref hợp lệ; request dùng GitHub HTTPS cố định,
timeout, giới hạn response và chặn redirect. `GitHubLookupError` có `code`
an toàn và `retryable` để caller xử lý lỗi/giới hạn API; không trả raw upstream
response. Test dùng transport giả, không gọi GitHub thật:
`PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_github_public.py -q`.

## Dữ kiện tĩnh từ repository fixture đã pin

`app.repo_static.scan_pinned_repo(repository, project_root=Path(...))` nhận
**một entry** từ `data/manifests/phase3-repo-fixtures-v1.json` và đọc snapshot
local tương ứng. Service kiểm SHA-256 inventory và từng file được chọn trước
khi đọc, không import/chạy code repo hoặc truy cập mạng. `ScanResult` trả
`facts` AST (imports, class/function), khai báo dependency và khóa cấu hình
với đường dẫn, dòng và commit SHA; `issues`, `scanned_paths`, `source_state`
cho biết giới hạn phạm vi nguồn đã đọc. Không trả giá trị cấu hình hoặc URL
dependency. `complete` chỉ có nghĩa đã đọc đủ **snapshot được chọn**, không
phải toàn bộ repository upstream.

`ScanResult.chunks` chứa chunk function/class Python từ chính bytes đã kiểm
checksum: tên scope, text gốc, file, dòng đầu/cuối (1-based, inclusive) và
commit SHA. Decorator được tính vào locator; class/method lồng nhau có thể
trùng đoạn text. File không hợp lệ hoặc bị loại không có chunk. **Đây là code
thô local, có thể chứa secret: không đưa vào log/index/cloud trước khi hoàn
thành bước lọc secret riêng.** Scanner độc lập không ghi DB hoặc làm retrieval.

`app.repo_snapshots.persist_repo_snapshot(...)` là service nội bộ để sao chép
**tập file được chọn** từ snapshot local đã pin vào `data/private/scopes/<id>/`
và lưu metadata, `source_documents` cùng `repo_code_chunks` trong PostgreSQL
riêng của profile. Caller phải cung cấp profile đang active và quyền sử dụng
rõ ràng (`user_provided` + attestation hoặc `licensed_content` từ manifest
fixture đã rà soát + license đã kiểm hash); không tự suy ra quyền từ repo
public. Nguồn licensed ngoài manifest này cần cơ chế tin cậy riêng ở bước
ingest sau. Snapshot `partial` giữ mã
issue cho file bị lỗi và chỉ lưu bytes đã qua checksum. Retry theo
repo/commit/inventory là idempotent; `read_repo_file` chỉ dùng nội bộ, kiểm
scope + hash trước khi trả bytes. File license/notice được giữ để truy vết
nhưng không tạo chunk. **Chunk là staging code thô chưa lọc secret, không
có trong index/retrieval, không có HTTP route hoặc đồng bộ cloud.** Không
dùng tính năng này với dữ liệu riêng tư chưa được người dùng cho phép.
Tổng bytes giữ trong bộ nhớ của một lượt lưu giới hạn 64 MiB; file vượt
ngân sách gây `partial`, không bị âm thầm bỏ qua.
Test: `PYTHONPATH=backend backend/.venv/bin/python -m pytest
backend/tests/test_repo_snapshots.py backend/tests/test_db_schema.py -q`
(DB disposable: `SKILLPROOF_TEST_ADMIN_URL`).

Parser hỗ trợ Python, TOML, CFG/INI và `requirements*.txt`. YAML, Dockerfile và dòng
dependency URL/editable/include chưa hỗ trợ được ghi issue `incomplete`;
file sai checksum, không đọc được hoặc sai cú pháp cũng không được diễn giải
thành “không có bằng chứng”. Đây chỉ là service local, chưa có route, job,
index, tải repository mới, xử lý secret cho index hoặc gán E2/E3.
Chạy test: `PYTHONPATH=backend backend/.venv/bin/python -m pytest
backend/tests/test_repo_static.py backend/tests/test_repo_static_chunks.py
backend/tests/test_repo_static_parsers.py -q`.

`/health/live` không cần DB; `/health/ready` kiểm PostgreSQL/extension vector
và trả 503 nếu thiếu cấu hình hoặc DB không sẵn sàng. Chạy standalone cần tự
export `POSTGRES_HOST/PORT/DB/USER/PASSWORD`; không tự load `.env`.
Chưa bật CORS; frontend dùng same-origin/proxy local. Chưa tự đọc `.env`; truyền
host/port qua CLI. Dừng server bằng Ctrl+C. Không dùng chế độ này như production
setup.

## Secret review cho code index

`app.repo_secret_reviews.review_repo_secrets(session, profile_id, snapshot_id,
storage_root=..., tool_root=...)` tạo review bất biến trong transaction riêng
(session chưa mở transaction). `get_indexable_repo_chunks(..., review_id, ...)`
là cổng đọc dành cho Phase 4: kiểm quyền hiện tại, bytes, AST/locator, membership,
input digest và policy trước khi trả chỉ chunk accepted. Consumer phải pin review
ID; không truy vấn raw chunk làm fallback. Chưa tạo embedding, index hoặc API.

Gitleaks **8.24.2 darwin_arm64**, MIT, nằm local tại `.tools/gitleaks/8.24.2/`.
Provision thủ công từ release chính thức:
`https://github.com/gitleaks/gitleaks/releases/download/v8.24.2/gitleaks_8.24.2_darwin_arm64.tar.gz`.
Kiểm SHA-256 archive với `backend/config/gitleaks-lock.json`, đọc LICENSE, rồi
chỉ giải nén `gitleaks` và `LICENSE` vào thư mục trên; đặt binary executable
(`chmod 700`). Kiểm hash binary với lock trước sử dụng. Không cài global;
runtime không tự download hoặc tìm PATH. Config/template do ứng dụng quản lý
cũng được kiểm hash; thay đổi policy cần review mới.

Scanner chạy `dir` trên file tạm tên opaque trong private root (thư mục 0700,
file 0600), dọn sau mỗi attempt; stdin của phiên bản này không có locator dòng
phù hợp. Report chỉ chứa rule ID và dòng, không chứa secret. Finding giao dòng
loại toàn chunk; method sạch không giao dòng có thể giữ dù class bị loại.
Private-key marker, denylist và metadata nhạy cảm loại cả file.

Giới hạn: 1 MB/file, 64 MiB/review, 1 MiB/report, 10.000 findings/review,
timeout subprocess 10 giây và kiểm ngân sách 120 giây/review. Scope bị khóa
trong lúc review để serialize retry/publication; thao tác cùng profile có thể
phải chờ. Lỗi detector, quyền hoặc toàn vẹn đều chặn cấp chunk.
Accepted **không bảo đảm secret-free**: vẫn có false negatives với secret
tùy ý/obfuscation và không thay thế kiểm PII. Raw snapshot vẫn bất biến, riêng tư.

Kiểm thử detector thật và PostgreSQL disposable:
`PYTHONPATH=backend backend/.venv/bin/python -m pytest backend/tests/test_repo_secret*.py -q`
(cần `SKILLPROOF_TEST_ADMIN_URL` và binary đã provision).

### Job repository ingest

Repository là tùy chọn; bỏ qua thì không enqueue job. Với snapshot local đã
pin, client local có thể gửi `POST /api/v1/profiles/{profile_id}/repo-ingest-jobs`
với `repository`, `project_root`, `usage_policy`, `rights_basis` và
`idempotency_key`. Response `202` chỉ trả `job_id` và status URL; polling
`GET /api/v1/profiles/{profile_id}/jobs/{job_id}` dùng `Retry-After: 1` khi
đang chạy. Local path, parameters và source không xuất hiện trong status.

Worker dùng PostgreSQL lease/heartbeat và retry bounded. `succeeded` nghĩa là
snapshot complete và secret review hoàn tất; `partial` nghĩa là một số file
đã được lưu/kiểm tra hợp lệ, file lỗi giữ issue an toàn và result vẫn có
snapshot/review ID để người dùng tiếp tục. `failed` hoặc detector/policy/input
lỗi không cấp chunk. Retry sau worker crash tái sử dụng snapshot/review bất biến,
không tạo bản sao. Chạy một attempt local bằng:

```sh
backend/.venv/bin/python -m app.worker --once
```

Phase 4 phải dùng `get_indexable_repo_chunks` với `review_id`; không truy vấn
trực tiếp raw `repo_code_chunks` làm fallback.

### Workflow S04 Repo & Review

S04 dùng `POST /api/v1/profiles/{profile_id}/repo-review` làm adapter duy nhất
với S05. Gửi `{"repository": null}` để chọn `skipped` mà không tạo job. Với
repository đã pin, gửi cùng metadata/policy/rights/idempotency như endpoint
ingest; response `202` trả `repo_job_id`, status URL và `Retry-After: 1`.

Polling dùng
`GET /api/v1/profiles/{profile_id}/repo-review/jobs/{job_id}`. Response chỉ
chứa state, tiến độ, attempt counters, lỗi an toàn và counts/ID snapshot-review
đã validate. `partial` có `can_continue: true`; caller chỉ được tiếp tục qua
secret-review gate bằng `get_indexable_repo_chunks(review_id)`. Không trả
parameters, local path, source, lease/token hoặc raw result reference.

### Acceptance checks cho repository static-only

Phase 3 acceptance suite kiểm tra manifest fixture pinned, inventory checksum,
license/provenance, locator file/line/commit, profile scope isolation và
secret-review gate:

```sh
set -a; source .env; set +a
export SKILLPROOF_TEST_ADMIN_URL="$(backend/.venv/bin/python -c 'import os; from sqlalchemy.engine import URL; print(URL.create("postgresql+psycopg", username=os.environ["POSTGRES_USER"], password=os.environ["POSTGRES_PASSWORD"], host="127.0.0.1", port=int(os.environ["POSTGRES_PORT"]), database="postgres").render_as_string(hide_password=False))')"
PYTHONPATH=backend backend/.venv/bin/python -m pytest \
  backend/tests/test_repo_fixture_acceptance.py \
  backend/tests/test_repo_scope_acceptance.py \
  backend/tests/test_repo_static_only_acceptance.py -q
```

Tests static-only không import hoặc execute module từ repository, không gọi
subprocess/network/git clone và chỉ đọc snapshot local đã pin. Cross-profile
snapshot, source document, chunk hoặc review đều bị từ chối; embedding và
hybrid index không thuộc acceptance Phase 3.
