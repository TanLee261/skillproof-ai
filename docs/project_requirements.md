# SkillProof AI — Yêu cầu và nghiệm thu

Tài liệu hỗ trợ [project_plan.md](project_plan.md), giữ yêu cầu nguồn, truy vết, ngưỡng nghiệm thu và các quyết định chưa chốt. Phase 0–11 tương ứng Week 01–12 trong roadmap.

Nguồn: [Design Brief](../SkillProof_AI_Design_Brief.docx). **[BRIEF]** là nội dung nguồn; **[ĐỀ XUẤT]** là cách cụ thể hóa để triển khai; **[CẦN CHỐT]** là quyết định còn mở. Task bổ sung về Spec Kit, structured output, video demo, portfolio và GitHub Release đến từ roadmap của người dùng.

## Mục tiêu và người dùng

**[BRIEF — Phần 1]** Xây dựng ứng dụng RAG đối chiếu CV, yêu cầu tuyển dụng (JD) và bằng chứng GitHub để phân tích khoảng cách kỹ năng, sau đó đề xuất lộ trình học cá nhân hóa có nguồn tham chiếu.

- Người dùng mục tiêu: sinh viên IT và người chuyển việc.
- Ba nhóm nghề kiểm thử sâu: AI/LLM Engineer, Backend Developer, Data Engineer.
- Giá trị cần chứng minh: bằng chứng có locator truy vết được; roadmap xét prerequisite và ngân sách thời gian.
- Giới hạn diễn giải: evidence không chứng minh năng lực hay tác giả code; thiếu bằng chứng không đồng nghĩa thiếu kỹ năng. Chưa có bằng chứng về tính độc nhất thị trường.

**[ĐỀ XUẤT]** Thành công của MVP được xác nhận bằng luồng người dùng hoàn chỉnh, các tiêu chí nghiệp vụ và kết quả đo ở Phase 10, kiểm chứng lại tại Phase 11; không chỉ bằng việc API hoặc giao diện chạy được.

## Phạm vi

### MVP theo brief

**[BRIEF — Phần 1–6]**

- Tạo hồ sơ; nhập CV/JD; sửa và xác nhận bản trích xuất, canonical skill và priority.
- Repo GitHub tùy chọn: pin commit, phân tích tĩnh, có trạng thái Partial khi lỗi.
- Báo cáo evidence E0–E3, coverage, citation và chi tiết nguồn.
- Roadmap theo prerequisite và ngân sách giờ; backlog khi không đủ thời gian; theo dõi tiến độ và đánh giá lại.
- Knowledge Base, version, lịch sử, cài đặt và xóa dữ liệu cá nhân.
- Local-first; privacy gate; LLM adapter và template fallback.
- Giao diện S01–S09, trạng thái loading/empty/error/partial, thao tác bàn phím và responsive.
- Kiểm thử chất lượng RAG, nghiệp vụ, privacy, hiệu năng và usability theo Phần 7.

### Ngoài MVP hoặc không được phép

**[BRIEF]**

- E4 — kiểm chứng thực hành; tối ưu nâng cao.
- Thực thi code repository; dùng kết quả để quyết định tuyển dụng tự động.
- Redis/Celery, Neo4j, Qdrant, LangGraph không cần trong MVP; chỉ cân nhắc mở rộng khi benchmark chứng minh cần.
- HNSW và cross-encoder là tùy chọn nâng cao; bắt đầu bằng exact vector search.

**[CẦN CHỐT]** Brief nhắc “Should/advanced” nhưng chưa cung cấp danh sách ưu tiên đầy đủ. Không tự gán các chức năng MVP thành tùy chọn để giảm phạm vi. Không mặc định bổ sung SaaS công khai, đa người thuê hoặc tính năng tuyển dụng doanh nghiệp.

## Kiến trúc và giả định từ nguồn

