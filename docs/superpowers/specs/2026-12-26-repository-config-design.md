# .gitignore và .env.example

## Thiết kế đã duyệt

Hoàn thiện hai file hiện đang trống để loại secret/dữ liệu riêng tư khỏi Git
và mô tả cấu hình local dự kiến. Không tạo `.env` thật, cài dependency,
triển khai ứng dụng, chốt dependency/provider hoặc tự commit.

## Phương án và giới hạn

Chọn quy tắc theo loại artifact và thư mục dữ liệu nhạy cảm thay vì bỏ qua
toàn bộ `data/`, `evaluation/` hoặc mọi PDF/JSON. Cách sau sẽ che mất manifest,
fixture được phép và tài liệu nguồn.

- Bỏ qua `.env` và các biến thể ở mọi cấp, giữ `.env.example`; secret/key,
  môi trường Python, cache/test output, dependency/build frontend, log và
  artifact runtime.
- Dữ liệu thực đặt trong `data/private/`, `data/raw/`, `data/processed/`,
  `data/uploads/`, `data/repositories/`, `data/models/`, `data/indexes/` và
  `evaluation/private/`, `evaluation/results/`; các thư mục này không track.
  Manifest đặt ở `data/manifests/`, fixture đã rà soát ở `evaluation/fixtures/`.
- Giữ file nguồn, lockfile, template `.env.example`, manifest và fixture
  hợp lệ được Git nhìn thấy. Không tự coi dữ liệu ngoài thư mục ignored là an toàn.
- `.env.example`: cấu hình local dự kiến, ghi rõ chưa có code tiêu thụ:
  host loopback, port backend/frontend, PostgreSQL local, đường dẫn dữ liệu
  private, tắt cloud mặc định; credential/token để trống và có chú thích.
- `.gitignore` không thay thế secret scanner, không loại file đã track và
  không chứng minh toàn workspace không có secret.

## Nghiệm thu

`git check-ignore --no-index` kiểm tra cả ca phải ignored và phải được giữ.
Kiểm tra key cấu hình không trùng, credential trống, loopback và cloud off.
Không bổ sung build/test sản phẩm; chỉ gạch task roadmap sau verify.
