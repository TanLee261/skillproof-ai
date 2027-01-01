# SkillProof AI — System Architecture

**Trạng thái:** Thiết kế đã được chủ dự án phê duyệt. Việc phê duyệt này không xác nhận các module dự kiến đã triển khai hoặc duyệt implementation plan.

**Phạm vi:** C4 System Context, Container, Component; Data Flow và High-Level RAG. Đây là kiến trúc mục tiêu của MVP, không phải tuyên bố mọi thành phần đã chạy. Tài liệu này chỉ mô tả kiến trúc; không thay đổi hợp đồng nghiệp vụ, DDL hoặc source code.

**Nguồn:** [Design Brief](../SkillProof_AI_Design_Brief.docx), [roadmap](../project_plan.md), [requirements](../project_requirements.md), [Database & Knowledge Base Design](../superpowers/specs/database-knowledge-base-design.md) và code hiện tại. Tệp `SkillProof_AI_System_Analysis_and_Design.docx` trong `docs/` chưa có nội dung; brief là nguồn hệ thống có nội dung. Tình trạng code được đối chiếu tại thời điểm viết tài liệu, không thay cho test runtime mới.

## 1. Phạm vi và cách thể hiện

- Người dùng là sinh viên IT/người chuyển việc; ứng dụng local phân tích CV/JD, repo GitHub tùy chọn, evidence E0–E3, coverage và roadmap học tập.
- **Nét liền** trong sơ đồ biểu thị giao tiếp kiến trúc mục tiêu. Trạng thái thực tế nằm ở bảng triển khai bên dưới; sơ đồ không tự chứng minh đã có runtime.
- Một backend FastAPI dạng **modular monolith**. Background Worker là process Python riêng dùng cùng backend image/code nghiệp vụ và PostgreSQL `jobs`, không phải microservice, queue hay DB mới. Compose chạy worker process riêng; hiện handler chỉ xử lý publication metadata index.
- Frontend React/TypeScript/Vite được Nginx phục vụ trong Compose local; `/api/` proxy đến FastAPI. DB dùng PostgreSQL + pgvector, graph prerequisite trong SQL. Raw file/cache local chỉ xuất hiện khi feature lưu file triển khai; chưa có private file store trong Compose hiện tại.
- Localhost là mặc định. Nếu sau này công bố qua network hoặc đa người dùng, cần thiết kế xác thực/phân quyền riêng; profile UUID và scope filter không thay thế authentication.

## 2. C4 Level 1 — System Context

```mermaid
flowchart LR
    person["Người dùng<br/>Sinh viên IT / người chuyển việc"]
    system["SkillProof AI<br/>Ứng dụng local: CV/JD, evidence, roadmap"]
    github["GitHub API<br/>Repo metadata và snapshot theo commit"]
    taxonomy["ESCO / O*NET<br/>Nguồn taxonomy được phép"]
    learning["Nguồn tài liệu học<br/>Metadata và link được phép"]
    llm["Ollama local hoặc LLM API<br/>Chỉ diễn giải facts; cloud cần privacy gate"]
    person -->|Nhập CV/JD, xác nhận, xem báo cáo và roadmap| system
    system -->|Đọc repo được chọn, không chạy code| github
    taxonomy -->|Bản phát hành có provenance| system
    learning -->|Metadata/link theo quyền sử dụng| system
    system -->|Facts đã kiểm chứng, khi được phép| llm
    llm -->|Diễn giải có kiểm soát| system
```

GitHub và nguồn taxonomy/tài liệu học là dữ liệu không tin cậy về mặt chỉ dẫn. ESCO/O*NET được thu thập theo release có manifest; sơ đồ không hàm ý API của các nguồn này được gọi mỗi lần phân tích. Facts tối thiểu vẫn có thể tiết lộ thông tin suy ra từ CV/repo. Mặc định dùng model local hoặc template fallback; chỉ gửi ra cloud khi privacy policy cho phép và người dùng đã opt-in.

