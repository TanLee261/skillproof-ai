# Frontend — React, TypeScript, Vite

Yêu cầu Node.js 22.12+ trong nhánh 22, nhánh 24 hoặc 26+ theo toolchain;
khuyến nghị Node 24 LTS, npm đi kèm Node.
Từ `frontend/`:

```sh
npm ci
npm run dev
```

Mở `http://127.0.0.1:5173`. Dev server chỉ bind loopback và báo lỗi nếu port
đang bận. Trang khởi tạo có React Router và route không tìm thấy; chưa phải
Dashboard S01, chưa có dữ liệu cá nhân, request API, tracking hoặc cloud call.

```sh
npm test
npm run build
npm run preview
```

Build kiểm tra TypeScript rồi xuất `dist/`. Preview ở
`http://127.0.0.1:4173`, chỉ dùng kiểm tra local. Test dùng render server để
kiểm tra route; chưa thay thế kiểm thử trình duyệt hoặc accessibility audit.
Khi deploy static host cần cấu hình SPA fallback về `index.html`.

Dependency được pin trong `package.json` và lock bằng `package-lock.json`.
Không tự đọc `.env` ở root; host/port hiện cố định trong npm scripts.
Không đưa secret vào biến `VITE_*` vì sẽ lộ trong bundle trình duyệt.

Compose dùng bản build qua Nginx, có `/health` và proxy `/api/` đến backend;
Vite dev server hiện chưa có proxy. Xem
[hướng dẫn Compose](../docs/local_compose.md).