| Hạng mục | Nội dung [BRIEF — Phần 3–5] | Trạng thái |
|---|---|---|
| Kiến trúc | Modular monolith; React → FastAPI REST → service/Python worker → PostgreSQL + pgvector; UI polling | Chưa triển khai; cần xác nhận đường cơ sở kỹ thuật |
| Frontend | React, TypeScript, Vite, React Router; Context/useState/useReducer; Fetch API, useJobPolling | Chưa có manifest hay mã nguồn |
| Backend | Python, FastAPI, Pydantic, SQLAlchemy, Alembic | Chưa có dependency/version lock |
| Ingestion | PyMuPDF, GitHub API, Python AST; không thực thi repo | Cần kiểm tra giấy phép PyMuPDF và quyền dữ liệu |
| Retrieval | BGE-M3 dense 1024 chiều; BM25, RRF, rule rerank; graph trong SQL | Chưa đo RAM hoặc chất lượng |
| LLM | API hoặc Ollama qua adapter; privacy gate; template fallback | Provider/model chưa chốt; không mặc định gửi dữ liệu riêng tư lên cloud |
| Dữ liệu | 28 bảng theo brief; UUID, FK, JSONB, snapshot/version, vector(1024) | Chưa có ERD/DDL chi tiết |
| API | Prefix `/api/v1`; create profile 201, job nặng 202, read 200 | Brief chỉ liệt kê các API chính; bộ 29 API chưa có |
| Kiểm thử | pytest, scikit-learn, fixture và benchmark local | Chưa có test hoặc môi trường chạy |

**[BRIEF — Phần 8]** Kịch bản kế hoạch là 12 tuần × 24 giờ/tuần = 288 giờ, gồm 20 giờ kế hoạch + 4 giờ dự phòng/tuần; ngân sách phần mềm 0. Đây là giả định trong nguồn, **không phải deadline, ngày bắt đầu hay cam kết nguồn lực đã xác nhận**. Chưa ước lượng lại theo các phase bên dưới.

## Danh mục yêu cầu có mã định danh

Nội dung yêu cầu trong bảng là **[BRIEF]**; mã định danh và cách nhóm là **[ĐỀ XUẤT]**. Chi tiết chưa có trong nguồn sẽ được giải quyết trong spec, không tự xem là quyết định đã chốt.

| ID | Yêu cầu | Nguồn | Điều kiện nghiệm thu cần chứng minh |
|---|---|---|---|
| REQ-01 | Hồ sơ và CV/JD: nhập, sửa draft, xác nhận bản trích xuất | §2 UC-01/02, §5–6 | Draft sửa được; confirmed snapshot không sửa trực tiếp; luồng upload/manual được đặc tả và kiểm thử |
| REQ-02 | Chuẩn hóa canonical skill, alias Việt/Anh và priority JD | §4, §6 | Trường hợp mơ hồ yêu cầu xác nhận; phân biệt yêu cầu bắt buộc/ưu tiên |
| REQ-03 | Repo tùy chọn, pin commit và static analysis | §2 UC-03, §3–4 | Không thực thi repo; giữ locator code; lỗi có Partial và luồng tiếp tục |
| REQ-04 | KB, taxonomy, provenance và nguồn có quyền sử dụng | §1, §2 UC-07/08, §4 | Nguồn có manifest/quyền sử dụng; quản lý version; ưu tiên metadata/link chính thức |
| REQ-05 | Ingestion/chunk/index giữ source, scope, version, locator | §4–5 | Chunk CV/JD/code truy vết được; không index secret; vector 1024 chiều theo baseline của brief |
| REQ-06 | Ba luồng retrieval và hybrid search | §4 | Skill normalization, code evidence, learning resources; BM25 + dense cosine → RRF → exact match/rules → top-K; kiểm scope/version/locator |
| REQ-07 | Evidence Engine E0–E3 và giới hạn diễn giải | §2, §4 | E0 chưa xác minh; E1 tự khai; E2 dependency/config; E3 logic triển khai; không suy ra năng lực/tác giả từ evidence |
| REQ-08 | Coverage và gap report có citation, có abstention | §2, §4 | Tách mandatory/preferred; mẫu số 0 trả N/A; citation trực tiếp hỗ trợ kết luận; thiếu nguồn thì abstain |
| REQ-09 | Roadmap có prerequisite, ngân sách giờ và backlog | §2 UC-05/06, §4 | Sắp xếp topo; không vượt ràng buộc trong ca khả thi; ca không khả thi có xử lý rõ, phần không xếp được vào backlog |
| REQ-10 | Theo dõi tiến độ, đánh giá lại và lịch sử | §2, §6 | Tiến độ không tự nâng E-level; kết quả cũ truy vết được về snapshot/version |
| REQ-11 | Job nền, polling, retry idempotent và publish index an toàn | §2–5 | Job nặng trả 202; retry không nhân đôi kết quả; validate version mới trước activate; lỗi giữ index ổn định |
| REQ-12 | Local-first, privacy gate và cách ly scope | §2, §4–5 | Localhost mặc định; không gửi CV/code riêng tư lên cloud mặc định; mọi truy vấn kiểm scope/version |
| REQ-13 | LLM chỉ diễn giải facts đã kiểm chứng, có fallback | §3–4 | Adapter tách nghiệp vụ; input nguồn là dữ liệu không tin cậy; lỗi LLM dùng template; không tự sinh evidence |
| REQ-14 | Xóa dữ liệu cá nhân đầy đủ | §2, §4, §7 | Xóa file, SQL, vector, cache liên quan; ca chuẩn ≤ 60s và không sót dữ liệu riêng tư |
| REQ-15 | Giao diện S01–S09 và khả năng sử dụng | §6–7 | Đủ luồng Dashboard → CV → JD → Repo tùy chọn → Review → Processing → Report → Evidence → Roadmap; có history/settings, retry, partial, keyboard, responsive; E-level không chỉ phân biệt bằng màu |
| REQ-16 | Đánh giá chất lượng và hiệu năng có thể tái lập | §7 | Đủ metric/ngưỡng ở mục Dữ liệu và nghiệm thu; tách dev/test, freeze test, baseline B0–B3, ghi cấu hình và kết quả thật |
| REQ-17 | Setup, kiểm tra ARM64/RAM và bàn giao | §3, §7–8 | Smoke DB/vector và embedding; setup sạch, README, regression, demo; kiểm tra license trước triển khai |