## 3. C4 Level 2 — Container

```mermaid
flowchart LR
    user["Người dùng / trình duyệt"]
    subgraph local["Máy local — localhost mặc định"]
      ui["Frontend<br/>React, TypeScript, Vite build; Nginx phục vụ"]
      api["Backend API<br/>FastAPI REST /api/v1"]
      worker["Background Worker<br/>Python, cùng codebase backend; dự kiến"]
      db[("PostgreSQL + pgvector<br/>Quan hệ, jobs, corpus/index, vector")]
      files[("Local files / model cache<br/>Raw input, artifact, BGE-M3; theo scope khi triển khai")]
    end
    gh["GitHub API"]
    sources["ESCO/O*NET và resource metadata"]
    model["Ollama local hoặc LLM API<br/>adapter dự kiến"]
    user -->|HTTPS/HTTP loopback| ui
    ui -->|/api/ proxy; JSON và upload| api
    ui -->|POST tạo job; GET /jobs/{id} polling| api
    api -->|INSERT job; đọc trạng thái và trả 202 Accepted| db
    db -->|claim job, lease| worker
    worker -->|heartbeat, kết quả và publish có fence| db
    worker -->|Đọc/ghi artifact có scope| files
    api -->|Đọc private input / trả kết quả| files
    worker -->|API read-only/static source| gh
    sources -->|Ingestion có provenance| worker
    worker -->|Embedding/retrieval local| files
    worker -->|Local mặc định; cloud chỉ khi policy cho phép và người dùng opt-in| model
```

API ghi metadata-index job vào PostgreSQL và trả `202 Accepted`; client có thể poll knowledge-scoped job status. Worker claim job từ bảng `jobs`, heartbeat và publish qua DB fencing; API không gọi worker trực tiếp. Frontend hiện chưa tích hợp polling UI. Việc worker gọi model/nguồn ngoài còn tùy từng job và quyền dùng nguồn. `files` không phải container triển khai độc lập. Compose có frontend, backend, worker và DB; Ollama chưa là service trong Compose.

## 4. C4 Level 3 — Components bên trong backend

```mermaid
flowchart LR
    ui["Frontend qua /api/"]
    gh["GitHub API"]
    provider["LLM adapter target<br/>Ollama/API hoặc template fallback"]
    db[("PostgreSQL + pgvector")]
    fs[("Local scoped files / cache")]
    subgraph backend["FastAPI modular monolith + Python worker dùng chung service"]
      routes["API routes + Pydantic<br/>validation, response, job status"]
      inputs["Profiles + CV/JD service<br/>draft/confirm; scope"]
      jobs["Job lifecycle + worker runner<br/>enqueue/claim/lease/retry"]
      corpus["KB + provenance<br/>corpus, skills, alias, resource"]
      ingest["Ingestion<br/>PDF parse, GitHub static AST, chunk/locator"]
      indexes["Index lifecycle<br/>version, membership, validate/publish"]
      retrieve["Retrieval<br/>BM25 + dense + RRF + rules"]
      evidence["Evidence + gap<br/>E0–E3, coverage, citation, abstain"]
      planner["Roadmap + progress<br/>DAG, giờ, backlog"]
      llm["Explanation adapter + privacy gate<br/>facts-only, fallback"]
      deletion["Deletion + history<br/>fence worker, dọn scope"]
    end
    ui --> routes
    routes --> inputs
    routes --> jobs
    routes --> evidence
    routes --> planner
    routes --> deletion
    jobs --> ingest
    jobs --> indexes
    jobs --> evidence
    jobs --> planner
    ingest --> corpus
    ingest --> indexes
    ingest --> gh
    retrieve --> indexes
    retrieve --> corpus
    evidence --> retrieve
    evidence --> inputs
    planner --> evidence
    planner --> corpus
    llm --> evidence
    llm --> planner
    llm --> provider
    deletion --> jobs
    inputs --> db
    jobs --> db
    corpus --> db
    indexes --> db
    retrieve --> db
    evidence --> db
    planner --> db
    deletion --> db
    ingest --> fs
    deletion --> fs
```

