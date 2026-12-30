# Docker Compose local

## Phạm vi

Ba service: PostgreSQL 17 + pgvector, FastAPI, React build được Nginx phục vụ.
Không thêm service AI, migration nghiệp vụ hoặc tải model. Không ép
`platform: linux/amd64`; việc chạy image ARM64 cần được kiểm chứng bằng Docker
trên máy mục tiêu. Tags base image có thể cập nhật upstream, chưa pin digest.

## Khởi động

1. Mở Docker Desktop và chờ engine sẵn sàng; `docker info` phải thành công.
2. Tạo `.env` local từ `.env.example`, tự đặt `POSTGRES_USER` và
   `POSTGRES_PASSWORD` khác rỗng. Không commit `.env`, không dùng credential thật
   từ hệ thống khác. Compose sẽ từ chối cấu hình nếu hai biến này trống.
3. Từ root project:

```sh
docker compose config -q
docker compose up --build --wait --wait-timeout 180
docker compose ps
```

Chỉ publish loopback: frontend `http://127.0.0.1:5173`, backend
`http://127.0.0.1:8000`, PostgreSQL `127.0.0.1:5432`. Có thể đổi host port qua
`FRONTEND_PORT`, `BACKEND_PORT`, `POSTGRES_PORT` trong `.env`; container vẫn dùng
80/8000/5432. Các biến HOST không thay đổi loopback binding của Compose.

Frontend image là bản build, không phải Vite HMR. Nginx proxy `/api/` đến backend
giữ nguyên đường dẫn, tránh bật CORS rộng. Không có CV/JD/repo được mount vào
container và chưa có luồng phân tích.

## Health contract và smoke check

| Endpoint | Ý nghĩa |
|---|---|
| Backend `/health/live` | 200 `{"status":"ok"}` khi API phục vụ request; không kiểm DB |
| Backend `/health/ready` | 200 khi kết nối DB và có extension `vector`; còn lại 503 `{"status":"unavailable"}` |
| Frontend `/health` | Nginx trả 200 `ok`; không tự đại diện sức khỏe DB |

Readiness có connect timeout 3s và statement timeout 3s, không trả credential
hoặc exception driver. Unit test dùng DB giả, không thay thế kiểm chứng PostgreSQL
thật. DB health check kiểm cả server và extension; backend đợi DB healthy,
frontend đợi backend healthy khi Compose khởi động. `depends_on` không phải
cơ chế giám sát/restart tự động nếu dependency hỏng về sau.

Sau khi stack chạy, dùng các lệnh dưới đây (đổi host port nếu đã cấu hình khác):

```sh
curl --fail http://127.0.0.1:8000/health/live
curl --fail http://127.0.0.1:8000/health/ready
curl --fail http://127.0.0.1:5173/health
curl --fail http://127.0.0.1:5173/api/v1
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT extversion FROM pg_extension WHERE extname = '\''vector'\'';"'
```

Smoke BGE-M3/embedding 1024 chiều và đo RAM tiến trình đã thực hiện riêng;
xem [kết quả và giới hạn](../evaluation/README.md). Không phải benchmark tải lớn.

## Dữ liệu và dừng

`postgres_data` là named volume lưu bền. Script `scripts/docker/init-db.sql`
chỉ tự chạy khi volume mới. Nếu dùng volume cũ chưa có vector, không xóa volume:
rà soát trước rồi chạy `CREATE EXTENSION IF NOT EXISTS vector;` bằng tài khoản
có quyền trong đúng database. Đổi credential trong `.env` không tự đổi mật khẩu
của database đã khởi tạo.

```sh
docker compose down
```

Lệnh trên giữ volume. Không dùng `down -v` nếu chưa chủ động quyết định xóa dữ
liệu. Không log `docker compose config` đầy đủ hoặc chia sẻ `docker inspect`,
vì chúng có thể chứa mật khẩu; dùng `config -q` khi chỉ kiểm cú pháp.

## Trạng thái kiểm chứng của task

- Compose config parse, health/startup dependency và loopback port: đã kiểm.
- Compose từ chối credential trống: đã kiểm.
- Backend: 9 test đạt; frontend: 2 test đạt; `pip check`: đạt.
- Build và chạy stack thực: đạt, cả ba service healthy; image đều `linux/arm64`.
- HTTP liveness/readiness, frontend, proxy `/api/v1` và SPA fallback: đạt.
- PostgreSQL thực có extension `vector` phiên bản `0.8.7`.
- `.env` local được tạo với credential ngẫu nhiên theo cho phép của chủ dự án,
  quyền `0600`, Git bỏ qua; không đưa credential vào tài liệu.
- Do cổng mặc định đang được dịch vụ khác sử dụng, `.env` local hiện dùng:
  frontend `http://127.0.0.1:15173`, backend `http://127.0.0.1:18000`,
  PostgreSQL `127.0.0.1:55432`. Các lệnh curl ở trên cần dùng các port này.
- Stack được giữ chạy để sử dụng local; dừng bằng `docker compose down` khi cần.