## Truy vết requirement → spec → implementation plan → test

**[ĐỀ XUẤT — chưa tạo]** Trong bảng, `S/<topic>` viết tắt cho `docs/superpowers/specs/<topic>-design.md`; `P/<topic>` cho `docs/superpowers/plans/<topic>.md`. Đường dẫn test cũng là dự kiến, cần chốt theo cấu trúc code và framework trong spec/plan. Tất cả test hiện **Not Run**; chưa có spec/plan chi tiết nào được duyệt.

| Requirement | Spec dự kiến | Implementation plan dự kiến | Test / bằng chứng dự kiến | Phase |
|---|---|---|---|---|
| REQ-01 | S/cv-jd-processing | P/cv-jd-processing | `backend/tests/test_input_versions.py`: draft/confirm, API input | Phase 2 |
| REQ-02 | S/cv-jd-processing; S/hybrid-rag-retrieval | P/cv-jd-processing; P/hybrid-rag-retrieval | `backend/tests/test_skill_normalization.py`; extraction gold set | Phase 2, 4 |
| REQ-03 | S/github-static-analysis | P/github-static-analysis | `backend/tests/test_repo_ingestion.py`: pinned commit, static-only, Partial | Phase 3 |
| REQ-04 | S/project-foundation; S/database-knowledge-base | P/project-foundation; P/database-knowledge-base | `backend/tests/test_kb_provenance.py`; `data/manifest` định dạng cần chốt | Phase 0–1 |
| REQ-05 | S/database-knowledge-base; S/github-static-analysis; S/hybrid-rag-retrieval | P/database-knowledge-base; P/github-static-analysis; P/hybrid-rag-retrieval | `backend/tests/test_chunk_index.py`: scope/version/locator, secret exclusion | Phase 1, Phase 3–4 |
| REQ-06 | S/hybrid-rag-retrieval | P/hybrid-rag-retrieval | `evaluation/retrieval/`: B0–B3, Recall@5/MRR@10/nDCG@10/P95, ba luồng | Phase 4, 10 |
| REQ-07 | S/evidence-skill-gap | P/evidence-skill-gap | `backend/tests/test_evidence_levels.py`; `evaluation/evidence/` | Phase 5, Phase 10 |
| REQ-08 | S/evidence-skill-gap | P/evidence-skill-gap | `backend/tests/test_coverage_citations.py`; `evaluation/citations/`, `evaluation/abstention/` | Phase 5, Phase 10 |
| REQ-09 | S/skill-graph-roadmap | P/skill-graph-roadmap | `backend/tests/test_roadmap_constraints.py`; `evaluation/roadmap/` | Phase 6, Phase 10 |
| REQ-10 | S/skill-graph-roadmap; S/security-privacy | P/skill-graph-roadmap; P/security-privacy | `backend/tests/test_progress_history.py`: reassessment, E-level, immutable history | Phase 6, Phase 8–9 |
| REQ-11 | S/database-knowledge-base | P/database-knowledge-base | `backend/tests/test_jobs_index_versions.py`: 202/polling, idempotency, rollback | Phase 1, Phase 3–4, Phase 8–9 |
| REQ-12 | S/project-foundation; S/database-knowledge-base; S/llm-integration; S/security-privacy | P/project-foundation; P/database-knowledge-base; P/llm-integration; P/security-privacy | `backend/tests/test_privacy_scope.py`: localhost, outbound gate, scope isolation | Phase 0–9 |
| REQ-13 | S/llm-integration | P/llm-integration | `backend/tests/test_llm_adapter.py`: facts-only, fallback, injection fixtures | Phase 7 |
| REQ-14 | S/security-privacy | P/security-privacy | `backend/tests/test_profile_deletion.py`: file/SQL/vector/cache, thời gian, residual scan | Phase 8–10 |
| REQ-15 | S/cv-jd-processing; S/github-static-analysis; S/evidence-skill-gap; S/skill-graph-roadmap; S/llm-integration; S/security-privacy; S/system-integration; S/evaluation-benchmark | P/cv-jd-processing; P/github-static-analysis; P/evidence-skill-gap; P/skill-graph-roadmap; P/llm-integration; P/security-privacy; P/system-integration; P/evaluation-benchmark | `frontend/tests/`: S01–S09, keyboard/responsive/states; `evaluation/usability/` | Phase 2–3, 5–10 |
| REQ-16 | S/hybrid-rag-retrieval; S/evaluation-benchmark | P/hybrid-rag-retrieval; P/evaluation-benchmark | `evaluation/`: frozen manifest, gold rubric, benchmark report; coverage report | Phase 4, 10 |
| REQ-17 | S/project-foundation; S/release-documentation | P/project-foundation; P/release-documentation | `scripts/`: smoke/clean setup; README và bằng chứng chạy lại | Phase 0, 11 |