### Trách nhiệm và ranh giới

| Module | Trách nhiệm | Ranh giới cần giữ |
|---|---|---|
| API routes | Nhận request, Pydantic validation, trả 201/200/202 theo contract, không chứa business logic | Không tin profile ID do client gửi là quyền truy cập |
| Profiles/CV/JD | Owner scope, draft, xác nhận input, version bất biến | CV/JD thuộc profile; không vào KB chung |
| Job lifecycle/worker | Job durable trong PostgreSQL; claim/heartbeat/recovery, retry idempotent, publish có lease/fence | Không giữ transaction lúc parse, gọi GitHub/model; worker cũ không publish |
| KB/provenance | Source revision, corpus version, canonical skill/alias/graph/resource | Mọi nội dung cần rights basis; nguồn bị blocked không được phục vụ |
| Ingestion | PDF text/locator, repo pinned commit, AST/config/dependency, chunk và secret exclusion | Không thực thi repo; không mất file/line/page locator |
| Index/retrieval | Build versioned, vector(1024), BM25, RRF, rule rerank và lọc scope/version | Similarity không là evidence level; chỉ index validated/active phù hợp purpose |
| Evidence/report | E0–E3, gap, coverage bắt buộc/ưu tiên, citation support, abstention | Thiếu evidence không đồng nghĩa thiếu năng lực; mẫu số 0 = N/A |
| Planner/progress | DAG prerequisite, ngân sách giờ, backlog, resource phù hợp, tiến độ | Progress không tự nâng E-level; giờ chưa biết là NULL, không phải 0 |
| LLM adapter | Diễn giải facts đã kiểm chứng; provider tùy chọn, privacy gate, template fallback | Nguồn là dữ liệu không tin cậy; không tự tạo evidence/citation |
| Deletion/history | Truy vết snapshot; fence job và xóa private file/SQL/vector/cache | Xóa theo scope, không xóa KB dùng chung; lịch sử không cản quyền xóa |

Đây là **ranh giới module**, chưa phải yêu cầu tạo mỗi ô thành một package hoặc service độc lập. Repository hiện có `api_profiles.py`, `api_jobs.py`, `profiles.py`, `jobs.py`, `corpus.py`, `indexes.py` và model nền; các module CV/JD, retrieval hybrid, evidence, planner và deletion chưa có.

## 5. Data Flow Diagram — luồng phân tích và xóa

```mermaid
flowchart TD
    user["Người dùng"]
    api["FastAPI: tạo job 202 / polling GET"]
    jobs[("jobs theo scope")]
    worker["Python worker: claim / lease / publish"]
    subgraph shared["Knowledge scope dùng chung"]
      kbSrc["Taxonomy + learning resources<br/>source revisions / corpus version"]
      kbIndex[("KB index<br/>normalization / resources")]
      kbSrc --> kbIndex
    end
    subgraph private["Profile scope riêng"]
      inputs["CV/JD draft → confirmed<br/>source + locator"]
      repo["Repo tùy chọn<br/>pinned commit / Partial"]
      privateSrc["Private source + chunks<br/>CV/JD và code; locator"]
      codeIndex[("Private code-evidence index<br/>repo snapshot được chọn")]
      report["Analysis + evidence<br/>input/index IDs pinned"]
      roadmap["Roadmap + progress"]
      repo --> privateSrc --> codeIndex
      inputs --> privateSrc
      report --> roadmap
    end
    result["Report + citation + roadmap UI"]
    deletion["Delete profile: fence worker, dọn private file/cache/SQL"]
    user --> inputs
    user --> repo
    user -->|phân tích / roadmap| api
    api -->|INSERT job; trả 202| jobs
    user -->|polling qua UI| api
    api -->|GET status| jobs
    jobs -->|claim| worker
    worker -->|ghi dữ liệu đúng scope| privateSrc
    worker -->|chỉ đọc corpus/index đã pin| kbIndex
    worker -->|đọc code index đã pin| codeIndex
    worker -->|ghi kết quả| report
    inputs --> report
    repo --> report
    report --> result
    roadmap --> result
    user -->|yêu cầu xóa| deletion
    deletion -->|fence/cancel job profile| jobs
    deletion -->|xóa private sources/files| privateSrc
    deletion -->|xóa private index| codeIndex
    deletion -->|xóa report/progress| report
    deletion --> roadmap
```

