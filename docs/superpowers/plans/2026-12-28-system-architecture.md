# Kế hoạch triển khai kiến trúc hệ thống

> **Dành cho AI agent thực thi:** SUB-SKILL BẮT BUỘC: Dùng superpowers:executing-plans hoặc superpowers:subagent-driven-development để thực hiện từng công việc trong kế hoạch tính năng đã được duyệt. Các bước dùng cú pháp checkbox (`- [ ]`) để theo dõi. Tài liệu này sắp xếp trình tự triển khai kiến trúc đã duyệt; kế hoạch riêng của từng tính năng vẫn phải được phê duyệt trước khi viết code.

**Mục tiêu:** Triển khai từng phần kiến trúc modular monolith đã duyệt của SkillProof AI, từ nền tảng database/API hiện tại đến MVP chạy local đã được kiểm chứng.

**Kiến trúc:** React gọi FastAPI qua proxy `/api/` hiện có. FastAPI lưu job trong PostgreSQL; Python worker dùng chung code backend để nhận quyền xử lý job (claim) và công bố kết quả qua cơ chế fencing. KB/index dùng chung được tách khỏi input/index riêng tư của từng profile; evidence và roadmap là các service có tính xác định (deterministic), còn LLM tùy chọn chỉ diễn giải các dữ kiện đã được xác thực.

**Tech Stack:** React, TypeScript, Vite, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL + pgvector, Python worker, PyMuPDF, GitHub API, BGE-M3, BM25 và pytest. Dùng các phiên bản dependency đã được pin trong repository, trừ khi feature spec phê duyệt thay đổi.

**Spec:** [Kiến trúc hệ thống đã duyệt](../../architecture/system-architecture.md); [Thiết kế Database và Knowledge Base](../specs/database-knowledge-base-design.md); [Yêu cầu dự án](../../project_requirements.md); [Kế hoạch dự án](../../project_plan.md).

## Ràng buộc chung

- Một developer, mục tiêu 12 tuần, máy Mac M1 và ngân sách phần mềm bằng 0; số tuần trong roadmap là mục tiêu sắp xếp tiến độ, chưa phải thời hạn đã xác nhận.
- Giữ modular monolith và bảng job trong PostgreSQL. Không mặc định thêm Redis, Celery, Neo4j, Qdrant, LangGraph hoặc một AI service khác.
- Tách knowledge scope khỏi profile scope; pin phiên bản source, corpus, index và input. Xóa profile tuyệt đối không được xóa KB dùng chung.
- Không thực thi source code của repository. Giữ locator trang/file/dòng, quyền sử dụng nguồn và provenance; chặn nguồn không khả dụng khi trả kết quả.
- Ưu tiên local-first. Chỉ gọi cloud LLM khi privacy policy cho phép và người dùng chủ động đồng ý (opt-in); ngay cả payload chứa dữ kiện tối thiểu vẫn có thể làm lộ thông tin riêng tư.
- Evidence E0–E3 mô tả bằng chứng quan sát được, không phản ánh năng lực hoặc quyền tác giả code. Thiếu evidence không có nghĩa thiếu kỹ năng; thiếu citation phải abstain.
- Kiến trúc được duyệt không đồng nghĩa feature contract chưa được duyệt cũng được chấp thuận. Trước mỗi tính năng phức tạp, phải duyệt feature spec và kế hoạch chi tiết trong `docs/superpowers/` theo yêu cầu của `AGENTS.md`.
- Không commit, push, merge hoặc đánh dấu công việc trong roadmap hoàn thành khi chưa có chỉ dẫn của người dùng và kiểm chứng thực tế. Việc lập kế hoạch này không bao gồm viết code sản phẩm.

## Trọng tâm review

1. Worker có lease hết hạn trong lúc thực hiện I/O không được công bố kết quả khi tiếp tục chạy (Công việc 2).
2. Query của một profile không được truy xuất chunk, vector hoặc kết quả lịch sử của profile khác (Công việc 3–6).
3. Khi source bị chặn, các citation phụ thuộc phải trở thành không khả dụng, kể cả trong báo cáo cũ (Công việc 1, 5, 6).
4. Thao tác xóa diễn ra đồng thời với ghi file hoặc hoàn tất worker không được để sót dữ liệu riêng tư và không được tác động tới KB (Công việc 9).
5. Cloud provider không được nhận dữ kiện suy ra từ CV/repo khi chưa có policy cho phép và opt-in rõ ràng (Công việc 8).

## Phạm vi và nền tảng hiện tại