Khi tạo test thật, thay đường dẫn dự kiến bằng đường dẫn thực và ghi run ID/report liên quan. Không dùng sự tồn tại của file test thay cho bằng chứng test đã chạy và đạt.

## Dữ liệu và nghiệm thu

### Mục tiêu dữ liệu trong brief

**[BRIEF — Phần 1]** Các số lượng sau là mục tiêu thu thập, không phải dữ liệu hiện có và chưa mặc định là gate bắt buộc để release.

| Nguồn | Quy mô mục tiêu | Hiện trạng |
|---|---|---|
| ESCO / O*NET | 300–500 kỹ năng; 10–20 nhóm nghề | Giữ 387 URI kỹ năng ESCO và 19 Element ID kỹ năng O*NET; số canonical liên nguồn chưa biết. 11 nhóm vai trò theo nghề ESCO, 4 nhóm ISCO chính thức. [Revision r3](../data/manifests/phase1-taxonomy-r3.json) giữ review r2 và bổ sung riêng 11 ID SkillProof AI cho nhóm LLM 1–11; nhóm 12–16 vẫn đề xuất. Không thay đổi scope tính năng MVP; chưa nhập DB |
| CV / JD | 50 CV giả lập; 150 JD được phép | Chưa thu thập |
| GitHub | 30 repo Python được phép hoặc tự tạo | Chưa thu thập |
| Learning resources / skill graph | 200 tài nguyên; 300–500 quan hệ rà soát | Chưa thu thập |