KB và index taxonomy/tài nguyên học thuộc knowledge scope dùng chung; xóa một profile không xóa chúng. CV/JD, repo, code index, analysis và roadmap thuộc profile scope. CV/JD có thể lưu source/locator mà không đưa vào code-evidence index. Analysis dùng confirmed CV/JD cùng corpus interpretation; repo có thể vắng mặt hoặc Partial. Kết quả pin đúng input, repo snapshot và index version, không đọc lại “latest”. Khi xóa profile, worker phải bị fence trước khi dọn SQL, file và cache để không tái tạo dữ liệu đã xóa.

## 6. High-Level RAG Architecture

```mermaid
flowchart LR
    subgraph shared["Knowledge scope dùng chung"]
      kb["ESCO/O*NET, aliases, graph<br/>learning resource metadata"]
      kbParse["Provenance + chunk theo nguồn"]
      kbIndex[("KB corpus/index version<br/>skill normalization; learning resources")]
      kb --> kbParse --> kbIndex
    end
    subgraph private["Profile scope riêng"]
      cvjd["CV/JD confirmed<br/>source + locator; không mặc định code index"]
      repo["Repo pinned commit<br/>AST, secret filter, code chunk + locator"]
      codeIndex[("Private code-evidence index<br/>vector(1024) + BM25 theo build")]
      repo --> codeIndex
    end
    query["JD/skill query<br/>scope + corpus/index pinned"]
    retrieve["BM25 + dense cosine exact<br/>RRF + exact match + rules"]
    gate["Access + scope/version/locator validation"]
    engine["Evidence Engine<br/>E0–E3, coverage, citation, abstain"]
    planner["Roadmap planner<br/>prerequisite + hours"]
    privacy["Privacy gate<br/>facts tối thiểu vẫn có thể nhạy cảm"]
    explain["LLM local hoặc template mặc định<br/>cloud chỉ khi policy cho phép + opt-in"]
    output["Report + roadmap có nguồn"]
    kbIndex --> retrieve
    codeIndex --> retrieve
    query --> retrieve --> gate --> engine --> planner
    cvjd --> engine
    kbIndex --> planner
    engine --> privacy
    planner --> privacy --> explain --> output
```

BGE-M3 tạo embedding 1024 chiều cho build cần dense retrieval; chunk, BM25 artifact, vector và cấu hình phải pin theo index version. Ba mục đích retrieval là **skill normalization**, **code evidence**, **learning resources**. Normalization/resource dùng KB chung; code evidence chỉ dùng profile và repo snapshot đã chọn. CV/JD giữ source/locator và chỉ vào index thích hợp nếu contract feature quy định, không mặc định đưa vào code-evidence index. Validator kiểm quyền đọc nguồn hiện tại, scope, version và locator trước khi dùng evidence. Similarity không quyết định E-level.

Evidence Engine và planner xử lý quy tắc nghiệp vụ. LLM chỉ diễn giải facts đã kiểm chứng, không tự tạo evidence/citation. **Facts tối thiểu vẫn có thể tiết lộ thông tin suy ra từ CV/repo**: mặc định dùng local hoặc template fallback; cloud chỉ được gọi khi privacy policy cho phép **và** người dùng đã opt-in. Khi provider lỗi, dùng template fallback.