Repository đã có các Compose service `frontend`, `backend`, `db`; scaffold React Router; API FastAPI kiểm tra health, tạo/đọc profile và đọc trạng thái job theo scope; nền tảng ORM/Alembic Phase 1; các service phục vụ corpus pilot và metadata index; cùng các thao tác nền tảng enqueue/claim/heartbeat/recovery cho job. Repository **chưa** có worker runner, HTTP endpoint để enqueue, kho CV/JD/repo riêng tư, hybrid index, evidence engine, roadmap, LLM adapter hoặc luồng xóa dữ liệu. Taxonomy ESCO/O*NET được biên tập dưới dạng file, chưa nạp vào DB ứng dụng. Cần kiểm tra lại nền tảng này khi thực thi vì trạng thái repository có thể thay đổi.

Đây là **trình tự thực thi ở cấp kiến trúc**, không thay thế kế hoạch chi tiết của từng tính năng. [Kế hoạch triển khai database](database-knowledge-base.md) đã duyệt đã bao quát các công việc nền tảng hoàn thành; không thực hiện lại. Các công việc dưới đây xác định ranh giới phần mềm, dependency và acceptance test cho từng phần còn lại. Kế hoạch tính năng phải giải quyết các contract còn mở được nêu, xác định chính xác file và chữ ký hàm trước khi triển khai. Không coi việc duyệt riêng tài liệu này là cho phép triển khai mọi tính năng phía sau.

## Phân định trách nhiệm theo file

| Phần triển khai | File hiện có cần tái sử dụng | Phạm vi trách nhiệm đề xuất cho code mới, cần chốt trong feature spec |
|---|---|---|
| KB và job | `backend/app/{corpus,indexes,jobs,api_jobs}.py`, `backend/app/models/`, `backend/migrations/` | Adapter import KB, entry point/handler của worker và các test tập trung trong `backend/tests/` |
| Input riêng tư và repo | `backend/app/{profiles,api_profiles}.py`, `backend/app/models/` | Service/API nhập CV/JD; static ingestion cho repo và file gateway giới hạn theo scope |
| RAG và evidence | `backend/app/indexes.py`, `backend/app/corpus.py` | Build/retrieval index, service evidence/gap và API/test tương ứng |
| Roadmap và diễn giải | Các service KB và job hiện có | Service planner/progress, LLM adapter tùy chọn, privacy gate và test |
| Xóa dữ liệu và UI | Các service profile/job hiện có, `frontend/src/`, `docker-compose.yml` | Service/API xóa dữ liệu, UI S01–S09 và kiểm tra end-to-end |

Tên file module mới và chữ ký public được quyết định trong kế hoạch từng tính năng đã duyệt. Tránh tạo package chỉ để tương ứng với từng khối trên sơ đồ kiến trúc.

## Thứ tự thực hiện và các phần có thể kiểm chứng độc lập

### Công việc 1: Hoàn thiện công bố Knowledge Base dùng chung (Phase 1)

**Phụ thuộc:** Thiết kế database và phần triển khai nền tảng hiện có.

**Kết quả cần đạt:** Import có thể tái lập bộ taxonomy/tài nguyên pilot đã duyệt vào corpus đã niêm phong (sealed) và metadata index, kèm provenance về source/release/quyền sử dụng. Không âm thầm gộp identity ESCO với O*NET hoặc đưa các đề xuất kỹ năng LLM chưa duyệt vào dữ liệu chính thức.

**Điều kiện phê duyệt (Gate):** Chốt các quyết định biên tập taxonomy còn lại, quyền import và chính xác dataset revision được chấp nhận; giữ bất biến các ZIP do người dùng cung cấp. Dùng thiết kế/kế hoạch database hiện có làm căn cứ cho các invariant.

- [ ] Thêm test chạy với database cho release được chọn, tính duy nhất của source ID, alias mơ hồ, lookup nguồn bị chặn và import lặp; xác nhận test thất bại như dự kiến trước khi triển khai.
- [ ] Chỉ triển khai import adapter và migration/backfill cần cho release đã duyệt; công bố metadata index mới bằng service công bố có fencing hiện có.
- [ ] Chạy các test KB tập trung, bộ test backend liên quan và query đọc trên corpus/index đã pin. Ghi số lượng và provenance từ lần chạy thực tế.

### Công việc 2: Kết nối API, job PostgreSQL và worker (Phase 1; REQ-11)

**Phụ thuộc:** Các thao tác nền tảng trong `jobs.py` hiện có. Tính năng sở hữu job phải chốt một loại job và payload thực tế; không xây worker framework rỗng.

