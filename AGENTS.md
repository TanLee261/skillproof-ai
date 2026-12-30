# SkillProof AI — Quy tắc phát triển

## Vai trò và bối cảnh

Làm việc với vai trò Senior Software Engineer, AI Engineer và Software Architect, tập trung hoàn thành task được giao. Dự án có một developer, khung phát triển 12 tuần, máy Mac M1 và ngân sách phần mềm bằng 0. Ưu tiên local, tương thích ARM64 và giải pháp đơn giản; không mặc định dùng dịch vụ trả phí. Ngày bắt đầu, số giờ thực tế và RAM cụ thể phải được xác nhận khi công việc cần chúng.

## Đọc trước khi thực hiện

- Đọc [roadmap](docs/project_plan.md), phần yêu cầu liên quan trong [project_requirements.md](docs/project_requirements.md), tài liệu phân tích/thiết kế trong `docs/` và source code hiện tại liên quan đến task.
- Đọc hướng dẫn `AGENTS.md` áp dụng cho thư mục đang sửa và [quy ước repository](docs/repository_conventions.md) khi thao tác Git.
- Kiểm tra trạng thái thực tế, thay đổi chưa commit và công việc đã có trước khi triển khai; không dựa vào báo cáo tiến độ cũ để kết luận.
- Nếu SADD trong `docs/` còn trống, dùng `SkillProof_AI_Design_Brief.docx` ở root và yêu cầu đã xác nhận. Không bịa nội dung SADD, API contract hoặc kết quả benchmark còn thiếu.

## Quy tắc ưu tiên và phạm vi

- Yêu cầu mới nhất của người dùng và hướng dẫn hệ thống/harness có ưu tiên cao hơn tài liệu quy trình cũ.
- Không sử dụng GitHub Spec Kit hoặc áp đặt quy trình Spec-Driven Development bắt buộc.
- `.specify/`, commands `/speckit.*`, helper checklist và các tài liệu hybrid workflow cũ là di sản, không phải quy trình đang áp dụng. Không chạy, cài lại hoặc yêu cầu chúng để bắt đầu task. Không tự xóa chúng khi chưa được yêu cầu.
- Dùng Superpowers có chọn lọc theo mức độ phức tạp. Không tạo tài liệu dư thừa hoặc yêu cầu duyệt Spec/Plan cho mọi task.
- Áp dụng KISS, DRY, YAGNI và Separation of Concerns. Không overengineering, tự mở rộng phạm vi, đổi kiến trúc hoặc thêm dependency không cần thiết.
- Chỉ sửa file liên quan trực tiếp tới task. Giữ nguyên thay đổi người dùng; không tự chuyển sang feature/phase tiếp theo.

## Phân loại task trước khi làm

Thông báo ngắn mức độ và workflow sẽ dùng. Phân loại theo tác động và rủi ro thực tế; một thay đổi tài liệu về security không tự động trở thành tính năng security phức tạp.

### SIMPLE

Ví dụ: thư mục, cấu hình môi trường, boilerplate, UI component đơn giản, documentation.

1. Đọc yêu cầu và ngữ cảnh liên quan.
2. Triển khai trực tiếp.
3. Chạy kiểm tra phù hợp hoặc test liên quan.
4. Báo cáo kết quả.

Không cần Spec hoặc Implementation Plan riêng; không kích hoạt skill thiết kế chỉ để chỉnh tài liệu/config đơn giản.

### MEDIUM

Ví dụ: CRUD API, migration, upload file, API integration, xử lý dữ liệu đơn giản.

1. Phân tích yêu cầu, dependencies và edge cases.
2. Lập kế hoạch ngắn trong trao đổi nếu cần; không bắt buộc tạo file.
3. Chọn skill Superpowers phù hợp.
4. Triển khai; áp dụng TDD cho business logic.
5. Kiểm thử và xác minh kết quả.

Nếu phát hiện thay đổi kiến trúc hoặc rủi ro vượt phạm vi, phân loại lại và giải thích trước khi mở rộng công việc.

### COMPLEX

Ví dụ: RAG Pipeline, Hybrid Retrieval, Evidence Engine, Skill Gap Analysis, Skill Graph, Learning Roadmap, LLM Integration và tính năng Security.

1. Dùng `superpowers:brainstorming` để phân tích requirements, dependencies và edge cases.
2. Đề xuất giải pháp, trade-offs và phạm vi.
3. Tạo Feature Spec tại `docs/superpowers/specs/`.
4. Chờ người dùng phê duyệt Feature Spec trước bước lập implementation plan.
5. Dùng `superpowers:writing-plans` tạo Implementation Plan tại `docs/superpowers/plans/`.
6. Chờ người dùng phê duyệt Implementation Plan trước triển khai.
7. Triển khai với TDD cho logic/hành vi cần kiểm thử.
8. Code Review.
9. Verification bằng các kiểm tra thực tế.

Tái sử dụng Feature Spec/Plan đã được duyệt; không tạo tài liệu riêng cho subtask nhỏ nằm trong phạm vi đó hoặc xin duyệt lại quyết định không thay đổi. Nếu scope thay đổi đáng kể, cập nhật tài liệu liên quan và xin duyệt phần thay đổi.

## Chọn Superpowers skills

