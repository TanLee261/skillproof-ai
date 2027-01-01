# Project Plan - SkillProof AI

Tài liệu này là roadmap chính của hệ thống. Mỗi phase ghi rõ mục đích, kết quả mong đợi và tác dụng của từng task để biết cần làm gì và vì sao cần làm.

Roadmap dùng 12 tuần bạn cung cấp, tương ứng Phase 0–11. Tuần là thứ tự dự kiến, chưa phải deadline cố định. Cách trình bày theo [project_plan của scheduling_platform](https://github.com/WestTand/scheduling_platform/blob/main/docs/project_plan.md).

Yêu cầu, ngưỡng nghiệm thu, bảng truy vết và quyết định còn mở được giữ tại [Yêu cầu và nghiệm thu](project_requirements.md). Nguồn nghiệp vụ là [Design Brief](../SkillProof_AI_Design_Brief.docx); SADD đầy đủ chưa có trong workspace.

## Trello Lists

- Backlog: ý tưởng/chức năng chưa đưa vào phase; E4 và tối ưu nâng cao để sau MVP.
- Phase 0 - Project Foundation: Tạo môi trường local có thể chạy lại và phát hiện sớm giới hạn phần cứng.
- Phase 1 - Database & Knowledge Base: Xây nền dữ liệu, version, scope và job để các luồng nghiệp vụ dùng chung.
- Phase 2 - CV & JD Processing: Chuyển CV/JD thành dữ liệu kỹ năng được người dùng kiểm tra trước khi phân tích.
- Phase 3 - GitHub Static Analysis: Thu bằng chứng code từ repository tùy chọn bằng phân tích tĩnh.
- Phase 4 - Hybrid RAG Retrieval: Truy xuất skill, code evidence và learning resources trong đúng scope/version.
- Phase 5 - Evidence Engine & Skill Gap: Chuyển dữ kiện thành báo cáo evidence coverage có quy tắc và nguồn hỗ trợ.
- Phase 6 - Skill Graph & Learning Roadmap: Tạo lộ trình học theo prerequisite và thời gian có thể theo dõi.
- Phase 7 - LLM Integration: Bổ sung diễn giải ngôn ngữ cho facts đã kiểm chứng.
- Phase 8 - Security & Privacy: Hoàn thiện lịch sử, cài đặt và vòng đời xóa dữ liệu xuyên kho.
- Phase 9 - System Integration & MVP: Tích hợp toàn hệ thống và chuẩn bị MVP candidate cùng bộ test đóng băng.
- Phase 10 - Evaluation & Benchmark: Đo chất lượng và hiệu năng thực tế trên bộ test đã đóng băng.
- Phase 11 - Release & Documentation: Hoàn thiện bản bàn giao từ kết quả evaluation.
- Done: task đã hoàn thành và có bằng chứng verify.

## Current Progress Summary

- Phase 0: các task nền tảng trong checklist đã được đánh dấu hoàn thành; có frontend/backend scaffold, Docker Compose, pilot và kết quả smoke BGE-M3. Đây chưa phải MVP tích hợp.
- Phase 1: đã có migration/schema nền, Profile API, Job status API, pilot Knowledge Base và tập taxonomy dẫn xuất r3. Worker runner, API khởi tạo job `202`, tích hợp retry/index version và chuẩn hóa liên nguồn vẫn đang mở theo checklist.
- Phase 2: luồng nhập và review CV/JD qua S02/S03 đã kết nối API; kiểm thử lifecycle trên PostgreSQL tạm. Đánh giá extraction trên dev set vẫn đang mở.
- Phase 3–11: chưa có feature hoàn chỉnh được đánh dấu hoàn thành.
- Taxonomy hiện ghi 387 ID ESCO, 19 ID O*NET và 11 ID SkillProof AI; số kỹ năng canonical liên nguồn chưa xác định. CV/JD, repo và tài nguyên học quy mô mục tiêu chưa được thu thập.
- Có kiểm thử backend và smoke test nền đã ghi trong tài liệu liên quan. Benchmark chất lượng RAG, usability và release gate: Not Run.
- Quy trình hiện hành: phân loại SIMPLE/MEDIUM/COMPLEX theo [AGENTS.md](../AGENTS.md), dùng Superpowers có chọn lọc; không dùng Spec Kit hoặc bắt buộc Spec/Plan cho mọi task.

## Phase 0 - Project Foundation

Mục đích: Tạo môi trường local có thể chạy lại và phát hiện sớm giới hạn phần cứng.

Kết quả mong đợi: Backend, frontend và PostgreSQL + pgvector khởi động được; có smoke test và hướng dẫn setup.

Tuần dự kiến: Week 01. Phụ thuộc: Không.

- [x] Tạo cấu trúc thư mục dự án
  - Đã có backend/, frontend/, data/, evaluation/, scripts/, docs/ và .github/.
  - Các file cấu hình đang trống; task này chưa chứng minh môi trường chạy được.
- [x] Viết project_plan.md theo roadmap 12 tuần
  - Theo dõi phase, task và deliverable bằng tên công việc trực tiếp.
- [x] ~~Khởi tạo Git và quy ước repository~~
  - Theo dõi thay đổi; remote, branch và license cần chốt, không tự publish.
- [x] ~~Thiết lập project_plan.md và quy tắc phát triển trong AGENTS.md~~
  - Phân loại SIMPLE/MEDIUM/COMPLEX; dùng Superpowers có chọn lọc, bỏ quy trình Spec Kit bắt buộc. Chưa triển khai feature sản phẩm.
- [x] ~~Hoàn thiện .gitignore và .env.example~~
  - Loại dữ liệu cá nhân/secret khỏi Git và mô tả cấu hình cần thiết.
- [x] ~~Khởi tạo Python environment và thiết lập pytest~~
  - Cô lập dependency và tạo nền kiểm thử cho backend.
- [x] ~~Khởi tạo backend FastAPI và frontend React/Vite theo stack được xác nhận~~
  - Tạo điểm bắt đầu cho API và UI; chưa thêm service AI độc lập ngoài modular monolith của brief.
- [x] ~~Cấu hình Docker Compose và health check local~~
  - Kiểm tra backend, frontend, DB/vector hoạt động cùng nhau; địa chỉ health endpoint chốt trong spec.
- [x] ~~Smoke test BGE-M3/vector 1024 chiều và đo RAM~~
  - Đánh giá khả năng chạy trên máy mục tiêu trước khi xây ingestion lớn.
- [x] ~~Chuẩn bị data pilot và manifest quyền sử dụng~~
  - Có dữ liệu nhỏ hợp lệ để thử pipeline; kiểm tra license trước sử dụng.
- [x] ~~Viết README và chạy lại setup sạch~~
  - Chứng minh người khác có thể tái lập môi trường từ hướng dẫn.

Superpowers Documents (dự kiến cho phạm vi COMPLEX):

- `docs/superpowers/specs/project-foundation-design.md`
- `docs/superpowers/plans/project-foundation.md`

## Phase 1 - Database & Knowledge Base

Mục đích: Xây nền dữ liệu, version, scope và job để các luồng nghiệp vụ dùng chung.

Kết quả mong đợi: Có schema/migration, KB pilot, dữ liệu có provenance và worker lifecycle được kiểm thử.

Tuần dự kiến: Week 02. Phụ thuộc: Phase 0.

- [x] Thiết kế database schema từ brief và spec đã duyệt
  - Đối chiếu SADD đầy đủ khi có; file SADD hiện trống nên chưa thể dùng làm nguồn schema.
- [x] Thiết lập SQLAlchemy và Alembic Migration
  - Mapping domain sang PostgreSQL và quản lý thay đổi schema.
- [x] Tạo migration và kiểm tra trên database sạch
  - Chứng minh schema triển khai được và quan hệ dữ liệu đúng.
- [x] ~~Xây dựng Profile API và Job API~~
  - Đã triển khai Profile API tạo/đọc hồ sơ và Job API đọc trạng thái theo scope profile active, kiểm thử trên PostgreSQL tạm; API khởi tạo tác vụ `202` thuộc công việc worker/polling riêng bên dưới.
- [x] ~~Thu thập dữ liệu ESCO và O*NET~~
  - Đã lưu ZIP gốc ESCO v1.2.1 và O*NET 31.1 trong `data/raw/` (không theo dõi bằng Git); tập local có 387 URI kỹ năng ESCO và 19 Element ID kỹ năng O*NET, 11 nhóm vai trò từ nghề ESCO (4 nhóm ISCO thực), pin provenance/checksum theo manifest. Số kỹ năng canonical liên nguồn chưa xác định.
- [x] Nạp taxonomy, alias Việt/Anh, learning resources và skill relations pilot
  - Tạo canonical skill và graph đầu vào cho normalization/roadmap.
- [x] Chuẩn bị rubric và mẫu đánh giá từ đầu
  - Xác định cách gán nhãn extraction, retrieval, evidence, citation và roadmap; ghi người rà soát và nguồn từng nhãn. Tạo mẫu dev/test tách theo profile và repo lineage, bổ sung dần ở các phase sau.
  - Đã có [rubric và protocol starter-v1](../evaluation/README.md), template và 18 ca giả lập (12 dev/6 test minh họa), kiểm locator/provenance và không giao profile/lineage. Chủ dự án đã rà soát và duyệt rubric, 18 nhãn và định nghĩa `unscheduled`; [biên bản duyệt](../evaluation/reviews/starter-v1-owner-approval.json) pin checksum và ghi trạng thái hiện tại `reviewed`. Chưa freeze gold holdout nghiệm thu. Benchmark `Not Run`; D5/D6 vẫn mở.
- [x] ~~Chuẩn hóa dữ liệu và loại bỏ trùng lặp~~
  - Review r2 giữ 3 quan hệ nghề `close`, Data Scientist `related`/`close` chưa chắc chắn và `exact` bị từ chối; SQL giữ một URI/cả hai locator, digital data processing chờ metadata upstream. [Revision r3](../data/manifests/phase1-taxonomy-r3.json) bổ sung 11 ID `skillproof-ai` sau [rà soát ranh giới](llm-taxonomy-final-review.md), giữ nguyên 387 URI ESCO và 19 Element ID O*NET. Nhóm LLM 12–16 vẫn đề xuất; không có prerequisite, merge hoặc liên kết nghề mới; chưa nhập DB. Bổ sung taxonomy không mở rộng tính năng MVP. Chuẩn hóa liên nguồn vẫn chưa hoàn tất.
- [x] ~~Lưu source, provenance, scope và corpus/index version~~
  - Giữ nguồn gốc dữ liệu và phạm vi truy cập nhất quán.
- [x] ~~Xây worker, job status và polling contract~~
  - `metadata_index` có API enqueue `202` idempotent, polling theo knowledge scope và worker Compose riêng dùng PostgreSQL queue/lease fencing. Worker validate/publish metadata candidate; CV/JD draft vẫn đồng bộ. Full backend suite: 231 passed trên PostgreSQL tạm; one-shot subprocess, retry/recovery/fencing và Compose config đã kiểm chứng. Chưa có frontend polling UI; scope worker hiện chỉ xử lý `metadata_index`.
- [x] ~~Xây retry idempotent và validate/activate index version~~
  - Đã kiểm thử service retry idempotent (Task 3), stage/validate/publish metadata nguyên tử (Task 4), và diễn tập backup/restore DB tạm (Task 5); metadata publication nay đã tích hợp worker/API.
- [x] ~~Kiểm thử constraint, scope isolation và failure/rollback~~
  - Đã kiểm constraint/rollback và restore DB nền trên PostgreSQL test (Tasks 1–5); còn scope/file/private workflow của các feature sau.

Superpowers Documents (dự kiến cho phạm vi COMPLEX):

- `docs/superpowers/specs/database-knowledge-base-design.md`
- `docs/superpowers/plans/database-knowledge-base.md`

## Phase 2 - CV & JD Processing

Mục đích: Chuyển CV/JD thành dữ liệu kỹ năng được người dùng kiểm tra trước khi phân tích.

Kết quả mong đợi: Tạo hồ sơ, nhập CV/JD, sửa draft, xác nhận và lưu snapshot bất biến.

Tuần dự kiến: Week 03. Phụ thuộc: Phase 1.

- [x] Tạo bộ CV giả lập và thu thập JD được phép sử dụng theo ba vai trò mục tiêu
  - Mục tiêu của brief là 50 CV và 150 JD; thu thập theo đợt, ghi nguồn và quyền sử dụng cho từng JD, không coi mục tiêu là số đã có.
- [x] Gán nhãn CV/JD và chia development set, held-out test set
  - Ghi kỹ năng, locator và Required/Preferred theo rubric; người rà soát xác nhận nhãn. Tách theo profile để tránh rò dữ liệu, chưa dùng held-out test để điều chỉnh extractor.
- [x] Xác định contract xóa hồ sơ khi bắt đầu lưu CV/JD riêng tư
  - Liệt kê file, SQL, job và dữ liệu phát sinh cần xóa; quy định hành vi khi job đang chạy để các phase sau triển khai nhất quán.
- [x] Xây dựng API upload CV PDF và nhập CV/JD thủ công
  - Tiếp nhận đầu vào; giới hạn và validation được chốt trong spec.
- [x] Trích xuất văn bản bằng PyMuPDF và giữ locator nguồn
  - Giữ đoạn/trang hỗ trợ kết luận; kiểm tra license trước sử dụng.
- [x] Xây dựng CV Skill Extractor và JD Requirement Extractor
  - Tách kỹ năng tự khai trong CV và yêu cầu của JD trước bước xác nhận.
- [x] Chuẩn hóa canonical skill và alias Việt/Anh
  - Đối chiếu các cách gọi khác nhau; đề nghị xác nhận khi mơ hồ.
- [x] Phân biệt requirement bắt buộc và ưu tiên trong JD
  - Chuẩn bị mẫu số coverage riêng cho từng nhóm.
- [x] Cho sửa draft và confirm thành snapshot
  - Người dùng kiểm tra extraction; snapshot confirmed không sửa trực tiếp.
- [x] ~~Kết nối UI S02 CV Setup và S03 JD Setup~~
  - S02 nhận CV text/PDF; S03 nhận JD text và lưu URL provenance tùy chọn mà không fetch. Hai màn hỗ trợ review/edit/add/delete/confirm và retry trên source đã lưu; lifecycle/API được kiểm thử trên PostgreSQL tạm. Kiểm thử tương tác UI trong browser chưa có DOM runner; extraction dev-set evaluation vẫn là task riêng bên dưới.
- [x] ~~Kiểm thử input lifecycle và đo extraction trên dev set~~
  - Lifecycle CV/JD và API: `backend/tests` đạt 215 passed với PostgreSQL disposable, không skip. Extraction diagnostic chỉ dùng `ext-01`/`ext-02` (2 synthetic illustrative cases): 2/2 exact mention matches; mention-level micro precision/recall/F1, polarity accuracy và normalization accuracy đều 1.0. Đây không phải benchmark; ngưỡng Macro F1 ≥ 0,85 trên 150 đoạn vẫn `Not Run`; không dùng `ext-03`.

Superpowers Documents (dự kiến cho phạm vi COMPLEX):

- `docs/superpowers/specs/cv-jd-processing-design.md`
- `docs/superpowers/plans/cv-jd-processing.md`

## Phase 3 - GitHub Static Analysis

Mục đích: Thu bằng chứng code từ repository tùy chọn bằng phân tích tĩnh.

Kết quả mong đợi: Repo snapshot pinned commit có chunk/locator và trạng thái job/Partial rõ ràng.

Tuần dự kiến: Week 04. Phụ thuộc: Phase 1; dùng hồ sơ Phase 2 cho luồng tích hợp.

- [x] Chuẩn bị repo Python fixture có quyền sử dụng và snapshot pinned commit
  - Mục tiêu của brief là 30 repo; ghi license, commit SHA, provenance và tiêu chí chọn theo ba vai trò, không thực thi code repo.
- [x] Gán nhãn cặp kỹ năng–bằng chứng trên repo fixture
  - Ghi locator cho E2/E3, ca dependency chỉ có cấu hình và ca không đủ bằng chứng; E1 lấy từ CV, không gán cho riêng repo. Tách repo lineage giữa dev/test.
- [x] Tích hợp GitHub API, lấy repository metadata và commit SHA
  - Pin snapshot tại commit cụ thể; chốt quyền truy cập repo trước khi thu thập.
- [x] Phân tích Python AST, dependency và cấu hình
  - Thu dữ kiện phục vụ E2/E3; không thực thi code repository.
- [x] Chunk theo function/class và lưu file/line/commit locator
  - Cho phép kiểm tra lại bằng chứng code.
- [x] Lưu repository snapshot và dữ liệu cho private index
  - Phase này hoàn thiện chunk/locator/scope; embedding và hybrid index tích hợp đầy đủ tại Phase 4.
- [x] Loại secret khỏi dữ liệu index
  - Giữ thông tin nhạy cảm ngoài retrieval; tiêu chí nhận diện được đặc tả và kiểm thử.
- [x] Tích hợp job, retry và trạng thái Partial
  - Lỗi một phần có thể được review và người dùng tiếp tục theo spec.
- [x] Kết nối S04 Repo & Review và S05 Job Processing
  - Cho phép bỏ qua repo, theo dõi tiến độ và xử lý lỗi qua workflow adapter.
- [x] Kiểm thử repo fixtures, locator, scope và static-only
  - Chứng minh pipeline không chạy repo và không dùng nhầm snapshot bằng acceptance suite.

Superpowers Documents (dự kiến cho phạm vi COMPLEX):

- `docs/superpowers/specs/github-static-analysis-design.md`
- `docs/superpowers/plans/github-static-analysis.md`

## Phase 4 - Hybrid RAG Retrieval

Mục đích: Truy xuất skill, code evidence và learning resources trong đúng scope/version.

Kết quả mong đợi: Có baseline BM25/dense, hybrid RRF/rule rerank và phép đo retrieval trên dev set.

Tuần dự kiến: Week 05. Phụ thuộc: Phase 1–3 cho kiểm chứng đủ ba luồng.

- [ ] Chuẩn bị corpus và nhãn truy xuất cho ba luồng retrieval
  - Có query–relevance cho skill normalization, code evidence và learning resources; giữ nguồn, scope, version và locator. Tách dev/test trước khi đo Recall@5.
- [ ] Chuẩn bị learning resources pilot đủ để thử retrieval
  - Dùng metadata và link nguồn được phép, gắn skill ID và kiểm link; chưa sao chép nội dung khi chưa rõ quyền sử dụng. Mở rộng và rà soát ở Phase 6.
- [ ] Xây dựng Document Ingestion Pipeline
  - Chuẩn hóa đường đi từ nguồn được phép qua làm sạch, chunk, metadata và index.
- [ ] Hoàn thiện chunk và embedding cho các loại nguồn
  - Thống nhất source/version/locator và vector 1024 chiều theo baseline đã xác nhận.
- [ ] Lưu BGE-M3 embedding vào PostgreSQL + pgvector
  - Dùng vector 1024 chiều cùng scope/source/version để phục vụ dense search.
- [ ] Xây BM25 và dense cosine exact search
  - Tạo hai baseline độc lập để đo đóng góp từng phương pháp.
- [ ] Kết hợp RRF, exact match và rule-based rerank
  - Cải thiện xếp hạng; tham số top-K và fusion được chốt bằng spec/dev evaluation.
- [ ] Cung cấp ba luồng retrieval
  - Phục vụ skill normalization, code evidence và tài nguyên học.
- [ ] Validate scope/version/locator trước trả kết quả
  - Loại nguồn không phù hợp; không coi similarity là năng lực.
- [ ] Đo B0–B3 trên dev set và ghi cấu hình
  - Đánh giá Recall@5, MRR@10, nDCG@10, P95 để điều chỉnh trước khi freeze test.

Superpowers Documents (dự kiến cho phạm vi COMPLEX):

- `docs/superpowers/specs/hybrid-rag-retrieval-design.md`
- `docs/superpowers/plans/hybrid-rag-retrieval.md`

## Phase 5 - Evidence Engine & Skill Gap

Mục đích: Chuyển dữ kiện thành báo cáo evidence coverage có quy tắc và nguồn hỗ trợ.

Kết quả mong đợi: Có report E0–E3, coverage mandatory/preferred và evidence detail truy vết được.

Tuần dự kiến: Week 06. Phụ thuộc: Phase 2–4.

- [ ] Chuẩn bị bộ ca có nhãn cho evidence, citation và abstention
  - Ghi ground truth theo cặp kỹ năng–bằng chứng, claim được nguồn hỗ trợ hoặc không, ca thiếu nguồn và mẫu số coverage bằng 0; rà soát nhãn trước khi đưa vào test.
- [ ] Đặc tả và triển khai phân loại E0–E3
  - Phân biệt chưa xác minh, tự khai, dependency/config và logic triển khai.
- [ ] Liên kết CV, JD và GitHub evidence; xây dựng Skill Gap Analysis
  - Đối chiếu yêu cầu tuyển dụng với evidence; repo là tùy chọn và thiếu evidence không đồng nghĩa thiếu kỹ năng.
- [ ] Tính coverage riêng mandatory/preferred
  - Mẫu số bằng 0 trả N/A; định nghĩa evidence phù hợp được chốt trước implementation.
- [ ] Validate citation hỗ trợ trực tiếp claim
  - Kiểm source/locator/version và nội dung hỗ trợ, không chỉ link tồn tại.
- [ ] Abstain khi thiếu nguồn đáng tin cậy
  - Tránh suy diễn bằng chứng hoặc biến thiếu evidence thành thiếu kỹ năng.
- [ ] Lưu analysis với input/index version bất biến
  - Cho phép truy vết và so sánh kết quả cũ.
- [ ] Xây dựng Analysis API
  - Tạo analysis theo snapshot đầu vào và đọc báo cáo đã lưu.
- [ ] Kết nối S06 Skill Gap Report và S07 Evidence Detail
  - Hiển thị coverage, snippet, locator và giới hạn diễn giải.
- [ ] Kiểm thử evidence, coverage, citation và abstention
  - Bao gồm không repo, nguồn thiếu/sai, mẫu số 0 và dữ liệu mơ hồ.

Superpowers Documents (dự kiến cho phạm vi COMPLEX):

- `docs/superpowers/specs/evidence-skill-gap-design.md`
- `docs/superpowers/plans/evidence-skill-gap.md`

## Phase 6 - Skill Graph & Learning Roadmap

Mục đích: Tạo lộ trình học theo prerequisite và thời gian có thể theo dõi.

Kết quả mong đợi: Roadmap gồm module/resource, phân bổ giờ, backlog, progress và reassessment.

Tuần dự kiến: Week 07. Phụ thuộc: Phase 5; skill graph Phase 1 và learning retrieval Phase 4.

- [ ] Xây dựng Skill Graph và prerequisite trong PostgreSQL
  - Biểu diễn quan hệ kỹ năng bằng SQL; dùng Python xử lý graph theo brief.
- [ ] Rà soát prerequisite graph và xử lý graph lỗi
  - Chốt cách xử lý cycle/missing prerequisite trước khi lập lịch.
- [ ] Thu thập và rà soát learning resources, quan hệ prerequisite
  - Mục tiêu brief: 200 tài nguyên và 300–500 quan hệ đã rà soát; lưu nguồn, quyền sử dụng, skill ID, độ khó và thời lượng nếu biết. Không coi quan hệ ESCO/O*NET là prerequisite hoặc đặt thời lượng 0 khi chưa biết.
- [ ] Gán nhãn ca roadmap khả thi và không khả thi
  - Kiểm thứ tự prerequisite, ngân sách giờ, backlog và graph lỗi; lưu căn cứ/rubric để Phase 9 freeze và Phase 10 benchmark.
- [ ] Xây planner topo và phân bổ ngân sách giờ
  - Giữ thứ tự học phù hợp và không vượt budget theo spec.
- [ ] Mở rộng Learning Resources và retrieval theo kỹ năng
  - Kế thừa pilot từ Phase 1; rà soát nguồn, prerequisite và thời lượng trước khi đưa vào roadmap.
- [ ] Chọn tài nguyên theo skill và độ phù hợp
  - Mỗi module có nguồn học truy vết được và thời lượng có cơ sở.
- [ ] Đưa phần không xếp được vào backlog
  - Giải thích giới hạn thời gian và xử lý ca không khả thi.
- [ ] Xây dựng Roadmap API
  - Tạo và truy vấn lộ trình gắn với analysis/version đã xác nhận.
- [ ] Lưu progress và tạo đánh giá lại
  - Hoàn thành học không tự nâng E-level; giữ snapshot kết quả cũ.
- [ ] Kết nối S08 Learning Path
  - Hiển thị module theo tuần, tài nguyên, progress và backlog.
- [ ] Kiểm thử ràng buộc, budget và reassessment
  - Chuẩn bị bộ ca khả thi/không khả thi theo protocol nghiệm thu.

Superpowers Documents (dự kiến cho phạm vi COMPLEX):

- `docs/superpowers/specs/skill-graph-roadmap-design.md`
- `docs/superpowers/plans/skill-graph-roadmap.md`

## Phase 7 - LLM Integration

Mục đích: Bổ sung diễn giải ngôn ngữ cho facts đã kiểm chứng.

Kết quả mong đợi: Adapter tách nghiệp vụ, privacy gate và template fallback hoạt động.

Tuần dự kiến: Week 08. Phụ thuộc: Phase 5–6; privacy nền từ Phase 0–1.

- [ ] Chốt provider/model hoặc chế độ template theo D3
  - Không mặc định chọn API trả phí hay chuyển dữ liệu riêng tư lên cloud.
- [ ] Định nghĩa interface LLM adapter
  - Tách provider khỏi Evidence Engine và planner.
- [ ] Tích hợp Ollama hoặc LLM API qua provider interface
  - Lựa chọn provider theo quyết định đã chốt; không gắn logic nghiệp vụ vào một provider.
- [ ] Chuẩn bị payload facts tối thiểu đã validate
  - LLM chỉ diễn giải kết quả nghiệp vụ, không quyết định E-level hay tự tạo evidence.
- [ ] Xây dựng Prompt Templates và Structured Output Validation
  - Giữ đầu ra đúng cấu trúc và chỉ dựa trên facts đã kiểm chứng.
- [ ] Áp dụng privacy gate trước lời gọi cloud
  - Mặc định không gửi private CV/code; hành vi opt-in theo spec.
- [ ] Kiểm tra citation và nội dung không được facts hỗ trợ
  - Ngăn diễn giải tạo thêm kết luận hoặc nguồn không có trong kết quả nghiệp vụ.
- [ ] Xử lý timeout/lỗi bằng template fallback
  - Giữ report/roadmap dùng được khi LLM không khả dụng.
- [ ] Kiểm thử nội dung nguồn không tin cậy và prompt injection
  - Chứng minh nội dung nguồn không được coi là chỉ dẫn điều khiển hệ thống.
- [ ] Tích hợp revision và kiểm thử end-to-end
  - Đặc tả revision là thao tác nào trước khi triển khai; giữ snapshot confirmed và không ghi đè lịch sử.
- [ ] Kiểm tra prompt injection, retry, idempotency, rollback và version management
  - Rà soát lại các cơ chế đã làm từ phase trước trong luồng tích hợp đầy đủ.

Superpowers Documents (dự kiến cho phạm vi COMPLEX):

- `docs/superpowers/specs/llm-integration-design.md`
- `docs/superpowers/plans/llm-integration.md`

## Phase 8 - Security & Privacy

Mục đích: Hoàn thiện lịch sử, cài đặt và vòng đời xóa dữ liệu xuyên kho.

Kết quả mong đợi: Người dùng xem lại kết quả theo version và xóa hồ sơ không để sót private data.

Tuần dự kiến: Week 09. Phụ thuộc: Phase 1–7.

- [ ] Xây dựng Delete Profile API theo contract đã xác định ở Phase 2
  - Xóa đúng profile scope và phản hồi trạng thái rõ ràng; hoàn thiện khi các kho file, SQL, vector và cache liên quan đã được kết nối.
- [ ] Hoàn thiện history và truy vết input/index version
  - Cho phép xem kết quả cũ đúng nguồn đã dùng.
- [ ] Kết nối S01 Dashboard và S09 History & Settings
  - Hiển thị hồ sơ, KB status, lịch sử, cài đặt và thao tác xóa.
- [ ] Xóa dữ liệu liên quan trong file/SQL/vector/cache
  - Bao phủ toàn bộ dữ liệu riêng tư theo deletion contract.
- [ ] Xử lý deletion khi job đang chạy hoặc thao tác bị lỗi
  - Chốt retry/idempotency và chống tái tạo dữ liệu đã xóa theo D7.
- [ ] Rà soát log/temp và các kho bổ sung nếu có
  - Xác định phạm vi private và retention; không giả định có backup khi chưa thiết kế.
- [ ] Kiểm thử residual data và scope isolation xuyên luồng
  - Kiểm chứng deletion đầy đủ và không truy cập nhầm hồ sơ.

Superpowers Documents (dự kiến cho phạm vi COMPLEX):

- `docs/superpowers/specs/security-privacy-design.md`
- `docs/superpowers/plans/security-privacy.md`

## Phase 9 - System Integration & MVP

Mục đích: Tích hợp toàn hệ thống và chuẩn bị MVP candidate cùng bộ test đóng băng.

Kết quả mong đợi: MVP chạy từ CV/JD đến Skill Gap Report và Learning Roadmap; đủ chín màn hình và frozen test set.

Tuần dự kiến: Week 10. Phụ thuộc: Phase 2–8; UI đã được làm cùng từng feature.

- [ ] Rà soát routing/layout và API contract của S01–S09
  - Đảm bảo frontend dùng contract đã thống nhất; nếu dùng mock, mock phải bám contract.
- [ ] Hoàn thiện luồng Dashboard → CV → JD → Review → Report → Roadmap
  - Bao gồm repo tùy chọn và Evidence Detail; không làm lại UI đã đạt ở phase trước.
- [ ] Hoàn thiện polling, lỗi, retry và Partial
  - Người dùng biết tiến trình và hành động tiếp theo.
- [ ] Hoàn thiện Learning Progress và reassessment
  - Tiến độ học không tự nâng E-level; đánh giá lại tạo kết quả theo version tương ứng.
- [ ] Kiểm tra quay lại draft, history và settings/deletion
  - Các chuyển màn hình không làm mất dữ liệu hoặc sửa snapshot confirmed.
- [ ] Hoàn thiện responsive, bàn phím và biểu thị E-level
  - Thông tin không chỉ dựa vào màu; tiêu chí viewport/focus chốt trong spec.
- [ ] Chạy frontend build, contract tests và end-to-end
  - Kiểm các đường thành công và lỗi trên backend thật.
- [ ] Hoàn thiện Golden Dataset và freeze test set
  - Tổng hợp nhãn đã chuẩn bị từ Phase 1–6; rà soát chất lượng, trùng lặp và leakage theo profile/repo lineage, chốt rubric/Must/Should rồi freeze held-out test trước benchmark Phase 10.
- [ ] Sửa lỗi chức năng và tạo MVP Candidate
  - Có luồng từ CV/JD đến báo cáo và roadmap để bắt đầu đánh giá chính thức.

Superpowers Documents (dự kiến cho phạm vi COMPLEX):

- `docs/superpowers/specs/system-integration-design.md`
- `docs/superpowers/plans/system-integration.md`

## Phase 10 - Evaluation & Benchmark

Mục đích: Đo chất lượng và hiệu năng thực tế trên bộ test đã đóng băng.

Kết quả mong đợi: Báo cáo Evaluation có số liệu thực nghiệm, baseline và phân tích lỗi.

Tuần dự kiến: Week 11. Phụ thuộc: Phase 0–9; protocol và fixture đã chuẩn bị từ các phase trước.

- [ ] Xác nhận phiên bản test set đã freeze ở Phase 9
  - Không dùng test để tune rồi báo như đánh giá độc lập; ghi manifest và rubric.
- [ ] Đánh giá CV/JD Extraction
  - Đo Macro F1 trên bộ 150 đoạn theo tiêu chí trong brief.
- [ ] So sánh BM25, Dense, Hybrid RRF và Hybrid + Rules
  - Báo Recall@5, MRR@10, nDCG@10 và P95 trên cùng protocol.
- [ ] Đánh giá Evidence Classification E0–E3
  - Đo Macro F1 và phân tích các mức bị nhầm trên bộ case chuẩn.
- [ ] Đánh giá Citation Accuracy và Abstention
  - Chấm mức hỗ trợ claim của citation, không chỉ kiểm URL tồn tại.
- [ ] Kiểm thử Roadmap Constraints
  - Chạy 30 ca khả thi và thêm 10 ca không khả thi; kiểm prerequisite, budget và backlog.
- [ ] Đo latency và RAM trên Mac M1
  - Ghi RAM, model/config, version và warm/cold; đo retrieval, repo indexing, gap và roadmap.
- [ ] Đo line coverage và kiểm chứng xóa hồ sơ
  - Đối chiếu coverage logic, thời gian deletion và dữ liệu còn sót với tiêu chí nghiệm thu.
- [ ] Thực hiện Usability Testing
  - Đo tác vụ thành công và thời gian với người dùng theo protocol đã chốt.
- [ ] Tổng hợp benchmark thực tế và phân tích lỗi
  - Công bố số liệu thật, giới hạn và danh sách lỗi cần sửa trước release.

Superpowers Documents (dự kiến cho phạm vi COMPLEX):

- `docs/superpowers/specs/evaluation-benchmark-design.md`
- `docs/superpowers/plans/evaluation-benchmark.md`

## Phase 11 - Release & Documentation

Mục đích: Hoàn thiện bản bàn giao từ kết quả evaluation.

Kết quả mong đợi: Sản phẩm, source code, tài liệu, demo và báo cáo đánh giá có thể kiểm chứng.

Tuần dự kiến: Week 12. Phụ thuộc: Phase 10.

- [ ] Sửa lỗi phát hiện từ Evaluation
  - Ưu tiên lỗi ảnh hưởng tiêu chí Must và luồng người dùng chính.
- [ ] Chạy Regression Testing và đo lại phần bị ảnh hưởng
  - Báo cáo cuối phải phản ánh đúng phiên bản bàn giao; ghi việc dùng lại tập test nếu có.
- [ ] Kiểm tra toàn bộ Acceptance Criteria và release gate
  - Chỉ release khi các tiêu chí Must đã chốt đạt; không biến Not Run thành Pass.
- [ ] Kiểm tra cài đặt trên môi trường sạch
  - Chứng minh README, dependency, migration và cấu hình chạy lại được.
- [ ] Hoàn thiện README và Architecture Diagram
  - Mô tả setup, kiến trúc, cách chạy test và giới hạn sản phẩm.
- [ ] Chuẩn bị dữ liệu demo
  - Dùng dữ liệu có quyền sử dụng; minh họa evidence có locator và roadmap có ràng buộc.
- [ ] Quay video demo sản phẩm
  - Trình bày luồng người dùng và giá trị sản phẩm; đây là đầu ra bổ sung theo roadmap của người dùng.
- [ ] Hoàn thiện báo cáo đồ án và portfolio
  - Tổng hợp bài toán, thiết kế, kết quả benchmark và hạn chế thực tế.
- [ ] Tạo GitHub Release khi đạt release gate
  - Kiểm tra đúng phiên bản, artifact và quyền phát hành khi thực hiện; chưa publish trong công việc viết roadmap.

Superpowers Documents (dự kiến cho phạm vi COMPLEX):

- `docs/superpowers/specs/release-documentation-design.md`
- `docs/superpowers/plans/release-documentation.md`

## Priority Gợi Ý

- Ưu tiên nền tảng: Project Foundation, Database/KB, CV/JD, GitHub và Retrieval.
  - Tạo đầu vào và bằng chứng đáng tin cậy cho các phase nghiệp vụ.
- Ưu tiên giá trị sản phẩm: Evidence/Skill Gap và Learning Roadmap.
  - Chứng minh khác biệt bằng citation có locator và roadmap có ràng buộc.
- Ưu tiên hoàn thiện: LLM/fallback, privacy/history, tích hợp, evaluation và release.
  - Hoàn thiện khả năng sử dụng và bằng chứng nghiệm thu; không trì hoãn privacy/citation đến các phase cuối.
- Sau MVP: E4, HNSW, cross-encoder và tối ưu nâng cao khi benchmark chứng minh cần.
  - Không bao gồm thực thi code repo hoặc quyết định tuyển dụng tự động.

## Milestone Gợi Ý

- Milestone 1: Chạy được nền tảng local và Knowledge Base — Phase 0–1.
  - Frontend/backend/database kết nối, embedding smoke và migration đạt.
- Milestone 2: Xử lý được CV/JD, GitHub và hybrid retrieval — Phase 2–4.
  - Input có version, evidence có locator, retrieval kiểm scope/version.
- Milestone 3: Có Skill Gap Report và Learning Roadmap — Phase 5–6.
  - Evidence E0–E3, coverage/citation và prerequisite/budget được kiểm chứng.
- Milestone 4: Có MVP tích hợp — Phase 7–9.
  - LLM/fallback, privacy/deletion/history và toàn bộ user flow hoạt động; test set được freeze.
- Milestone 5: Có bản bàn giao đạt release gate — Phase 10–11.
  - Báo cáo số liệu thực, regression, clean setup, demo và tài liệu hoàn chỉnh.

## Trạng Thái Hiện Tại

- Git local đang ở branch `chore/project-workflow`, chưa có commit; các file hiện chưa được Git theo dõi. Chưa push hoặc phát hành.
- Phase 0 đã có scaffold và bằng chứng smoke test; Phase 1 có nền database/API và taxonomy r3 nhưng còn các task tích hợp chưa xong.
- SADD trong `docs/` vẫn trống; Design Brief ở root là nguồn tham chiếu. Backend có code, dependency manifest, migration và tests; frontend có React/Vite scaffold và test.
- Dữ liệu hiện có gồm pilot tự tạo và ZIP ESCO/O*NET gốc trong `data/raw/`, cùng tập dẫn xuất r3. Chưa có các bộ CV/JD/repo/learning resources đạt quy mô mục tiêu.
- Xem checklist từng phase để biết phần đã hoàn thành và phần còn mở; không suy ra toàn bộ Phase 1 đã xong từ các task được đánh dấu.

## Verification Gần Nhất

- Kiểm tra workspace: xác nhận file backend/frontend, migration, tests, pilot, manifest taxonomy và ZIP gốc hiện diện. Đây là kiểm kê file, chưa chạy lại toàn bộ sản phẩm.
- [Báo cáo smoke BGE-M3](../evaluation/README.md) ghi vector 1024 chiều và kiểm tra pgvector; [manifest taxonomy r3](../data/manifests/phase1-taxonomy-r3.json) ghi provenance và số ID theo nguồn.
- Các báo cáo task trước ghi kết quả test tại thời điểm chạy; lần sửa tiến độ này không chạy lại test backend/frontend hoặc benchmark.
- Benchmark chất lượng, usability và release gate: Not Run. Chưa có GitHub Release.