### Ngưỡng nghiệm thu từ brief

Các giá trị dưới đây giữ nguyên ý nghĩa **[BRIEF — Phần 7]**, chưa phải kết quả đo. **[CẦN CHỐT D6]** Danh mục Must/Should và protocol chi tiết trước khi freeze test; không tự hạ ngưỡng để đạt release.

| Metric | Ngưỡng / mẫu từ brief | Trạng thái |
|---|---|---|
| Extraction Macro F1 | ≥ 0,85 / 150 đoạn | Not Run |
| Recall@5 | ≥ 0,85 / 100 query | Not Run |
| Evidence Macro F1 | ≥ 0,80 / 100 case | Not Run |
| Citation Accuracy | ≥ 90% / 100 claim | Not Run |
| Abstention Accuracy | ≥ 90% / 50 case | Not Run |
| Roadmap | 0 vi phạm / 30 ca khả thi; thêm 10 ca không khả thi | Not Run |
| Usability | ≥ 4/5 người, ≤ 20 phút/người | Not Run; cần định nghĩa tác vụ thành công |
| Retrieval P95 | ≤ 3s / 10.000 chunk, warm | Not Run |
| Repo indexing P95 | ≤ 120s / 100 file, ≤ 5 MB | Not Run; cần làm rõ phạm vi 5 MB |
| Gap / roadmap P95 | ≤ 60s mỗi chức năng | Not Run |
| Coverage logic | ≥ 80% line coverage | Not Run; cần chốt module thuộc logic |
| Xóa hồ sơ chuẩn | ≤ 60s; không sót private | Not Run; cần định nghĩa fixture chuẩn |
| Peak RSS trên Mac M1 | Mục tiêu ≤ 6 GB nếu RAM 8 GB hoặc ≤ 12 GB nếu RAM 16 GB | Not Run; máy benchmark chưa xác nhận |

**Phương pháp [BRIEF]:**

- Tách dev/test theo profile và repo lineage; freeze test trước benchmark.
- So B0 BM25, B1 dense, B2 hybrid RRF, B3 hybrid + rules; báo Recall@5, MRR@10, nDCG@10 và P95. Brief không nêu ngưỡng riêng cho MRR@10/nDCG@10.
- Đánh giá citation thủ công theo mức hỗ trợ kết luận, không chỉ kiểm URL tồn tại.
- Bao gồm unit, integration, API, prompt injection, scope isolation, retry, rollback và deletion.
- Ghi RAM, model/config, version, warm/cold khi benchmark; chỉ release khi Must đạt.

**Bằng chứng bổ sung [ĐỀ XUẤT]:** Lưu manifest tập test đóng băng, rubric, cấu hình thực thi, kết quả từng case và báo cáo tổng hợp trong `evaluation/`; không đưa dữ liệu riêng tư vào Git. Với ca không khả thi, spec cần mô tả rõ output mong đợi để phân biệt backlog hợp lệ và lỗi planner.

**Chuẩn bị Phase 1:** Đã có [rubric và mẫu starter-v1](../evaluation/README.md)
với 18 ca giả lập, split dev/test minh họa tách profile/repo lineage và
provenance từng nhãn. Chủ dự án đã duyệt rubric và toàn bộ 18 nhãn AI theo
[biên bản duyệt](../evaluation/reviews/starter-v1-owner-approval.json);
trạng thái hiệu lực `reviewed`, chưa freeze gold holdout nghiệm thu.
Manifest còn draft; test minh họa không phải holdout nghiệm thu. Bộ khởi đầu
không thay ngưỡng ở trên hoặc chốt thay D5/D6; benchmark vẫn `Not Run`.

## Rủi ro và xử lý dự kiến

Các biện pháp dưới đây là **[ĐỀ XUẤT]**, trừ phương án fallback/RAM đã nêu trong brief. Chưa có rủi ro nào được xem là đã xử lý xong.