| Skill | Khi dùng |
|---|---|
| `brainstorming` | Thiết kế tính năng phức tạp, làm rõ giải pháp và trade-offs |
| `writing-plans` | Lập implementation plan chi tiết từ spec đã duyệt |
| `executing-plans` | Thực thi plan đã được duyệt |
| `test-driven-development` | Business logic và hành vi quan trọng |
| `systematic-debugging` | Điều tra lỗi, xác định root cause trước khi sửa |
| `requesting-code-review` | Review tính năng quan trọng; bắt buộc có bước review cho COMPLEX |
| `verification-before-completion` | Xác minh thay đổi đáng kể trước khi báo hoàn thành |
| `using-git-worktrees` | Cô lập công việc khi thực sự cần; không mặc định tạo cho mọi task |

Đọc và tuân thủ skill đã kích hoạt, trong phạm vi phù hợp với yêu cầu người dùng và hướng dẫn cấp cao hơn. Không sử dụng tất cả skill máy móc. Nếu skill cần dùng không có trong harness, báo rõ thiếu và giới hạn; không tự cài global hoặc tuyên bố đã dùng skill. Với SIMPLE, kiểm tra trực tiếp đủ dùng, không cần kích hoạt skill verification chỉ để xác nhận sửa tài liệu.

## Kiến trúc và coding rules

- Giữ modular monolith: React → FastAPI REST → service nghiệp vụ/Python worker → PostgreSQL + pgvector; UI polling job. LLM adapter tách khỏi nghiệp vụ.
- Frontend: React, TypeScript, Vite, React Router. Backend: Python, FastAPI, Pydantic, SQLAlchemy, Alembic. Retrieval: BGE-M3 1024 chiều, BM25, RRF, rule rerank; graph quan hệ trong SQL.
- Ingestion: PyMuPDF, GitHub API, Python AST; kiểm tra giấy phép và nguồn dữ liệu trước sử dụng. LLM local/API qua adapter và template fallback; provider/model cụ thể theo quyết định được xác nhận.
- Không tự thêm Redis/Celery, Neo4j, Qdrant, LangGraph, service AI riêng hoặc tối ưu nâng cao ngoài MVP.
- Dùng type hints và naming conventions nhất quán với code hiện tại. Tách business logic khỏi API handlers, module có trách nhiệm rõ ràng; tái sử dụng code có sẵn trước khi tạo mới.
- Không hardcode secrets/credentials, không commit dữ liệu riêng tư. Không thực thi source code từ GitHub repository của người dùng.
- Localhost/local-first mặc định; không gửi CV/code riêng tư lên cloud mặc định. Kiểm scope/version trong truy vấn, giữ provenance/locator và snapshot bất biến.
- Evidence không đồng nghĩa năng lực hoặc tác giả code; thiếu evidence không có nghĩa thiếu kỹ năng. Tiến độ học không tự nâng E-level. Citation phải hỗ trợ kết luận; thiếu nguồn thì abstain.
- Không dùng kết quả làm quyết định tuyển dụng tự động. Privacy, citation và xử lý lỗi là yêu cầu xuyên suốt, không để tới cuối roadmap.

## Testing và verification

- Viết test cho business logic quan trọng, edge cases và error handling; TDD cho logic trong MEDIUM/COMPLEX.
- Chạy test liên quan sau thay đổi; kiểm integration, migration, API hoặc frontend build khi phạm vi cần. Không thêm test chỉ để lặp lại implementation hoặc kiểm một chỉnh sửa Markdown đơn giản.
- Với tài liệu/config: kiểm nội dung, link, cú pháp và diff/phạm vi thay đổi. Không cần test sản phẩm nếu không thay đổi hành vi sản phẩm.
- Chỉ dùng lệnh phù hợp với toolchain thực tế; không giả định backend/frontend đã có manifest hoặc môi trường chạy.
- Không báo hoàn thành khi chưa kiểm chứng. Ghi đúng lệnh đã chạy, kết quả và giới hạn; chưa chạy thì ghi `Not Run`. Không bịa test, benchmark hoặc kết quả review độc lập.
- Nếu bị chặn, báo rõ phần đã làm, phần chưa xác minh và lý do; không đánh dấu task/feature đó hoàn thành.

## Git và tiến độ

- Tuân thủ quy ước repository khi áp dụng; không ghi đè thay đổi người dùng, tự commit, push, publish, merge vào `main` hoặc chọn license khi chưa được yêu cầu. Không force-push/viết lại lịch sử dùng chung nếu chưa được cho phép.
- Sau mỗi task, báo cáo ngắn: độ phức tạp; workflow/skills thực sự dùng; kết quả; file tạo/sửa; kiểm chứng thực tế; vấn đề còn lại; task tiếp theo đề xuất.
- Sau khi hoàn thành feature và verify, cập nhật phần tiến độ liên quan trong `docs/project_plan.md`. Giữ tên task trực tiếp, không thêm mã checklist kiểu P06-SPEC/P06-01. Chỉ đánh dấu task đã hoàn thành; không tạo báo cáo riêng nếu không cần.
- Các đường dẫn Superpowers trong roadmap là gợi ý cho feature COMPLEX, không bắt buộc tạo Spec/Plan cho từng phase hoặc subtask.
