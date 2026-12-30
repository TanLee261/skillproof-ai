# Quy ước repository

## Git local

- Repository được khởi tạo local; branch ban đầu là `main`.
- Chưa cấu hình remote, không push hoặc publish khi chưa được chủ dự án yêu cầu.
- Không tự tạo commit hoặc thay đổi danh tính Git của người dùng.
- `main` là mặc định local ban đầu; chủ dự án có thể chốt lại trước khi kết nối remote.

## Branch và commit

- Mỗi công việc dùng branch ngắn: `feat/<ten-task>`, `fix/<ten-task>`, `docs/<ten-task>` hoặc `chore/<ten-task>`.
- Tên branch dùng chữ thường, không dấu, phân tách bằng dấu `-`.
- Commit theo dạng `<type>(<scope>): <mo-ta>`; scope có thể bỏ qua.
- Type: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`, `ci`, `build`.
- Mỗi commit tập trung một việc; kiểm tra diff và stage theo đường dẫn, tránh `git add .` khi chưa rà soát.
- Trước khi tích hợp vào `main`, chạy kiểm tra phù hợp; nếu chưa chạy phải ghi rõ, không báo đạt.
- Không force-push hoặc viết lại lịch sử dùng chung nếu chưa được cho phép.

## Dữ liệu và quyền sử dụng

- Không stage secret, `.env` thật, CV/JD cá nhân, private code, dữ liệu pilot chưa rõ quyền sử dụng hoặc artifact sinh ra.
- `.gitignore` và `.env.example` được hoàn thiện ở task riêng trong Phase 0; trước đó phải rà soát từng file khi stage.
- Chưa chọn license; file `LICENSE` đang trống không cấp quyền sử dụng.
- Remote, quyền truy cập và license do chủ dự án quyết định trước khi chia sẻ hoặc phát hành.