**Kết quả cần đạt:** Với thao tác bất đồng bộ đầu tiên được duyệt, frontend/API có thể tạo job, nhận `202 Accepted`, polling route trạng thái theo scope và quan sát worker claim, heartbeat, hoàn tất qua cơ chế fencing trong PostgreSQL. API không gọi trực tiếp worker.

**Điều kiện phê duyệt (Gate):** Duyệt cách khởi chạy worker, loại job đầu tiên, request fingerprint, response contract và các mã lỗi an toàn. Tái sử dụng `GET /api/v1/profiles/{profile_id}/jobs/{job_id}` hiện có; không tạo thêm route trạng thái thứ hai.

- [ ] Kiểm thử POST retry với fingerprint giống/khác nhau, mã 202 và polling theo scope; kiểm thử hai worker tranh chấp, lease hết hạn, publisher công bố muộn và hết số lần retry. Xác nhận test thất bại trước khi kết nối handler đầu tiên.
- [ ] Thêm entry point/handler của worker cho đúng loại job đó và API route thuộc cùng tính năng; giữ I/O ngoài DB transaction và công bố kết quả dưới cơ chế lease/scope fence hiện có.
- [ ] Chạy test API/job tập trung và smoke test Compose local với một worker process. Xác nhận job vẫn tồn tại sau khi API khởi động lại và attempt cũ không thể công bố kết quả.

### Công việc 3: Thêm input CV/JD đã xác nhận và kho lưu trữ riêng tư (Phase 2; REQ-01–02, REQ-12)

**Phụ thuộc:** Profile scope, lookup KB và luồng job nếu extraction chạy bất đồng bộ.

**Kết quả cần đạt:** Bản nháp có thể sửa, snapshot CV/JD bất biến sau xác nhận, locator nguồn, ứng viên chuẩn hóa kỹ năng (skill normalization) và phân biệt yêu cầu bắt buộc/ưu tiên (required/preferred) trong JD. Người dùng xác nhận để giải quyết trường hợp mơ hồ; file riêng tư được giới hạn scope và đưa vào danh mục để xóa về sau.

**Điều kiện phê duyệt (Gate):** Duyệt feature spec và kế hoạch CV/JD, gồm contract upload/nhập thủ công, policy cho kỹ năng chưa biết, cấu trúc file riêng tư, loại file cho phép, giới hạn kích thước và đăng ký dữ liệu cần xóa. Chuẩn bị tập con development có nhãn và tập test giữ riêng (held-out) ngay tại đây, không đợi Phase 9.

- [ ] Kiểm thử cách ly hai profile, khả năng sửa bản nháp so với tính bất biến sau xác nhận, PDF sai định dạng/rỗng, alias mơ hồ và nhãn required/preferred; xác nhận test thất bại trước khi triển khai.
- [ ] Triển khai API/service đã duyệt, extraction bằng PyMuPDF và xử lý file theo scope; không mặc định đưa CV/JD vào code-evidence index.
- [ ] Chạy test tính năng và đối chiếu locator, quyền sử dụng, danh mục artifact riêng tư với input thực tế.

### Công việc 4: Thêm GitHub static ingestion tùy chọn (Phase 3; REQ-03, REQ-05)

**Phụ thuộc:** Kho lưu trữ riêng tư và mô hình source có quản lý phiên bản.

**Kết quả cần đạt:** Snapshot được pin theo commit, extraction tĩnh từ Python AST/config/dependency, locator file/dòng và trạng thái Partial vẫn sử dụng được khi có lỗi từ bên ngoài.

**Điều kiện phê duyệt (Gate):** Duyệt feature spec/kế hoạch repo, các giới hạn, cách xử lý license, loại trừ secret và xác định thành phần thuộc snapshot. Chuẩn bị repo fixture được phép sử dụng và nhãn evidence.

- [ ] Kiểm thử HEAD thay đổi sau khi pin, repo không truy cập được, file chứa secret, đường dẫn không an toàn, cú pháp sai và output Partial; xác nhận test thất bại trước khi triển khai.
- [ ] Chỉ triển khai đọc GitHub và static parsing; không cài dependency hoặc thực thi code đã tải xuống.
- [ ] Chạy test tính năng và xác minh mọi chunk tạo ra đều trỏ tới commit đã pin và đường dẫn nguồn được phép.

### Công việc 5: Xây dựng hybrid retrieval dùng chung và riêng tư (Phase 4; REQ-05–06)

**Phụ thuộc:** KB đã công bố, snapshot repo và vòng đời index đã duyệt.

**Kết quả cần đạt:** Tách normalization/resource index dùng chung khỏi code-evidence index riêng tư. Mỗi lần build hybrid index phải pin BGE-M3 revision, vector 1024 chiều, artifact/config BM25, thành phần chunk và provenance; query thực hiện BM25 + dense cosine, RRF và các rule trong đúng purpose/scope/version.