Metadata index hiện có chỉ phục vụ lookup alias theo corpus; chưa phải hybrid-ready. Vector, BM25 artifact, chunk và hybrid retrieval ở đây là mục tiêu Phase 3–4. Nếu BM25 artifact lưu ngoài SQL, nó cần key/checksum/config theo index version; artifact private nằm trong deletion manifest của profile. Exact vector search là baseline; HNSW/cross-encoder không thuộc MVP mặc định.

## 7. Đối chiếu với Database & Knowledge Base Design

| Chủ đề | Quyết định trong design đã duyệt | Kiến trúc này thể hiện / việc cần giữ |
|---|---|---|
| Số bảng | 28 bảng trong brief; design logic 33 bảng, gồm 5 bảng liên kết bổ sung, 15 bảng nền Phase 1 | Container/Component không tự tạo thêm bảng; ERD chi tiết vẫn ở design DB |
| Scope | Một knowledge scope dùng chung; mỗi profile có một private scope, không phải account | KB và private input/index tách theo scope; mọi truy vấn truyền scope tường minh, FK không thay filter |
| Version/provenance | Source revision → corpus membership → index membership/build → analysis/roadmap pin đúng ID | Sơ đồ dữ liệu và RAG pin nguồn, corpus, model/config, index và locator; không lấy latest cho lịch sử |
| KB/index membership | KB index phải chứa đúng toàn bộ corpus sources; code index chỉ chọn nguồn thuộc repo snapshot đã chọn | Ingestion/validator kiểm membership hai chiều; không trộn CV/JD vào code index |
| Index representation | Metadata lookup khác hybrid index; embedding thuộc index entry của build | Sơ đồ RAG ghi rõ metadata đã có, hybrid mới dự kiến; vector(1024) không gắn vào chunk bất biến dùng chung |
| Job/publication | `jobs` trong PostgreSQL; lease, fencing, lock scope trước publish; retire/activate cùng transaction | Worker là process dùng chung code; API enqueue, UI polling; không thêm queue broker |
| Source bị chặn | Fail-closed cho merged definition; report cũ có source blocked trả unavailable đã redaction | Validator/access gate cần hoạt động cả lúc đọc, không chỉ lúc ingest; source rights ưu tiên hơn history |
| Deletion | Fence worker, xóa private DB/file/cache; giữ KB | Deletion là workflow xuyên kho, không chỉ DELETE SQL |
| Alias/graph | Alias mơ hồ không tự chọn; prerequisite phải đủ căn cứ, DAG | Normalization trả ứng viên xác nhận; planner không biến nguồn bị chặn thành “không có prerequisite” |
| Lịch sử | Input/index/corpus pin tại analysis, roadmap pin resource index nếu dùng | Giao diện đọc version đã pin; progress riêng không sửa report |

**Điểm thiếu hoặc lệch đã phát hiện:**

1. Design DB §8.5 quy định job lifecycle. Code hiện có service `enqueue/claim/heartbeat/recover`, metadata-index API `202`, knowledge-scoped polling và Compose runner cho metadata publication. Frontend polling UI và handlers cho job kinds khác chưa có.
2. Design DB §8.2/§8.8 có `index_entries`, vector/BM25 artifact và điều kiện hybrid, nhưng migration/code hiện mới là metadata index. Phải có ranh giới representation trong interface retrieval; không trả metadata lookup như kết quả hybrid.
3. Design DB §8.1–8.4 mới là logical contract cho CV/JD, repo, analysis và roadmap; code tương ứng chưa có. Sơ đồ Component là module dự kiến, không biểu thị chúng đã triển khai.
4. Design DB §8.6 đặt ràng buộc worker fencing trước khi xóa; chưa có API/service deletion, private file store hoặc cache. Contract xóa cần được xác định ngay khi thêm private storage, rồi kiểm chứng xuyên kho ở Phase 8.
5. Design DB §8.7–8.9 mô tả identity taxonomy, artifact BM25 và migration, nhưng chưa chỉ định package/interface cụ thể cho feature sau. Architecture này nêu trách nhiệm module; API contract, storage key/validator chi tiết cần chốt trong spec tương ứng, không tự tạo DDL mới ở đây.
6. Design DB có **ghi chú hiện trạng cũ** (“chưa có SQLAlchemy/Alembic/bảng nghiệp vụ”), trong khi code hiện đã có ORM/migration nền. Khi dùng design làm nguồn kỹ thuật, tách quyết định đã duyệt khỏi ghi chú hiện trạng tại thời điểm viết.
7. Frontend Compose hiện proxy `/api/` qua Nginx, trong khi design DB không mô tả đường network. Sơ đồ Container bổ sung đường này theo config đang có; không suy ra đã có UI gọi API nghiệp vụ.