| ID | Rủi ro và cơ sở | Ảnh hưởng | Cách xử lý / điểm kiểm soát |
|---|---|---|---|
| R1 | SADD đầy đủ chưa có; brief tự xác định là bản rút gọn | Thiếu contract, edge case, ERD và FR/NFR | Lấy bản đầy đủ hoặc viết spec có duyệt trước task phụ thuộc; D1 |
| R2 | BGE-M3 và workload local chưa benchmark; brief cảnh báo RAM | Không đạt P95/RSS hoặc không chạy được | Smoke Phase 0; ghi cấu hình; theo brief chạy tuần tự/giảm batch nếu thiếu RAM; thay model phải cập nhật spec |
| R3 | Dữ liệu chưa thu thập; quyền dùng nguồn và PyMuPDF chưa kiểm tra | Không đủ corpus hợp lệ hoặc vướng điều kiện sử dụng | Manifest/license review từ pilot, ưu tiên nguồn được phép và link; D4 |
| R4 | Evidence bị hiểu là năng lực; locator/citation không hỗ trợ claim | Báo cáo gây hiểu sai | Quy tắc E-level, abstention, thông báo giới hạn; đánh giá support thủ công Phase 5/Phase 10 |
| R5 | Scope/version sai, cloud outbound hoặc deletion thiếu kho | Rò dữ liệu hoặc không truy vết được | Scope/gate từ Phase 1; test xuyên luồng và residual scan Phase 8–9; D7 |
| R6 | Gold set nhỏ, rò lineage giữa dev/test, rubric không thống nhất | Metric thiếu tin cậy | Tách lineage, rubric rõ, freeze trước benchmark; công bố hạn chế; D6 |
| R7 | 12 tuần/288 giờ chưa đối chiếu nguồn lực thực | Không đủ thời gian cho toàn MVP | Chốt D8, ước lượng sau spec; theo brief bỏ Should/advanced trước, không bỏ privacy/citation |
| R8 | API LLM không miễn phí hoặc dịch vụ không khả dụng | Vượt ngân sách hoặc luồng bị gián đoạn | Template fallback theo brief; chọn provider/opt-in theo D3 |
| R9 | Prerequisite graph chưa rà soát, có cycle/quan hệ sai | Roadmap sai hoặc không thể xếp | Validation graph, rubric tài nguyên/thời lượng, test infeasible; D5 |

## Quyết định còn mở

| ID | Cần chốt | Vì sao / thời điểm cần | Trạng thái |
|---|---|---|---|
| D1 | Có cung cấp SADD đầy đủ hay dùng brief để xây spec mới? Phạm vi MVP và người duyệt là ai? | Trước duyệt spec đầu tiên; không dùng file SADD trống làm nguồn | Open |
| D2 | Xác nhận baseline stack trong brief, phiên bản dependency, OS/ARM64 và máy benchmark/RAM | Trước triển khai Phase 0 và chốt metric môi trường | Open |
| D3 | LLM local/API/template; model và điều kiện opt-in gửi cloud | Trước spec privacy/LLM; mặc định giữ private local theo brief | Open |
| D4 | Nguồn corpus/repo được phép, license PyMuPDF/model/taxonomy và license dự án | Trước ingestion và chọn dependency liên quan | Open |
| D5 | Contract chi tiết: định dạng/giới hạn input, private repo access, alias mơ hồ, E2/E3 và coverage denominator, cycle/missing prerequisite, ước lượng giờ, reassessment | Trước duyệt spec tương ứng Phase 2–6; brief chưa đủ định nghĩa edge case | Open |
| D6 | Must/Should, rubric gold, tác vụ usability, số lượt đo P95, scope line coverage, fixture deletion chuẩn và nghĩa giới hạn 5 MB | Trước đóng băng test ở Phase 9; lập protocol sớm từ Phase 0 | Open |
| D7 | Phạm vi private trong log/temp/cache/backup nếu có; deletion, retry khi lỗi và xử lý job đang chạy | Trước spec lưu trữ; kiểm chứng tại Phase 8–9 | Open |
| D8 | Người thực hiện, số giờ thực tế, ngày bắt đầu và việc dùng lịch 12 tuần | Trước cam kết lịch; hiện không gán deadline | Open |
| D9 | Bộ 29 API/DDL thực tế, framework test frontend và CI, quy tắc Git/remote | Trước implementation plan tương ứng; không bịa phần contract còn thiếu | Open |