**Điều kiện phê duyệt (Gate):** Duyệt feature spec/kế hoạch retrieval và lựa chọn lưu trữ BM25 sau smoke test bộ nhớ trên Mac M1. Metadata lookup không được tính là hybrid retrieval. Tạo nhãn query–relevance cho tập development trước khi tuning.

- [ ] Kiểm thử sai scope, phiên bản lỗi thời, thiếu artifact, nguồn bị chặn, locator lỗi thời và trộn index riêng tư/dùng chung; xác nhận test thất bại trước khi triển khai.
- [ ] Triển khai build/validate/activate và retrieval qua interface riêng cho từng purpose; giữ exact vector search làm baseline.
- [ ] Chạy test retrieval tập trung, so sánh BM25/dense/hybrid trên tập dev và xác minh query dùng chung không trả về kết quả riêng tư.

### Công việc 6: Tạo báo cáo evidence và khoảng cách kỹ năng (Phase 5; REQ-07–08)

**Phụ thuộc:** Input đã xác nhận và retrieval; repo vẫn là tùy chọn.

**Kết quả cần đạt:** Evidence E0–E3, coverage theo required/preferred và gap report có citation cùng cơ chế abstention. Analysis pin các ID input/corpus/index; vẫn lập được báo cáo khi không có repo hoặc ở trạng thái Partial.

**Điều kiện phê duyệt (Gate):** Duyệt evidence rubric, citation contract và cách xử lý mẫu số trong feature spec/kế hoạch tương ứng. Chuẩn bị các ca E-level và citation/abstention có nhãn trong quá trình triển khai.

- [ ] Kiểm thử kỹ năng tự khai không có code, evidence chỉ có dependency so với logic triển khai, mẫu số bằng 0, citation không hỗ trợ kết luận, nguồn bị chặn và đọc chéo profile; xác nhận test thất bại trước khi triển khai.
- [ ] Triển khai service phân loại/lập báo cáo deterministic và API đọc; không dùng similarity hoặc output LLM để quyết định E-level.
- [ ] Chạy test tính năng và đối chiếu locator trong báo cáo với phiên bản nguồn đã pin.

### Công việc 7: Tạo roadmap học tập và theo dõi tiến độ (Phase 6; REQ-09–10)

**Phụ thuộc:** Gap report, prerequisite graph đã review và metadata tài nguyên học tập.

**Kết quả cần đạt:** Thứ tự prerequisite không có chu kỳ, đề xuất tài nguyên, phân bổ ngân sách giờ học, backlog và theo dõi tiến độ/đánh giá lại mà không ghi đè analysis trước đó.

**Điều kiện phê duyệt (Gate):** Duyệt policy về graph/độ ưu tiên/thời gian và feature spec/kế hoạch. Biên tập các link tài nguyên được phép sử dụng và evidence cho prerequisite; giữ `estimated_hours` là NULL khi chưa biết.

- [ ] Kiểm thử chu kỳ, thiếu prerequisite, ngân sách quá ít, thiếu số giờ, tài nguyên bị chặn và yêu cầu tiến độ học không làm thay đổi E-level; xác nhận test thất bại trước khi triển khai.
- [ ] Triển khai planner và API roadmap/progress có quản lý phiên bản, dùng graph đã duyệt và analysis đã pin.
- [ ] Chạy test planner và đối chiếu các trường hợp khả thi/không khả thi với ràng buộc đã duyệt.

### Công việc 8: Thêm adapter diễn giải tùy chọn (Phase 7; REQ-12–13)

**Phụ thuộc:** Dữ kiện từ báo cáo và roadmap đã được xác thực; output deterministic đã sử dụng được.

**Kết quả cần đạt:** Mặc định diễn giải bằng provider local hoặc template, có structured output được xác thực và fallback sang template khi provider lỗi. Cloud là tùy chọn, chỉ được dùng khi policy cho phép và có opt-in rõ ràng.

**Điều kiện phê duyệt (Gate):** Duyệt lựa chọn provider, payload allowlist, cách lưu/thu hồi consent và feature spec/kế hoạch; không mặc định dùng provider trả phí hoặc cloud.

- [ ] Kiểm thử không có consent, policy từ chối, dữ kiện chứa thông tin suy luận, prompt injection trong văn bản nguồn, timeout và citation được sinh ra nhưng không hỗ trợ kết luận; xác nhận test thất bại trước khi triển khai.
- [ ] Triển khai adapter không phụ thuộc provider và privacy gate sau bước tạo báo cáo deterministic; từ chối hoặc fallback khi output không có căn cứ hỗ trợ.
- [ ] Chạy test tính năng và kiểm tra fixture cho lời gọi ra ngoài để chứng minh mặc định không phát sinh request lên cloud.