## 8. Đã triển khai và dự kiến

| Phần | Hiện trạng kiểm từ repository | Trạng thái kiến trúc |
|---|---|---|
| Local Compose | `frontend`, `backend`, `worker`, `db`; chỉ API/frontend có loopback ports; Nginx proxy `/api/` | Worker dùng cùng backend image, không mở port và phụ thuộc DB healthy |
| Frontend | React Router scaffold, trang giới thiệu và 404; chưa gọi API nghiệp vụ | Đã có khung; S01–S09 dự kiến |
| Backend API | FastAPI app, health, `POST/GET profiles`, profile job GET, metadata-index job `202` và knowledge job GET | CV/JD, analysis, roadmap, delete dự kiến; CV/JD draft hiện đồng bộ |
| DB nền | ORM/migration cho scopes, profiles, source, corpus/skill/resource, index metadata và jobs | Đã có trong code; không khẳng định toàn 33 bảng logic đã có |
| KB pilot | Import/seal synthetic pilot, alias lookup và metadata index lifecycle | Có service/test; chưa chứng minh dữ liệu ESCO/O*NET đã nạp DB |
| Job | Enqueue/claim/heartbeat/recover; metadata-index enqueue/status API; fenced metadata publication worker | Có integration tests; chỉ `metadata_index` handler được chạy, frontend polling UI chưa tích hợp |
| RAG/AI | BGE-M3 smoke local; chưa có retrieval hybrid/evidence/planner/LLM adapter | Smoke không là benchmark sản phẩm |
| Private lifecycle | Profile scope nền; chưa có CV/JD/repo private store, deletion toàn kho | Dự kiến theo phase |

## 9. Quyết định cần chốt khi thiết kế feature

- **Worker deployment:** Đã chọn Compose service riêng dùng cùng backend image và PostgreSQL `jobs`; không thêm broker hoặc service nghiệp vụ.
- **Private file storage:** đường dẫn local theo `scope.storage_prefix`, cách làm file write/rename an toàn, retention/log/cache và deletion manifest. Không mặc định có named volume cho private files trong Compose hiện tại.
- **Hybrid BM25 artifact:** lưu trong PostgreSQL hay artifact local versioned; design DB cho phép artifact ngoài SQL nếu có key/checksum. Chọn theo benchmark và giới hạn RAM/M1.
- **LLM provider:** Ollama local, API có privacy gate hoặc chỉ template fallback; không gửi private CV/code lên cloud mặc định.
- **Phạm vi API chi tiết:** contract CV/JD confirm, repo Partial, analysis, roadmap, deletion và job 202/polling sẽ được chốt trong spec feature; không bịa 29 API từ SADD trống.
- **Security khi mở mạng:** local app hiện không có authentication. Nếu deployment rời localhost, cần thiết kế lại access control trước khi cho truy cập; không suy diễn profile UUID là secret.

## 10. Cách kiểm tra tài liệu

Các sơ đồ cần hiển thị được bằng Mermaid Markdown; các link tương đối cần trỏ tới file có thật. Kiểm tra này chỉ xác nhận tính nhất quán của tài liệu, không xác nhận module dự kiến đã hoạt động. Tài liệu đã được duyệt và có thể làm sơ đồ kiến trúc nền cho các spec/plan feature; task hiện tại không tạo implementation plan hoặc code.
