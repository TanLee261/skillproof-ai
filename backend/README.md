# Backend — FastAPI local

Có endpoint metadata `GET /api/v1`, tạo/đọc profile tại
`POST /api/v1/profiles` và `GET /api/v1/profiles/{profile_id}`, đọc trạng thái
job tại `GET /api/v1/profiles/{profile_id}/jobs/{job_id}`. Schema nền
PostgreSQL đã có; endpoint tạo job và worker chưa triển khai. Có health endpoint và
Compose local, chi tiết tại [local_compose.md](../docs/local_compose.md).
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
kiểm schema, corpus, job service, metadata publication, Profile API và Job API
đọc trạng thái. Không chứng minh worker hay dependency AI hoạt động.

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
teardown; không nạp taxonomy r4 vào DB ứng dụng. Phạm vi hiện tại là KB pilot
và metadata index; hybrid index, ingestion private thực tế và worker runner
thuộc các task tiếp theo.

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
thô. Chưa hỗ trợ tạo job qua HTTP; không có worker để xử lý job, nên job chỉ
được tạo nội bộ trong integration test/service.
UUID không phải cơ chế xác thực; chỉ sử dụng API local/localhost.
`/health/live` không cần DB; `/health/ready` kiểm PostgreSQL/extension vector
và trả 503 nếu thiếu cấu hình hoặc DB không sẵn sàng. Chạy standalone cần tự
export `POSTGRES_HOST/PORT/DB/USER/PASSWORD`; không tự load `.env`.
Chưa bật CORS; frontend dùng same-origin/proxy local. Chưa tự đọc `.env`; truyền
host/port qua CLI. Dừng server bằng Ctrl+C. Không dùng chế độ này như production
setup.