### Công việc 9: Hoàn thiện xóa profile và lịch sử (Phase 8; REQ-10, REQ-14)

**Phụ thuộc:** Mỗi kho dữ liệu riêng tư tạo trong Công việc 3–8 đều có danh mục dữ liệu cần xóa và cơ chế writer fence.

**Kết quả cần đạt:** Xóa profile trên SQL, file, vector và cache, có trạng thái lỗi cho phép retry; giữ KB dùng chung và chỉ cho phép truy cập lịch sử của profile còn active.

**Điều kiện phê duyệt (Gate):** Duyệt contract xác nhận/polling xóa dữ liệu cuối cùng và policy cho log/temp/backup riêng tư trong security/privacy spec/kế hoạch trước khi tuyên bố đã xóa hoàn toàn. Ý định xóa (deletion intent) và worker fencing phải được thiết kế ngay khi kho riêng tư xuất hiện ở Công việc 3, không hoãn tới công việc này.

- [ ] Kiểm thử ghi/xóa đồng thời, worker hoàn tất sau khi fence có hiệu lực, cleanup bị gián đoạn, xóa lặp, artifact riêng tư còn sót và KB dùng chung không bị thay đổi; xác nhận test thất bại trước khi triển khai.
- [ ] Triển khai service/API xóa dữ liệu và quy tắc đọc lịch sử đã duyệt; không báo thành công khi cleanup chưa hoàn tất.
- [ ] Chạy kiểm tra tích hợp quét dữ liệu còn sót và các test scope isolation; ghi thời gian xóa thực tế để đối chiếu mục tiêu 60 giây cho trường hợp thông thường trong yêu cầu.

### Công việc 10: Tích hợp UI, đánh giá và phát hành (Phase 9–11; REQ-15–17)

**Phụ thuộc:** Công việc 1–9. UI nên được phát triển cùng tính năng tương ứng; công việc này xử lý các khoảng trống tích hợp giữa tính năng còn lại.

**Kết quả cần đạt:** Luồng S01–S09 hoàn chỉnh, polling job theo scope cùng trạng thái lỗi/Partial, tập held-out đã freeze, kết quả đánh giá đo thực tế và bản cài đặt local sạch/release candidate.

**Điều kiện phê duyệt (Gate):** Duyệt spec/kế hoạch tích hợp và đánh giá, quyền sử dụng dữ liệu, benchmark rubric và tiêu chí phát hành. Chuẩn bị nhãn development trong Công việc 3–7; freeze dữ liệu held-out trước khi đo ở Phase 10.

- [ ] Chạy frontend build, test API contract và end-to-end với backend thật cho luồng CV/JD → review → báo cáo → roadmap, gồm repo tùy chọn, lịch sử và xóa dữ liệu.
- [ ] Freeze dữ liệu test có nhãn sau khi kiểm tra trùng lặp/rò rỉ dữ liệu; chạy các đánh giá retrieval, evidence, citation, roadmap, privacy, latency/RAM và usability đã quy định. Báo giá trị và lỗi thực tế, không dùng giá trị dự kiến làm kết quả.
- [ ] Chạy regression test và smoke test cài đặt sạch/ARM64; chỉ cập nhật README, trạng thái kiến trúc và roadmap cho công việc đã kiểm chứng. Release/publish cần chỉ dẫn riêng của người dùng.

## Bàn giao và kiểm soát thay đổi

- Thực hiện Công việc 1–10 theo thứ tự dependency, với các kế hoạch tính năng nhỏ có thể kiểm chứng. Nền tảng database đã hoàn thành là dependency, không phải công việc cần làm lại.
- Quyết định được đánh dấu **Điều kiện phê duyệt (Gate)** phải được giải quyết trong feature spec/kế hoạch tương ứng trước khi viết code tính năng đó. Nếu thiết kế tính năng đã duyệt thay đổi interface hoặc lựa chọn lưu trữ nêu tại đây, cập nhật đồng thời kế hoạch này và tài liệu kiến trúc trước khi triển khai.
- Sau mỗi tính năng: review diff, chạy test liên quan, báo chính xác lệnh/kết quả và chỉ đánh dấu các checkbox đã hoàn thành trong `docs/project_plan.md`.
- Kế hoạch này sẵn sàng để chủ dự án review. Việc soạn tài liệu không bao gồm triển khai hoặc chạy test sản phẩm.
