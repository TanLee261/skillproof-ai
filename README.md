# SkillProof AI

Ứng dụng local-first dự kiến đối chiếu CV, JD và bằng chứng GitHub để phân tích
khoảng cách kỹ năng, sau đó gợi ý lộ trình học có nguồn tham chiếu.

**Hiện mới hoàn thiện nền tảng Phase 0**, chưa có phân tích CV/JD/GitHub, RAG,
Evidence Engine hoặc learning roadmap. Evidence không chứng minh năng lực hay
tác giả code; thiếu evidence không đồng nghĩa thiếu kỹ năng.

## Chạy local bằng Docker

Yêu cầu Docker Engine/Desktop đang chạy và Docker Compose v2 hỗ trợ `--wait`.
Trên Mac M1 dùng image ARM64 native, không cần cài Python/Node trên host nếu
chỉ chạy ba service.

1. Từ thư mục dự án, tạo cấu hình local nếu chưa có:

   ```sh
   cp -n .env.example .env
   chmod 600 .env
   ```

   Mở `.env` bằng editor, tự đặt `POSTGRES_USER` và `POSTGRES_PASSWORD` riêng
   cho local, không để trống và không commit. Nếu `.env` đã tồn tại, giữ nguyên
   credential cũ. Không chia sẻ `docker compose config` đầy đủ vì chứa secret.

2. Nếu cổng mặc định bận, đổi `BACKEND_PORT`, `FRONTEND_PORT`, `POSTGRES_PORT`
   trong `.env`. Không dừng database/service khác để nhường cổng.

3. Kiểm tra và khởi động:

   ```sh
   docker compose config -q
   docker compose up --build --wait --wait-timeout 180
   docker compose ps
   ```

4. Với cổng mặc định:

   - Giao diện: <http://127.0.0.1:5173>
   - API metadata: <http://127.0.0.1:8000/api/v1>
   - OpenAPI: <http://127.0.0.1:8000/docs>
   - Liveness: <http://127.0.0.1:8000/health/live>
   - Readiness DB/vector: <http://127.0.0.1:8000/health/ready>

   Dùng port thực tế trong `.env` nếu đã đổi. Workspace hiện tại dùng
   frontend **15173**, backend **18000**, PostgreSQL **55432** do cổng mặc định
   đang bận; đây không phải yêu cầu cố định cho máy khác.

Frontend build được Nginx phục vụ, proxy `/api/` tới FastAPI. DB PostgreSQL 17
có pgvector và named volume. Chỉ publish cổng trên `127.0.0.1`; không có cloud
LLM call hoặc dữ liệu người dùng được đưa vào container.

### Dừng và dữ liệu

```sh
docker compose down
```

Lệnh này giữ dữ liệu database. **Không dùng `down -v` cho stack chính nếu chưa
chấp nhận xóa toàn bộ dữ liệu.** Đổi mật khẩu trong `.env` không tự cập nhật
database đã khởi tạo. Script init vector chỉ tự chạy với volume mới.
Xem [hướng dẫn Compose và health contract](docs/local_compose.md).

## Phát triển và kiểm thử

Host development đã kiểm tra trên Python 3.13.5/macOS ARM64 và Node 24.
Backend cần Python 3.11+; frontend cần Node 22.12+ trong nhánh 22, nhánh 24
hoặc 26+ theo toolchain hiện tại.

```sh
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
backend/.venv/bin/python -m pytest backend
```

Từ thư mục `frontend/`:

```sh
npm ci
npm test
npm run build
npm run dev
```

Dev server Vite ở loopback port 5173, chưa có proxy API. Docker/Nginx là cách
kiểm tra proxy end-to-end. Cách chạy backend standalone, env và giới hạn tại
[backend/README.md](backend/README.md), [frontend/README.md](frontend/README.md).

## Pilot và smoke BGE-M3

- [Data pilot giả lập và quy tắc sử dụng](data/README.md):
  một CV/JD, code text, skill/alias/prerequisite và link tài liệu; không có PII
  hoặc nội dung bên thứ ba được sao chép.
- [Manifest nguồn/quyền/checksum](data/manifests/pilot.json).
- [Tái chạy smoke BGE-M3 và kết quả RAM](evaluation/README.md):
  môi trường đo riêng, model revision pinned, vector 1024 chiều, SQL tạm.
  Lần đầu cần tải model vài GB. Không phải benchmark RAG hoặc RAM toàn hệ thống.

## Cấu trúc và tài liệu

```text
backend/       FastAPI, pytest, Dockerfile
frontend/      React, TypeScript, React Router, Vite, Nginx
data/          Pilot/manifest được rà soát; cache/private data bị Git bỏ qua
evaluation/    Smoke scripts, kết quả và giới hạn đo
scripts/       PostgreSQL init; có helper workflow cũ không còn áp dụng
docs/          Roadmap, yêu cầu và hướng dẫn
```

- [Roadmap](docs/project_plan.md), [yêu cầu và quyết định còn mở](docs/project_requirements.md).
- [Quy tắc phát triển hiện hành](AGENTS.md), [quy ước Git](docs/repository_conventions.md).
- Không dùng Spec Kit hoặc workflow hybrid lịch sử làm điều kiện chạy dự án.
- Không thực thi code repository người dùng, không gửi private CV/code lên
  cloud mặc định, không tự commit/push/publish.
- `LICENSE` chưa có nội dung: **chưa chọn license dự án**, không suy ra quyền
  tái phân phối từ README này. Dữ liệu và model có nguồn/quyền riêng.

## Kiểm chứng Phase 0

Đã chạy ngày **2026-12-26** trong bản sao source tạm: không dùng `.venv`,
`node_modules`, `.env`, `dist` hoặc database volume của stack chính.

| Kiểm tra | Kết quả |
|---|---|
| Build Docker với `--no-cache`, khởi tạo DB volume mới | Đạt |
| Ba service khởi động theo health dependency | Đạt |
| HTTP liveness, DB readiness, frontend, API qua Nginx và SPA fallback | Đạt |
| Extension vector trên database mới | pgvector 0.8.7 |
| Python venv mới, cài requirements, pytest, pip check | 9 test đạt; không lỗi dependency |
| Frontend `npm ci`, test và production build trong thư mục mới | 2 test đạt; build đạt |
| Pilot manifest/checksum/tham chiếu | 5 artifact hợp lệ |
| Dọn project/volume Docker tạm; giữ nguyên `.env` và stack chính | Đạt |

Lần kiểm tra setup sạch mất khoảng **43,4 giây** trên môi trường hiện tại.
`--no-cache` rebuild layer ứng dụng; các base image đã tải và mạng/package
registry vẫn có thể được tận dụng, nên đây không phải đo thời gian cài trên
máy/OS hoàn toàn mới. Không dùng con số này như SLA.

Report máy đọc được ở `evaluation/results/phase0-clean-setup.json` là artifact
local bị Git bỏ qua. Dependency Python gián tiếp và base image digest chưa
lock; setup đã kiểm chứng nhưng chưa cam kết tái lập bit-for-bit.
Mô hình BGE-M3 có smoke riêng, không tải lại trong lần thử setup sạch.
Chưa chạy benchmark sản phẩm hoặc nghiệp vụ Phase 1–11.
