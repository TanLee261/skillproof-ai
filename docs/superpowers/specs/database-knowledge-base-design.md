# SkillProof AI — Database & Knowledge Base Design

**Trạng thái:** Thiết kế đã được chủ dự án duyệt; chưa triển khai DDL/ORM/migration.
**Phạm vi:** Schema logic toàn MVP; schema vật lý đề xuất cho nền Phase 1.
**Ngày:** 2026-12-26.

## 1. Nguồn, hiện trạng và ranh giới

Nguồn nghiệp vụ:

- [Design Brief](../../SkillProof_AI_Design_Brief.docx), đặc biệt §2–5.
- [Yêu cầu và quyết định mở](../../project_requirements.md), REQ-01–17.
- [Roadmap Phase 1](../../project_plan.md).
- [Data pilot](../../../data/README.md) và manifest: chỉ dữ liệu giả lập,
  không phải taxonomy ESCO/O*NET hoặc gold set.

SADD trong `docs/` hiện không có nội dung văn bản. Brief liệt kê 28 bảng,
không cung cấp DDL hoặc bộ API chi tiết. Backend hiện có metadata, liveness
và DB/vector readiness; chưa có SQLAlchemy, Alembic hoặc bảng nghiệp vụ.
PostgreSQL 17/pgvector đã chạy local; smoke embedding 1024 chiều đã được đo
riêng. Không lấy ghi chú hiện trạng cũ trong requirements làm bằng chứng runtime.

**Đã được người dùng chọn:** thiết kế quan hệ tổng thể MVP, đặc tả chi tiết
phần nền Phase 1. Các quyết định kỹ thuật dưới đây là **thiết kế đã duyệt**,
không biến các quyết định nghiệp vụ D1–D9 thành đã chốt.

### Mục tiêu

1. Có ERD và đường liên kết từ profile/input tới report/evidence/roadmap.
2. Cách ly private data giữa các profile ngay từ nền dữ liệu.
3. Giữ provenance, snapshot và version đủ để truy vết kết quả cũ.
4. Cho phép publish index nguyên tử, retry job không nhân đôi kết quả.
5. Phân biệt constraint trong DB với quy tắc cần validator/service.

### Không làm trong task này

- Không tạo bảng, migration, model SQLAlchemy, API hoặc worker.
- Không ingest ESCO/O*NET, chạy private repo, chọn provider LLM.
- Không cam kết schema chi tiết cho tính năng chưa chốt contract.
- Không thêm tài khoản/tenant/auth, event sourcing, vector DB riêng,
  HNSW hoặc hệ thống queue bên ngoài.
- Không coi việc duyệt thiết kế là bằng chứng migration/test đã chạy.

## 2. Phương án và quyết định thiết kế

| Phương án | Đánh đổi | Kết luận |
|---|---|---|
| Chỉ thiết kế bảng dùng ngay Phase 1 | Ít việc ban đầu nhưng dễ thiếu đường nối snapshot, evidence và scope ở phase sau | Không chọn |
| Logic tổng thể MVP + vật lý nền Phase 1 | Phân tích trước các bất biến, vẫn triển khai theo phase | **Người dùng chọn** |
| DDL đầy đủ mọi chức năng ngay bây giờ | Nhiều giả định chưa được duyệt, khóa sớm contract | Không chọn |

Các lựa chọn kỹ thuật của bản draft:

- Một ứng dụng local có thể chứa nhiều profile; profile là đơn vị riêng tư,
  **không phải tài khoản đăng nhập**. KB dùng chung giữa các profile trong cùng
  installation, không có nghĩa được public lên Internet.
- PostgreSQL quan hệ cho identity, FK, lifecycle và version; JSONB chỉ cho
  metadata/locator/config có cấu trúc, không giấu toàn bộ quan hệ trong JSON.
- Giữ 28 thực thể trong brief ở mức logic, thêm 5 bảng liên kết có lý do:
  `corpus_sources`, `skill_sources`, `index_sources`, `index_entries`,
  `analysis_indexes`. Tổng **33 bảng logic**, không phải 33 bảng cần tạo ngay.
- Phase 1 đặc tả **15 bảng nền**. Các bảng CV/JD, repo, chunk/embedding,
  analysis và roadmap chỉ chốt vai trò/đường FK dự kiến, hoàn thiện theo phase.
- Embedding thuộc **index entry của một build**, không đặt duy nhất trên
  chunk dùng chung: cùng một chunk có thể được embed bằng revision/config khác.

## 3. Quy ước và bất biến xuyên bảng

### 3.1 Kiểu dữ liệu

- PK thực thể: `uuid`, UUIDv4 sinh phía backend; bảng liên kết có thể dùng PK
  tổ hợp UUID. Không thêm UUID giả cho mỗi cạnh nếu composite key đã đủ.
- Thời gian: `timestamptz`, lưu UTC, `created_at DEFAULT now()`.
- Số giờ: `numeric(8,2)`, không dùng float; dữ liệu chưa biết phải là NULL,
  không giả thành 0 hoặc thời lượng do hệ thống tự bịa.
- State/kind: `text` + CHECK, không PostgreSQL ENUM để dễ tiến hóa theo migration.
- Metadata: JSONB object, mặc định `{}` khi hợp lệ; không mặc định `[]` cho object.
- Checksum: SHA-256 biểu diễn 64 ký tự hex thường; dùng kiểm tra nội dung,
  không dùng làm quyền truy cập hoặc làm ID chung giữa các profile.
- Tên bảng/cột `snake_case`; tên constraint/index rõ bảng/cột.

### 3.2 Scope và FK

Mỗi profile có đúng một `scope` loại `profile`. KB có một scope loại
`knowledge` trong installation. Mọi bảng private phải truy ra owner scope,
không suy scope từ UUID được client đưa lên.

Với parent/child cùng scope, dùng FK tổ hợp `(parent_id, scope_id)` tới UNIQUE
`(id, scope_id)` của parent khi child lưu cả hai; không chỉ kiểm hai FK rời.
Các cột scope trong quan hệ này NOT NULL để không lọt qua MATCH SIMPLE.

**Ngoại lệ dùng chung có kiểm soát:** private input/report/index có thể tham
chiếu canonical skill/corpus/index thuộc scope KB. Đây là lookup KB dùng chung,
không cho phép trỏ private source/chunk của profile khác. Quan hệ ngoại lệ
phải có validator/trigger được nêu riêng, không mở FK cross-scope tùy ý.

FK không thay thế filter: mọi repository query phải nhận scope tường minh.
UUID không phải cơ chế auth; thiết kế này ngăn nhầm dữ liệu trong ứng dụng
local, không chứng minh an toàn cho SaaS nhiều người dùng. Nếu mở network/
thêm tài khoản phải thiết kế authorization riêng trước khi triển khai.

### 3.3 Các loại version khác nhau

| Version | Đóng băng điều gì |
|---|---|
| `source_documents` revision | Nội dung/metadata nguồn và căn cứ sử dụng tại thời điểm thu |
| `corpus_versions` | Thành viên nguồn, định nghĩa skill, alias, graph và resource |
| `index_versions` | Tập nguồn, corpus, config/model revision và artifact của một build |
| CV/JD confirmed version | Input + skill/requirement người dùng đã xác nhận |
| Repo snapshot | Repository + commit đầy đủ được GitHub cung cấp |
| Analysis/roadmap | Các input/version/index thực tế đã được sử dụng |

Không overwrite embedding cũ để nâng model; không sửa snapshot confirmed
để “cập nhật” report cũ. Xóa dữ liệu cá nhân là ngoại lệ chủ động: lịch sử
không được ưu tiên hơn yêu cầu xóa.

## 4. ERD logic

### 4.1 Nền KB/version/provenance — Phase 1

```mermaid
erDiagram
    scopes ||--o| profiles : private_owner
    scopes ||--o{ source_documents : owns
    scopes ||--o{ corpus_versions : knowledge_only
    corpus_versions ||--o{ corpus_sources : freezes
    source_documents ||--o{ corpus_sources : membership
    skills ||--o{ skill_versions : identity
    corpus_versions ||--o{ skill_versions : versions
    skill_versions ||--o{ skill_sources : provenance
    corpus_sources ||--o{ skill_sources : cites
    skill_versions ||--o{ skill_aliases : names
    skill_versions ||--o{ skill_relations : endpoints
    corpus_versions ||--o{ learning_resources : freezes
    learning_resources ||--o{ resource_skills : teaches
    skill_versions ||--o{ resource_skills : classified_by
    scopes ||--o{ index_versions : owns
    corpus_versions ||--o{ index_versions : taxonomy_base
    index_versions ||--o{ index_sources : freezes
    source_documents ||--o{ index_sources : membership
    scopes ||--o{ jobs : owns
    index_versions o|--o{ jobs : optional_target
```

`skill_relations` có hai FK tới `skill_versions`; diagram rút gọn một đường.
Quan hệ membership thực tế dùng FK tổ hợp như đặc tả bên dưới.

### 4.2 Input, RAG và kết quả — triển khai sau

```mermaid
erDiagram
    profiles ||--o{ cv_versions : owns
    cv_versions ||--o{ cv_skills : confirms
    profiles ||--o{ jd_versions : owns
    jd_versions ||--o{ jd_requirements : confirms
    profiles ||--o{ repositories : selects
    repositories ||--o{ repo_snapshots : pins
    source_documents ||--o{ rag_chunks : locates
    repo_snapshots o|--o{ source_documents : code_source
    rag_chunks ||--o{ chunk_skills : supports
    rag_chunks ||--o{ index_entries : represented_by
    index_versions ||--o{ index_entries : materializes
    profiles ||--o{ analyses : owns
    cv_versions ||--o{ analyses : selected_cv
    jd_versions ||--o{ analyses : selected_jd
    analyses ||--o{ analysis_repos : selected_repos
    repo_snapshots ||--o{ analysis_repos : pinned_snapshot
    analyses ||--o{ analysis_indexes : used_indexes
    index_versions ||--o{ analysis_indexes : exact_build
    analyses ||--o{ gap_items : reports
    jd_requirements ||--o{ gap_items : evaluated_requirement
    gap_items ||--o{ gap_evidence : citations
    source_documents ||--o{ gap_evidence : cited_source
    analyses ||--o{ roadmaps : informs
    roadmaps ||--o{ roadmap_modules : orders
    roadmap_modules ||--o{ module_resources : recommends
    learning_resources ||--o{ module_resources : frozen_resource
    roadmap_modules ||--o| module_progress : current_progress
```

Đây là ERD logic, chưa phải full physical schema của Phase 2–8. Những trường
FK bổ sung như `source_documents.repo_snapshot_id` chỉ được tạo khi phase
tương ứng hoàn thiện contract.

### 4.3 Danh mục 33 bảng và thời điểm

| Nhóm | Bảng | Đặc tả vật lý/triển khai |
|---|---|---|
| Scope/profile | `scopes`, `profiles` | Phase 1 |
| Provenance | `source_documents`, **`corpus_sources`**, **`skill_sources`** | Phase 1 |
| Knowledge | `skills`, `corpus_versions`, `skill_versions`, `skill_aliases`, `skill_relations`, `learning_resources`, `resource_skills` | Phase 1 |
| Index lifecycle | `index_versions`, **`index_sources`** | Phase 1 |
| Vận hành | `jobs` | Phase 1 |
| CV/JD | `cv_versions`, `cv_skills`, `jd_versions`, `jd_requirements` | Phase 2 |
| GitHub | `repositories`, `repo_snapshots` | Phase 3 |
| RAG | `rag_chunks`, `chunk_skills`, **`index_entries`** | Chunk/locator Phase 2–3; index/embedding hoàn thiện Phase 4 |
| Analysis | `analyses`, `analysis_repos`, **`analysis_indexes`**, `gap_items`, `gap_evidence` | Phase 5 |
| Roadmap | `roadmaps`, `roadmap_modules`, `module_resources`, `module_progress` | Phase 6 |

Năm bảng in đậm bổ sung cho brief: thành viên corpus/index không suy từ “latest”;
skill có thể hợp nhất từ nhiều nguồn; embedding không đè build cũ; report
không đọc lại active index tại thời điểm xem.

## 5. Data dictionary nền Phase 1

Ký hiệu: `?` = nullable; cột không có `?` là NOT NULL.
Mọi default/constraint dưới đây là đề xuất cho migration sau khi spec được duyệt.

### 5.1 `scopes`

| Cột | Kiểu/default | Ý nghĩa |
|---|---|---|
| `id` | uuid PK | Owner key |
| `kind` | text: `knowledge`, `profile` | Loại dữ liệu |
| `state` | text default `active`: `active`, `deleting` | Chặn publish khi xóa |
| `storage_prefix` | text UNIQUE | Prefix server sinh theo scope UUID |
| `created_at` | timestamptz now() | Thời điểm tạo |
| `deletion_requested_at` | timestamptz ? | Có khi state=deleting |

UNIQUE `(id, kind)` cho FK kiểm loại. Partial UNIQUE trên `kind` khi
`kind='knowledge'`: một KB dùng chung. CHECK cặp state/deletion timestamp,
knowledge scope không chuyển `deleting` qua luồng xóa profile.

`storage_prefix` bất biến, dạng `scopes/<uuid>/` dưới storage root local;
không lấy prefix từ client, không chứa `..`, absolute path hoặc symlink escape.
API tạo profile phải tạo scope và profile cùng transaction, không để scope
profile “mồ côi” sau transaction thành công.

### 5.2 `profiles`

| Cột | Kiểu/default | Ý nghĩa |
|---|---|---|
| `id` | uuid PK | ID hồ sơ |
| `scope_id` | uuid UNIQUE | Owner scope |
| `scope_kind` | text default `profile`, CHECK = `profile` | FK phân loại |
| `display_name` | text | Tên hiển thị, có thể là nhãn không PII |
| `created_at`, `updated_at` | timestamptz now() | Lifecycle metadata |

FK `(scope_id, scope_kind)` → scopes `(id, kind)`. UNIQUE `(id, scope_id)`
cho FK các bảng private sau này. Tên chỉ cần trim không rỗng, không unique:
hai profile có thể cùng tên. Không bắt email hoặc thêm password/account.
Không lưu raw CV vào profile JSONB.

### 5.3 `source_documents`

Một row là một revision nguồn, không phải “URL mới nhất”.

| Cột | Kiểu/default | Ý nghĩa |
|---|---|---|
| `id` | uuid PK | Source revision ID |
| `scope_id` | uuid FK scopes | Owner |
| `source_kind` | text | `taxonomy`, `resource`, `synthetic`, `cv`, `jd`, `code` |
| `origin_key` | text | External ID/URL key hoặc ID local trong đúng scope |
| `revision_key` | text | Revision upstream hoặc revision local bất biến |
| `content_sha256` | char(64) | Hash bytes/canonical metadata thật đã lưu |
| `content_mode` | text | `metadata_only`, `text`, `file` |
| `title` | text | Nhãn nguồn, không rỗng |
| `source_url` | text ? | URL đã bỏ token/userinfo |
| `language_tag` | text ? | Không đoán ngôn ngữ nếu chưa biết |
| `storage_key` | text ? | File relative trong prefix của scope; không absolute path |
| `text_content` | text ? | Văn bản đã được phép lưu, không phải instruction |
| `metadata` | jsonb object `{}` | Record IDs, công cụ tạo, thông tin nguồn phụ |
| `license_identifier` | text ? | Giữ nguyên license/unknown, không tự cấp license |
| `usage_policy` | text | `link_only`, `local_synthetic`, `user_provided`, `licensed_content` |
| `rights_basis` | text | Căn cứ/manifest reference không rỗng |
| `access_state` | text default `available` | `available`, `blocked` |
| `created_at` | timestamptz now() | Thu/lưu revision |

UNIQUE `(id, scope_id)` và `(scope_id, source_kind, origin_key, revision_key)`.
Không dedup toàn hệ thống chỉ bằng content hash: cùng nội dung khác scope/
quyền sử dụng không được gộp làm một private source.

CHECK:

- `metadata_only`: không `text_content`/`storage_key`.
- `text`: có text không rỗng, không storage key.
- `file`: có storage key, không text inline.
- `link_only` chỉ đi cùng `metadata_only` và URL không rỗng.
- Checksum đúng định dạng; JSONB phải là object.

Nội dung, origin, revision, hash, scope và căn cứ nguồn bất biến sau INSERT.
Chỉ `access_state` được đổi có chủ đích để chặn nguồn mất quyền sử dụng.
Đổi nội dung/căn cứ tạo row revision mới. Nguồn blocked bị loại kể cả khi
report/index cũ đang tham chiếu; không giả rằng bất biến cho phép vượt quyền.

Phase 1 chỉ ingest nguồn KB đã rà soát (`taxonomy/resource/synthetic` thuộc
knowledge scope). CV/JD/code được hoàn thiện typed parent FK ở Phase 2–3;
không đặt profile text vào KB. URL safety/path/manifest/hash thực phải được
validator kiểm; CHECK SQL không thể xác nhận quyền sử dụng về pháp lý.

### 5.4 `corpus_versions`

| Cột | Kiểu/default | Ý nghĩa |
|---|---|---|
| `id` | uuid PK | Corpus release |
| `scope_id` | uuid | Phải là knowledge scope |
| `scope_kind` | text default `knowledge`, CHECK = `knowledge` | FK phân loại |
| `version_tag` | text | Nhãn release, ví dụ synthetic-pilot-v1 |
| `state` | text default `building` | `building`, `validated`, `failed`, `retired` |
| `manifest_sha256` | char(64) ? | Required khi validated/retired |
| `validation_summary` | jsonb object `{}` | Số row, lỗi đã kiểm, validator version |
| `created_at` | timestamptz now() | Tạo |
| `validated_at` | timestamptz ? | Seal thành công |

UNIQUE `(scope_id, version_tag)`, `(id, scope_id)`.
FK `(scope_id, scope_kind)` → scopes `(id, kind)`.
`building → validated/failed`; `validated → retired`. Retry failed tạo
corpus version mới, không sửa release thất bại thành release cùng identity.
Retired giữ nội dung cho lịch sử, không làm nền cho index mới mặc định.

Không có `is_active` corpus độc lập gây lệch với index: active index chỉ rõ
corpus của nó. Các luồng normalization/resource cho một analysis phải thống
nhất corpus như phần 8.

### 5.5 `corpus_sources` — bổ sung

| Cột | Kiểu/default | Ý nghĩa |
|---|---|---|
| `corpus_version_id`, `source_document_id` | uuid, PK tổ hợp | Thành viên snapshot |
| `scope_id` | uuid | Knowledge scope dùng chung cho cả hai FK |

FK `(corpus_version_id, scope_id)` → corpus_versions `(id, scope_id)`;
`(source_document_id, scope_id)` → source_documents `(id, scope_id)`.
Không có FK tới source “latest”. Một source revision có thể được dùng lại
trong nhiều corpus nhưng không thể bị sửa nội dung.

### 5.6 `skills`

| Cột | Kiểu/default | Ý nghĩa |
|---|---|---|
| `id` | uuid PK | Canonical identity ổn định |
| `canonical_key` | text UNIQUE | Key có namespace do hệ thống quản lý |
| `created_at` | timestamptz now() | Tạo identity |

Key không rỗng, bất biến, không dùng human label làm PK. Tên/description
không ở bảng này để không sửa lịch sử khi đổi label. Không ép alias giống
nhau thành cùng canonical skill. ESCO/O*NET external IDs giữ provenance,
không tự kết luận hai taxonomy đồng nhất.

### 5.7 `skill_versions`

| Cột | Kiểu/default | Ý nghĩa |
|---|---|---|
| `corpus_version_id`, `skill_id` | uuid, PK tổ hợp | Skill trong release |
| `preferred_label` | text | Không rỗng |
| `description` | text ? | Nội dung được phép dùng |
| `language_tag` | text default `und` | Nhãn chưa xác định dùng und |

FK corpus → corpus_versions; skill → skills. Skill không xuất hiện trong
release mới không làm xóa định nghĩa ở release cũ. Tất cả bảng con trỏ skill
theo `(corpus_version_id, skill_id)`, không trỏ identity rồi đọc label mới nhất.

### 5.8 `skill_sources` — bổ sung

| Cột | Kiểu/default | Ý nghĩa |
|---|---|---|
| `corpus_version_id`, `skill_id`, `source_document_id` | uuid, PK tổ hợp | Nhiều nguồn cho một định nghĩa hợp nhất |
| `locators` | jsonb array không rỗng | Record key/page/section của nguồn |

FK `(corpus_version_id, skill_id)` → skill_versions;
`(corpus_version_id, source_document_id)` → corpus_sources.
Trước seal phải có ≥1 provenance row cho mỗi skill_version. Không bỏ nguồn
phụ khi merge hai record. Locator array giữ nhiều vị trí trong cùng source;
JSON schema kiểm tại validator, không xem số lượng locator là chất lượng evidence.

### 5.9 `skill_aliases`

| Cột | Kiểu/default | Ý nghĩa |
|---|---|---|
| `corpus_version_id`, `skill_id` | uuid | Skill version |
| `language_tag` | text default `und` | Locale của alias |
| `alias_text`, `alias_normalized` | text | Bản gốc và bản lookup |
| `source_document_id` | uuid | Provenance thuộc corpus |
| `locators` | jsonb array không rỗng | Các vị trí record của assertion từ nguồn này |

PK `(corpus_version_id, skill_id, language_tag, alias_normalized, source_document_id)`.
FK tới skill_versions và corpus_sources cùng corpus.
Normalization đề xuất: Unicode NFKC → casefold → trim/gộp whitespace,
**không tự bỏ dấu tiếng Việt**. Validator so sánh lại normalized value.

Không UNIQUE alias theo corpus: một alias có thể trỏ nhiều skill; kết quả
lookup mơ hồ phải yêu cầu xác nhận, không chọn row đầu tiên.
Mỗi row là assertion từ **một nguồn**. Hai nguồn có cùng alias/skill phải giữ
hai row, không chọn một source đại diện rồi bỏ nguồn còn lại. Trong cùng
source, các dạng viết có cùng normalized value giữ `alias_text` đại diện
và gộp locators; bản gốc vẫn ở source revision. Lookup DISTINCT `skill_id`
sau filter quyền, không coi hai provenance rows của cùng skill là ambiguity.

### 5.10 `skill_relations`

| Cột | Kiểu/default | Ý nghĩa |
|---|---|---|
| `corpus_version_id`, `skill_id`, `related_skill_id`, `relation_type` | uuid/uuid/uuid/text | Cạnh logic có version |
| `source_document_id` | uuid | Nguồn assertion nằm trong corpus |
| `locators` | jsonb array không rỗng | Căn cứ cho assertion |

PK gồm cả năm cột identity: `(corpus_version_id, skill_id, related_skill_id,
relation_type, source_document_id)`. Hai nguồn khẳng định cùng cạnh giữ
hai row; không làm mất provenance lúc dedup. Validator/planner làm việc
trên DISTINCT cạnh logic, không đếm số nguồn như số prerequisite.
`relation_type IN ('prerequisite','related')`; `skill_id != related_skill_id`.
Hai FK `(corpus_version_id, skill_id/related_skill_id)` → skill_versions,
FK nguồn → corpus_sources. Với prerequisite: **skill_id cần related_skill_id**.
Related đối xứng lưu một row với `skill_id < related_skill_id` theo thứ tự UUID.

Không chu trình prerequisite là validation toàn graph trước seal; không
giả rằng CHECK một row ngăn được chu trình nhiều cạnh. Planner vẫn phải
validate input ở Phase 6. Hướng cạnh này khớp pilot `requires_skill_id`.

### 5.11 `learning_resources`

| Cột | Kiểu/default | Ý nghĩa |
|---|---|---|
| `id` | uuid PK | Resource revision trong corpus |
| `corpus_version_id` | uuid FK | Version định nghĩa |
| `resource_key` | text | Identity local ổn định qua release |
| `title`, `url` | text | Metadata được rà soát |
| `language_tag` | text ? | Không đoán |
| `estimated_hours` | numeric(8,2) ? | CHECK >0 khi có |
| `source_document_id` | uuid | Provenance snapshot |
| `locator` | jsonb object | Record/URL metadata |

UNIQUE `(corpus_version_id, resource_key)`, `(corpus_version_id, id)`.
FK `(corpus_version_id, source_document_id)` → corpus_sources.
URL normalize bởi service; không strip query parameter làm thay đổi identity
nếu chưa có quy tắc provider. Không dùng URL live để thay metadata report cũ.

Link-only không được tải nội dung trang vào description/chunk. Resource chưa
có duration không mặc định dùng trong lịch có budget cứng; Phase 6 phải
chốt chính sách ước lượng/loại trừ qua D5.

### 5.12 `resource_skills`

PK `(corpus_version_id, resource_id, skill_id)`, các cột uuid NOT NULL.
FK `(corpus_version_id, resource_id)` → learning_resources;
`(corpus_version_id, skill_id)` → skill_versions. Không ghép resource của
corpus A với skill label của corpus B.

### 5.13 `index_versions`

| Cột | Kiểu/default | Ý nghĩa |
|---|---|---|
| `id` | uuid PK | Build identity |
| `scope_id` | uuid FK | Owner index |
| `purpose` | text | `skill_normalization`, `code_evidence`, `learning_resources` |
| `version_no` | integer >0 | Tăng trong scope/purpose dưới lock |
| `corpus_version_id` | uuid FK | Canonical KB release đã seal |
| `representation` | text | `metadata`, `hybrid` |
| `state` | text default `building` | `building`, `validated`, `active`, `retired`, `failed` |
| `builder_version` | text | Revision/version code build không rỗng |
| `config` | jsonb object | Normalization/chunk/BM25/embedding config rõ ràng |
| `config_sha256` | char(64) | Canonical UTF-8 JSON, sorted keys, không NaN |
| `embedding_model`, `embedding_revision` | text ? | Required với hybrid |
| `embedding_dimension` | integer ? | Hybrid phải =1024 |
| `validation_summary` | jsonb object `{}` | Bằng chứng build đủ điều kiện |
| `created_at` | timestamptz now() | Bắt đầu |
| `validated_at`, `activated_at` | timestamptz ? | Theo lifecycle |

UNIQUE `(id, scope_id)`, `(scope_id, purpose, version_no)`.
Partial UNIQUE `(scope_id, purpose) WHERE state='active'`.
Trigger/validator kiểm purpose/scope: normalization/resources thuộc KB;
code_evidence thuộc profile scope. FK corpus là ngoại lệ đọc KB có kiểm soát.

Phase 1 chỉ có thể activate **metadata index** của KB: snapshot lookup bằng
SQL đối với skills/resources, chưa có BM25/embedding materialization.
Không báo đây là hybrid retrieval đã sẵn sàng. Phase 4 chuyển sang build
`hybrid` mới; API retrieval phải yêu cầu đúng representation, không silently
coi metadata index là vector index.

Với metadata, ba trường embedding phải NULL. Với hybrid, model/revision
không rỗng và dimension=1024. Config, corpus, representation, membership và
embedding không đổi sau validation; state/timestamp là ngoại lệ lifecycle.
Một build failed/retired không được đổi thành active; rollback là publish
build mới với config/nguồn cũ, không sửa report hoặc re-activate tùy tiện.

### 5.14 `index_sources` — bổ sung

PK `(index_version_id, source_document_id)`, thêm `scope_id` NOT NULL.
FK `(index_version_id, scope_id)` → index_versions;
`(source_document_id, scope_id)` → source_documents.

Với index KB, **tập index_sources phải bằng toàn bộ corpus_sources của corpus
đã pin**, cho cả metadata và hybrid representation; Phase 1 không hỗ trợ
chọn subset nguồn trong một corpus. Validator so sánh hai chiều trước seal,
trigger bảo vệ same-scope/corpus và frozen membership. Vì corpus đã seal,
tập này không tự tăng khi import nguồn vào corpus mới.

Metadata lookup đọc skill/resource đúng corpus index, thêm filter purpose
và điều kiện availability ở §7.2.1. Một merged skill không thể mang nội dung
từ source ngoài index vì mọi nguồn đóng góp đều là corpus/index member.
Hybrid chỉ materialize các đối tượng phù hợp purpose (ví dụ skill vs resource)
và phải kiểm coverage tập đối tượng đó; mọi nguồn corpus vẫn được ghi để
truy vết. Muốn loại một nguồn khỏi KB build thì tạo corpus release mới với
định nghĩa/provenance được rà soát lại, không cắt source khỏi index cũ.

Không suy membership từ tất cả source có cùng scope vì như vậy bản build cũ
sẽ tự nhận nguồn mới.
Với code index sau này, nguồn phải là file của repo snapshot được chọn trong
profile; chỉ trường hợp này được chọn subset nguồn rõ ràng theo các snapshot,
không cần bằng mọi source trong profile. Source CV/JD không tự vào code index.

### 5.15 `jobs`

| Cột | Kiểu/default | Ý nghĩa |
|---|---|---|
| `id` | uuid PK | Polling identity |
| `scope_id` | uuid FK | Owner, NOT NULL kể cả job KB |
| `kind` | text | Operation đăng ký trong service, không rỗng |
| `idempotency_key` | text | Token không chứa secret, tối đa 200 ký tự |
| `request_sha256` | char(64) | Fingerprint input/version/config, không chứa raw text |
| `state` | text default `queued` | `queued`, `running`, `succeeded`, `partial`, `failed`, `cancelled` |
| `attempt_count` | integer default 0 | >=0 |
| `max_attempts` | integer default 3 | >0; attempt_count <= max_attempts |
| `lease_token` | uuid ? | Fencing token của lần chạy |
| `lease_expires_at` | timestamptz ? | Hạn lease |
| `available_at` | timestamptz now() | Lịch retry |
| `progress_percent` | smallint default 0 | CHECK 0..100 |
| `input_source_id`, `target_index_id` | uuid ? | FK typed cùng scope khi áp dụng |
| `corpus_version_id` | uuid ? | KB release liên quan |
| `parameters` | jsonb object `{}` | Allowlisted config, không secrets/raw CV |
| `result_ref` | jsonb object ? | ID kết quả/version; không dùng để bypass owner check |
| `error_code`, `error_message_safe` | text ? | Lỗi đã redaction, không traceback/DSN/token |
| `created_at`, `updated_at` | timestamptz now() | Theo dõi |
| `started_at`, `finished_at` | timestamptz ? | Theo state |

UNIQUE `(id, scope_id)`, `(scope_id, kind, idempotency_key)`.
FK typed `(input_source_id, scope_id)` và `(target_index_id, scope_id)`;
target index/corpus phải khớp nếu cùng được chỉ định. Input IDs cho feature
sau phải có typed link/validator rõ trong spec feature, không tự coi JSONB
result/payload là FK đã được DB bảo vệ.

CHECK state/timestamp: queued chưa có finished/lease; running có started,
lease token/expiry, chưa finished; terminal có finished và không giữ lease.
Succeeded có progress=100; partial không bị coi như succeeded.
Retry tự động chỉ chuyển running → queued khi còn ngân sách; giữ nguyên
attempt_count và fingerprint. `failed` là terminal. Quy tắc recovery ở §8.5.

## 6. Index và chính sách FK

Ngoài PK/UNIQUE ở trên, index tối thiểu đề xuất:

| Bảng | Index bổ sung | Truy vấn |
|---|---|---|
| source_documents | `(scope_id, source_kind, created_at)` | Liệt kê nguồn trong owner |
| corpus_sources | `(source_document_id, corpus_version_id)` | Reverse provenance/deletion review |
| skill_versions | `(skill_id, corpus_version_id)` | Lịch sử canonical skill |
| skill_sources | `(source_document_id, corpus_version_id)` | Tìm định nghĩa bị ảnh hưởng |
| skill_aliases | `(corpus_version_id, language_tag, alias_normalized)` | Exact lookup, trả cả ứng viên mơ hồ |
| skill_aliases | `(source_document_id, corpus_version_id)` | Reverse provenance, source blocking |
| skill_relations | `(corpus_version_id, related_skill_id)` | Reverse prerequisite |
| skill_relations | `(source_document_id, corpus_version_id)` | Tìm assertion cạnh bị ảnh hưởng |
| learning_resources | `(corpus_version_id, source_document_id)` | Validate provenance |
| resource_skills | `(corpus_version_id, skill_id, resource_id)` | Resource theo skill |
| index_versions | `(scope_id, purpose, created_at)` | Build history |
| index_sources | `(source_document_id, index_version_id)` | Tìm build chứa nguồn |
| jobs | `(available_at, created_at, id)` partial state=queued | Claim queue |
| jobs | `(lease_expires_at)` partial state=running | Reclaim expired lease |
| jobs | `(scope_id, created_at, id)` | Poll/list/deletion |

FK không tự tạo index trên child trong PostgreSQL; migration phải rà mọi FK
với query/deletion thực tế, không thêm index trùng prefix PK một cách máy móc.
Chưa thêm GIN toàn JSONB hoặc HNSW; Phase 4 chọn index từ truy vấn/benchmark.

**Mặc định ON DELETE RESTRICT/NO ACTION**, không cascade từ shared skill,
corpus, source hoặc index sang report để mất lịch sử âm thầm.
Các bảng private thuộc scope có thể dùng ON DELETE CASCADE từ scope trong
migration của feature khi đã có deletion graph test. Mọi cạnh cùng version/
scope phải được chỉ rõ; không ghép tùy tiện một FK restrict khác chặn xóa.

Không dùng soft-delete làm cách hoàn thành yêu cầu xóa dữ liệu. Delete service
phải xóa theo dependency order hoặc cascade đã kiểm chứng, sau khi fence worker
và dọn file/cache; delete SQL đơn lẻ chưa đủ.

## 7. Immutability, validation và publication

### 7.1 DB thực thi gì?

- FK, composite scope/version FK, NOT NULL, UNIQUE, CHECK kiểu/range/state.
- Partial unique chặn hai active index cùng scope/purpose.
- Trigger guard chuyển lifecycle hợp lệ, chặn sửa frozen payload/membership.
- Chặn thay đổi định nghĩa skill identity/source payload đã được dùng.
- Trigger kiểm purpose/scope và quan hệ membership cần nhiều parent.

Các trigger guard phải kiểm/lock cùng parent version row với publisher, không
chỉ SELECT trạng thái rồi INSERT: tránh race insert child đúng lúc seal.
Khi parent corpus không còn building, không INSERT/UPDATE/DELETE các row
`corpus_sources`, `skill_versions`, `skill_sources`, `skill_aliases`,
`skill_relations`, `learning_resources`, `resource_skills`.
Index validated/active/retired không được thay membership/materialization.

### 7.2 Service/validator thực thi gì?

- Quyền sử dụng nguồn, source checksum thật, URL/path safety, locator schema.
- Alias normalization, dedup có giữ provenance, DAG prerequisite.
- Corpus có ≥1 skill, mỗi skill có provenance, mọi member source available,
  external identity mapping không tự tạo equivalence.
- Resource được đưa vào index phải có skill mapping; unknown duration vẫn NULL.
- Index nguồn/corpus/config nhất quán. Metadata index chỉ kiểm metadata
  lookup; hybrid thêm chunk coverage, model revision, finite vector(1024),
  norm và BM25 artifact/config trước khi đủ điều kiện.

Validation chạy trên snapshot đang khóa: ứng dụng có thể chuẩn bị kiểm tra
nặng ngoài transaction nhưng khi seal phải khóa parent, so lại fingerprint/
membership và không cho writer đổi nội dung trong cửa sổ cuối.

### 7.2.1 Nguồn bị chặn và nội dung đã hợp nhất

Chọn chính sách **fail-closed**, không suy rằng có một nguồn còn tốt là đủ
cho toàn bộ nội dung đã được hợp nhất:

1. Skill definition chỉ eligible khi **tất cả** source trong `skill_sources`
   của definition đều available. Một source bị blocked làm cả definition
   không eligible; không giữ nguyên merged description rồi chỉ bỏ citation xấu.
2. Alias assertion cần chính source của nó available **và** skill definition
   eligible. Nhiều assertion nguồn cho cùng alias được DISTINCT sau filter.
3. Cạnh logic còn căn cứ nếu có ≥1 assertion available và hai endpoint
   eligible: đây là cùng một assertion quan hệ, không phải văn bản hợp nhất.
   Nếu mọi assertion của một prerequisite bị blocked, không được hiểu rằng
   skill “không có prerequisite”: đánh dấu graph không đủ căn cứ cho skill
   đó và các kế hoạch phụ thuộc; planner từ chối lập lịch phần bị ảnh hưởng.
4. Resource cần source của nó available và các skill mapping eligible;
   không trả label/description của skill đã bị chặn qua resource.
5. Chunk/evidence cần source riêng available và owner scope còn active.
   Khi đọc một report/roadmap có source trực tiếp bị blocked **hoặc** có
   blocked source trong corpus/index đã pin, không trả lại cached claim,
   summary, citation snippet hoặc lịch học cũ; trả trạng thái unavailable
   đã redaction. Đây là lựa chọn bảo thủ cho MVP khi chưa có lineage ở
   mức từng câu của summary, có thể làm một report không đọc được dù chỉ
   một nguồn KB ít liên quan bị chặn. Không tự viết lại kết quả lịch sử.

Việc lookup KB hiện tại vẫn có thể trả definition độc lập còn eligible;
quy tắc report lịch sử ở bước 5 cố ý chặt hơn. Version ID/membership không
đổi do access filter, nhưng quyền đọc hiện tại luôn có ưu tiên.
Rebuild corpus/index/report sau khi rà soát lại nội dung là thao tác mới,
không tự copy merged text của bản bị chặn sang release mới.
Đây là chính sách kỹ thuật đề xuất cần được người dùng duyệt cùng spec;
không tuyên bố đã có triển khai source-revocation trong backend.

### 7.3 Activate index nguyên tử

1. Build mới ở `building`; không thay active build.
2. Validator seal thành `validated`; thất bại thành `failed`.
3. Transaction publish khóa scope trước, rồi candidate index/current active
   theo thứ tự UUID ổn định; kiểm candidate validated và scope active.
4. Corpus phải validated, nguồn vẫn available, fingerprint/version đúng.
5. Retire active cũ **trước** khi set candidate active trong cùng transaction;
   partial UNIQUE vẫn bảo vệ race.
6. Commit mới hiện pointer active mới. Bất kỳ lỗi nào rollback cả transaction:
   active cũ không bị bỏ lại ở trạng thái retired.

Không gọi model/network hoặc chạy validator dài trong transaction publish.
Reader khi cần “current” chọn active trong một transaction/snapshot; reader
lịch sử dùng ID đã pin, không tự đổi sang current.

## 8. Hợp đồng logic cho các phase sau

Các mục này là guardrail cho thiết kế, không phải DDL đã chốt cho phase sau.

### 8.1 CV/JD — Phase 2

`cv_versions`, `jd_versions`: có profile/scope, revision, source_document_id,
state draft/confirmed và corpus dùng chuẩn hóa. Draft được sửa; confirmed
không sửa input/child skill/requirement. Khi đổi text nguồn, tạo source revision
mới và cập nhật draft pointer, không sửa source cũ.

`cv_skills`, `jd_requirements`: giữ raw label, canonical skill nullable khi
chưa giải quyết, source locator và trạng thái xác nhận. Ambiguous alias không
tự chọn. Priority mandatory/preferred được lưu rõ ở JD. Ràng buộc confirm/
unknown skill chi tiết phải chốt với extraction contract; không tự bỏ yêu cầu
không có trong KB.

Report chỉ dùng confirmed versions thuộc cùng profile. Phải dùng cùng corpus
cho canonical interpretation; nếu input pin corpus khác nhau thì yêu cầu
renormalize/reconfirm thành version mới, không re-map im lặng.

### 8.2 Repo/chunk — Phase 3–4

`repositories` thuộc profile; `repo_snapshots` pin commit đầy đủ, cùng owner,
trạng thái complete/partial và lỗi được redaction. Không fake commit từ pilot.

`source_documents` cho code có typed `repo_snapshot_id` cùng scope, relative
file path; locator dùng commit/file/start_line/end_line. CV/PDF locator giữ
source version và page/text span; không để line/page chỉ tồn tại trong UI.

`rag_chunks`: immutable text/locator theo source revision, chunk ordinal và
chunker version; source thuộc scope nào chunk thuộc scope đó.
`chunk_skills`: map sang `(corpus_version_id, skill_id)`, không coi similarity
là E-level. CV/JD chunks có thể chỉ dùng cho locator, không bắt buộc đưa vào
code_evidence index.

`index_entries`: index_version + chunk, embedding **vector(1024)** và dữ liệu
BM25 cần tái lập, UNIQUE `(index_version_id, chunk_id)`. Phải kiểm chunk/source
thuộc `index_sources` và cùng scope. Model/config thuộc index build; không
overwrite entry của build khác. Artifact BM25 ngoài SQL nếu có phải có
versioned storage key dưới đúng scope và nằm trong deletion manifest.

### 8.3 Analysis/evidence — Phase 5

`analyses` pin profile/scope, confirmed CV/JD, corpus và engine config version.
`analysis_repos` nối đúng repo snapshots, không nối repository “latest”.
Không có repo là trạng thái hợp lệ; partial không tự biến thành complete.

`analysis_indexes` giữ `(analysis_id, purpose, index_version_id)` và kiểm:
normalization/resources được đọc từ KB, code index phải đúng profile; mọi
index được dùng phải cùng corpus interpretation của analysis. Không bắt
report dùng resource index nếu lúc đó chưa truy xuất resource.
Các truy vấn không được tham chiếu code chunk của repo snapshot không có
trong `analysis_repos`, dù chunk vẫn cùng profile.

`gap_items` trỏ JD requirement cụ thể trong version đã chọn; E0–E3, trạng thái
abstention và facts hỗ trợ tách riêng. `gap_evidence` giữ source revision,
locator, optional chunk/index entry và claim/support type. E1 có thể trỏ CV
source trực tiếp, không cần dựng code chunk.

Coverage mandatory/preferred được tính từ requirement snapshot + evidence
rule đã chốt, không từ similarity; mẫu số 0 là N/A. Không thêm `competence_score`
chỉ vì có embedding hoặc learning progress.

### 8.4 Roadmap — Phase 6

`roadmaps` pin analysis/corpus, planner config và budget. Resource index nếu
được dùng ở bước này phải được pin trên roadmap; không dùng active mới ngầm.
`roadmap_modules` phân biệt scheduled/backlog, prerequisite và lượng giờ.
`module_resources` trỏ resource revision cùng corpus.
`module_progress` là current state theo module, không thay đổi E-level hoặc
report cũ; event history chỉ bổ sung khi có yêu cầu, không event-source toàn app.

### 8.5 Jobs và retry — Phase 1, mở rộng từng feature

- Cùng scope/kind/idempotency key + cùng request fingerprint trả lại job cũ.
  Cùng key nhưng payload/version khác phải conflict (API dự kiến 409).
- Worker claim bằng transaction ngắn, lock job `SKIP LOCKED`, tăng attempt,
  cấp lease token mới. Bước claim không giữ job lock rồi chờ scope lock.
- Publish kết quả khóa scope trước, kiểm scope active, job running,
  attempt/lease token còn đúng và chưa hết hạn, rồi khóa version cần publish.
  Writer khác phải theo cùng lock order. Không giữ transaction trong lúc
  parse/model/network.
- Lease hết hạn cho phép requeue; worker cũ dù hoàn tất muộn không được publish.
  Succeeded không retry lại cùng job; partial không auto success. Retry có
  kiểm soát giữ job identity/fingerprint, không tạo bản copy kết quả.
- Thao tác nặng ở các phase sau phải có target UNIQUE/natural key hoặc
  transaction gắn result và terminal job cùng lúc; idempotency trên jobs
  **một mình không đủ** chặn duplicate business rows.

**Claim, heartbeat và recovery.** Dùng giờ thực của PostgreSQL (`clock_timestamp()`
sau khi lấy khóa), không dùng đồng hồ worker hay timestamp đầu transaction.
Claim chỉ nhận queued đã đến `available_at`, còn lượt; kiểm lại predicate khi
update. Mỗi claim tăng count đúng một lần. Heartbeat là transaction riêng, chỉ
gia hạn running đúng token/attempt còn hạn; không tăng count. Mặc định đề xuất
lease 60 giây, heartbeat mỗi 15 giây bằng luồng độc lập với inference; đây là
tham số cần đo trên M1. Không gia hạn được trước deadline thì ngừng mọi ghi.
Reaper khóa từng job running hết hạn bằng SKIP LOCKED, kiểm lại sau khóa;
nếu còn lượt, clear lease và đặt queued với backoff `min(300, 5×2^(count−1))`
giây; nếu hết lượt, đặt failed/`attempts_exhausted` và finished_at. Lỗi I/O
tạm thời dùng cùng nhánh; input sai/quyền bị chặn kết thúc ngay. Không tự
retry partial/cancelled. Chạy lại sau terminal cần yêu cầu mới/key mới.

**Biên transaction.** Enqueue dưới scope lock, dùng unique key §5.15 làm
trọng tài; nếu insert conflict, đọc row thắng trong statement kế tiếp ở
READ COMMITTED rồi so fingerprint. Claim/heartbeat/reaper chỉ khóa job và
commit, không chờ scope. Mọi ghi kết quả khóa tất cả scope liên quan theo UUID
(kể cả KB khi kiểm nguồn KB), rồi job, corpus, index theo UUID trong từng
nhóm. Block nguồn lấy cùng scope lock; transaction ngắn kiểm lại availability
trước commit publish. Không để candidate cũ ghi đè build mới: publisher mang
expected active ID (có thể NULL), so lại dưới khóa, mismatch thì conflict.
Commit result, publication và succeeded cùng nhau; mất ACK thì đọc lại job.
Reader pin ID của tất cả index trong một snapshot; trước trả dữ liệu đã tính
lâu, kiểm lại quyền/scope trong statement mới. Quyền đọc được quyết định tại
lần kiểm cuối, không thể thu hồi byte đã trả cho client.

### 8.6 Xóa profile và worker fencing

1. Khóa scope, chuyển active → deleting và ghi deletion intent/job cùng
   transaction. Job delete là ngoại lệ duy nhất được tạo/chạy trong scope deleting.
2. Chặn job mới, mọi worker publication và read private content bình thường.
   Cancel/fence job đang chạy bằng token/state; worker không được tự tạo lại
   scope/profile đã bị xóa.
3. **Fence cả filesystem, không chỉ SQL.** Mọi thao tác tạo/append/rename
   private file hoặc cache trên đĩa phải qua storage gateway. Gateway mở
   transaction ngắn, khóa scope rồi job, kiểm scope active + đúng attempt/
   lease còn hạn; chỉ sau đó mở/ghi/đóng file và commit. Không giữ file handle
   để ghi tiếp sau khi thả lock. File lớn ghi theo phần bounded, re-check
   mỗi phần; không giữ lock trong model inference hoặc network download.
   Deletion chuyển deleting bằng cùng scope lock nên chờ phần ghi đã bắt
   đầu kết thúc; sau commit deleting, mọi phần ghi mới bị từ chối. Scope/
   job không còn tồn tại cũng là từ chối, không upsert lại owner.
4. Dọn file/staging dưới prefix server-owned, SQL private, private vector/index
   artifacts và cache có scope key. Bao gồm file chưa kịp đăng ký source vì job
   lỗi; không chỉ enumerate các row đã thành công.
5. Xóa SQL theo graph FK đã kiểm. Không xóa KB/corpus/model cache dùng chung
   chỉ vì một profile bị xóa. Không dedup private file xuyên profile.
6. Chỉ xóa scope và deletion job ở bước cuối; nếu dọn file lỗi, giữ scope
   deleting + trạng thái retry để không báo đã xóa xong.

Worker được yêu cầu hủy công việc sớm, nhưng **lease hết hạn không chứng minh
process đã dừng**. Ngay cả worker trả kết quả muộn cũng không được ghi vào
storage sau fence. Private processor/plugin nào tự tạo scratch file ngoài
gateway không đáp ứng contract này: phải bọc/cấu hình lại hoặc không được
dùng trước khi có private ingestion. DB transaction không rollback file,
nên phần ghi bị ngắt/crash có thể để file dở dưới prefix; cleanup phải dọn
được chúng. Đây là guardrail bắt buộc khi triển khai storage ở Phase 2–3,
không phải lời hứa đã được CHECK/FK của Phase 1 bảo vệ.

SQL cascade không xóa file/cache. Log không được chứa raw CV/code/secret;
thiết kế không giả định đã có backup hoặc retention policy. Nếu sau này thêm
backup/log private, D7 phải giải quyết trước khi tuyên bố deletion đầy đủ.
Polling/ack cuối khi deletion job cũng bị xóa cần chốt trong API Phase 8;
chưa mặc định giữ tombstone chứa PII hoặc coi mọi 404 là deletion thành công.

**Ngoại lệ immutability.** Role ứng dụng không được disable trigger hoặc
TRUNCATE. Guard từ chối INSERT/UPDATE/DELETE con sau seal, kể cả đổi FK
từ parent đã seal sang bản draft (kiểm cả OLD/NEW); không cho sửa identity
hay đưa state lùi về building. Hard delete chỉ qua routine cleanup giới hạn
owner: khóa scope deleting và xác thực lease của chính deletion job; cho
DELETE private children theo FK, không cho UPDATE nội dung hay xóa KB.
Deletion job là ngoại lệ duy nhất được claim/recover trong scope deleting;
nó chỉ được unlink, không được tạo private content. Nếu hết lượt, giữ scope
deleting, operator khởi tạo deletion job mới để dọn tiếp; file đã mất là
thành công idempotent. Kiểm prefix rỗng trước transaction xóa owner cuối.
Khi có private storage, gateway còn phải giữ OS file lock chung với cleanup
suốt thao tác I/O: DB disconnect có thể giải phóng row lock trước khi syscall
ghi kết thúc. Lấy file lock theo scope **trước** DB lock ở cả hai đường;
lockfile ngoài prefix private, không unlink/recreate inode khi còn contender.
Giới hạn single-host/local filesystem; mọi writer phải dùng gateway.

### 8.7 Identity ESCO/O*NET và normalization đa ngôn ngữ

Định danh ngoài là `(namespace, entity_type, external_id)`: URI concept
ESCO hoặc element ID O*NET thuộc đúng loại; occupation code không phải skill
ID. Giữ ID nguyên dạng theo upstream, không casefold như label. Release và
checksum thuộc source revision, không nằm trong canonical key. MVP import
manifest đã rà soát, ghi assertion vào `skill_sources.locators` (§5.8):
namespace/type/id, vị trí record, quyết định mapping và revision manifest.
Mặc định một identity riêng cho mỗi concept; chỉ dùng chung `skill_id` nếu
có quyết định exact có căn cứ. Gần nghĩa, trùng tên hay bản dịch chỉ là ứng
viên, không tự merge. Validator trước seal lập map theo bộ ba trên trong
toàn corpus, từ chối một external identity trỏ hai skill; không cần bảng 34.
Đổi label cùng ID giữ identity; split/merge/deprecation tạo mapping release
mới, ghi locator tiền nhiệm và quyết định, không retarget report cũ. Pilot
dùng namespace local riêng; fixture không chứng minh license hay coverage.

Giữ raw label/locator và tag BCP 47 chuẩn hóa casing; thiếu tag dùng `und`.
Version thuật toán và Unicode data được pin trong manifest corpus, index
phải khớp. Áp dụng cùng pipeline §5.9 cho ingest/query, giữ dấu, ký hiệu
(`C++`, `C#`) và biên từ. Thử theo tầng exact tag → ngôn ngữ gốc → `und`;
ở tầng đầu có kết quả, trả mọi skill DISTINCT còn eligible. Không tự dịch
hoặc chọn một skill khi mơ hồ. Đổi pipeline phải tạo release và rebuild,
không UPDATE alias cũ. Đánh đổi: giảm recall của truy vấn không dấu nhưng
không nhập hai concept chỉ vì mất dấu.

### 8.8 BM25: một artifact cho một hybrid build

Phase 4 lưu postings trong **một file SQLite local bất biến** theo
scope/purpose/build UUID, không thêm service/bảng PostgreSQL. File chứa
document key ổn định và độ dài từng document, postings `(term, doc, tf)`,
df, N và avgdl; config pin tokenizer/ngôn ngữ, stopwords, k1/b, công thức
IDF, format revision và thứ tự phá hòa theo document key. Vector và lexical
phải có cùng tập document key eligible tại build; validator so hai chiều với
membership/entries, không chỉ so count. Metadata index không có artifact.
Manifest trong `validation_summary` gồm relative key, byte length, checksum,
format và digest tập key có thứ tự. Query pin một index ID cho cả hai nhánh,
lọc quyền hiện tại trước trả kết quả. Artifact thiếu/hỏng: báo build unavailable,
không âm thầm dùng file “latest” hoặc gọi kết quả vector-only là hybrid.

Ghi staging theo attempt, hoàn tất/đóng SQLite không còn WAL phụ, fsync file,
cài vào tên bất biến không overwrite trên cùng filesystem, fsync thư mục,
rồi mới seal và publish trong SQL. Kiểm token trước cài qua gateway; không
ghi đè artifact của attempt khác. Crash trước commit có thể để orphan nhưng
không tạo pointer active hỏng; cleanup dưới cùng khóa, chỉ thu file không có
build/job còn sở hữu. Retired có report pin phải giữ artifact (trừ xóa owner).
Đổi tokenizer, model, corpus, membership hay format đều cần build ID mới.
Chi phí là rebuild toàn bộ; phù hợp corpus local hơn incremental postings.

### 8.9 Migration và ranh giới 12 tuần

**MVP:** Alembic một head; foundation theo FK: scopes/profiles/sources →
corpus và taxonomy → index/membership → jobs, sau đó guards và partial unique
trước mở writer. 18 bảng còn lại thêm theo phase sở hữu, không tạo rỗng ở
Phase 1. Kiểm phiên bản PostgreSQL/pgvector trước upgrade. Với DB đã có dữ
liệu: dừng claim, drain/fence worker, backup nhất quán DB và artifact dưới
cùng cửa sổ ngừng ghi; expand nullable → backfill theo PK theo batch có thể
chạy lại → validate orphan, scope/version, duplicate và checksum → enforce
FK/NOT NULL → chuyển reader/writer. Không suy provenance thiếu; dừng upgrade
và liệt kê record cần xử lý. Chỉ contract sau khi kiểm restore và hết cửa sổ
rollback. Migration schema không tái tạo lịch sử model/index: build mới theo
§8.8. Nếu lỗi trước commit thì rollback transaction; sau thay đổi mất dữ liệu
restore cặp backup đã kiểm, không dựa vào downgrade giả. Restore private
backup cần chính sách D7 trước dùng thật, không làm sống lại scope đã xóa.

**Advanced** (chỉ khi có số đo hoặc thời gian): candidate mapping bán tự
động có người duyệt, tokenizer Việt chuyên biệt so với baseline, backfill
online và index concurrently cho bảng lớn. **Future Enhancement:** worker
đa host/object storage với fencing riêng, incremental BM25 và registry
crosswalk nhiều taxonomy. Không kỹ thuật nào ở hai nhóm này là điều kiện để
chứng minh atomic publish, recovery hay kiểm soát provenance trong MVP.

## 9. Kế hoạch kiểm chứng cần có khi triển khai

Chạy integration trên PostgreSQL 17/pgvector thật, hai connection độc lập,
worker subprocess và filesystem local tạm. Dùng barrier tại điểm chỉ định,
không dựa vào sleep để tạo race; ép deadline trong fixture. Mỗi ca kiểm cả
row, artifact và kết quả đọc qua service sau khi mở connection mới.

| Ca | Interleaving / lỗi chủ động | Điều kiện đạt |
|---|---|---|
| Enqueue/publish | Hai client cùng key; hai candidate cùng expected active; inject lỗi sau retire | Một job hoặc conflict fingerprint; chỉ một publisher thắng; rollback giữ nguyên active cũ |
| Seal/revoke | Writer thêm alias trong lúc seal; block nguồn giữa validation và publication | Alias được validate hoặc writer bị từ chối, không lọt row muộn; publish sau block bị từ chối |
| Lease | Dừng worker A trước publish; reaper và heartbeat tranh job; B reclaim; A quay lại | Chỉ token còn hiệu lực ghi được; heartbeat không hồi sinh lease hết hạn; hết lượt có finished_at, không claim lại |
| Filesystem/delete | Ngắt kết nối DB giữa phần ghi, đồng thời delete; kill cleanup sau unlink rồi retry | Cleanup chờ file lock; không tái sinh file; retry hoàn tất dù file thiếu, KB và scope khác nguyên vẹn |
| Hybrid | Kill sau cài artifact trước SQL commit; đổi file/tráo postings với build khác | Active cũ đọc được; orphan có thể dọn; checksum/key mismatch không phục vụ hybrid |
| Taxonomy | Hai release đổi label, mapping xung đột; alias NFC/NFD, Việt khác dấu, C/C++ | Lịch sử pin đúng label; conflict chặn seal; biến thể Unicode tương đương cùng lookup, dấu và ký hiệu còn phân biệt |
| Migration | Upgrade DB trắng và fixture revision trước có report pin; ngắt backfill rồi resume; restore sang DB khác | Cùng head/constraints, không nhân row, report giữ ID/locator và artifact checksum; dữ liệu sai bị chặn trước cutover |

**Chưa chạy các test ở bảng này; đây là acceptance matrix cho schema, không
phải implementation plan của task SQLAlchemy/Alembic.**

| Nhóm | Ca kiểm chứng bắt buộc |
|---|---|
| Baseline | Upgrade trên DB sạch có vector extension, đúng constraint/index; downgrade riêng trong DB test không dữ liệu người dùng |
| Scope | Hai profile: child FK/private source/index/job sai scope bị từ chối; không tạo profile trên scope KB |
| Corpus | Cross-corpus alias/resource relation bị từ chối; cùng alias cho hai skill được lưu để xử lý ambiguity; cùng alias/cạnh có hai nguồn giữ đủ hai assertion |
| Provenance | Skill hợp nhất giữ hai nguồn; source không thuộc corpus bị từ chối; hash/locator thiếu làm validation fail |
| Rights | Link-only không lưu page text; một nguồn của merged definition bị blocked làm definition unavailable; nguồn assertion thay thế cho cùng cạnh được giữ; prerequisite mất mọi căn cứ không bị coi như không tồn tại |
| Immutability | Sửa child sau seal và insert song song lúc seal không thành công |
| Graph | Self-loop bị CHECK; cycle nhiều cạnh làm corpus validation fail, active KB cũ giữ nguyên |
| Index | Metadata KB index thiếu một corpus source không seal được; hai publisher đồng thời chỉ có một active; lỗi giữa retire/activate rollback về active cũ |
| Representation | Metadata index không được trả như hybrid-ready; hybrid thiếu vector/model/config bị từ chối |
| Retry | Cùng key khác request conflict; cùng key cùng request cùng job; worker lease cũ không publish |
| Delete | Worker giữ phần ghi trước fence phải hoàn tất trước deleting; phần ghi/rename/cache muộn sau fence hoặc sau khi scope bị xóa bị từ chối; KB vẫn còn; cleanup lỗi không trả success |
| Lịch sử | Thay active index/corpus không đổi version mà report/roadmap đã pin |
| Pilot | Load knowledge.json với 4 skill/2 resource/2 prerequisite; duration NULL; CV/code pilot không vào shared KB |

Trước triển khai phải có review DDL cụ thể của composite FK/cascade và test
transaction bằng PostgreSQL thật, không chỉ SQLite hoặc mocks.

## 10. Truy vết yêu cầu

| Requirement | Thiết kế đáp ứng |
|---|---|
| REQ-01–02 | Versioned CV/JD guardrails; skill identity/version/alias ambiguity |
| REQ-03 | Repo snapshot, typed source relation, scope/commit locators |
| REQ-04 | source_documents, corpus_sources, skill_sources, resource metadata/rights |
| REQ-05–06 | index_sources, index_entries, 1024 vector, scope/version/representation |
| REQ-07–08 | gap_item/evidence logical contract; không suy competence; citation/source access |
| REQ-09–10 | Version-pinned roadmap, resource duration NULL, progress tách E-level |
| REQ-11 | Jobs, idempotency, fencing, atomic publication, failure giữ index |
| REQ-12–14 | Per-profile scope, no secrets, deletion lifecycle/shared KB boundary |
| REQ-15 | Cơ sở lịch sử/input/job cho UI; không tuyên bố UI đã triển khai |
| REQ-16–17 | Version/config fingerprints và acceptance matrix; tận dụng nền local Phase 0 |

## 11. Những gì chưa chốt và giới hạn duyệt

- **D1:** dùng brief làm nguồn vì SADD trống; chủ dự án là người duyệt bản này.
  Đây không thay thế SADD đầy đủ nếu được bổ sung sau.
- **Cần duyệt trong bản này:** profile là đơn vị private của local app;
  33 bảng logic/15 bảng nền; quan hệ version/provenance; metadata index Phase 1;
  composite FK/trigger và lifecycle đề xuất. Chưa phải duyệt code triển khai.
- **D4:** nguồn ESCO/O*NET, license dự án/PyMuPDF và điều kiện ingest nội dung
  thực vẫn mở. Pilot local_synthetic không được dùng để “duyệt hộ” corpus thật.
- **D5:** extraction/confirm policy cho skill unknown, precise evidence rubric,
  input limits, duration estimates, graph infeasible và roadmap scheduling
  được chốt ở feature tương ứng, không tự điền bằng default schema.
- **D6:** Must/Should và benchmark protocol vẫn mở; chưa có kết quả sản phẩm.
- **D7:** final deletion API, private log/temp/backup policy trước Phase 8;
  khi triển khai bất kỳ private storage nào phải xác định owner/prefix từ đầu.
- **D9:** API chi tiết, phiên bản SQLAlchemy/Alembic và migration sequencing
  thuộc task sau. Không tự triển khai chúng khi người dùng chỉ duyệt schema.

## 12. Tình trạng rà soát

- Đã đối chiếu brief, requirements, backend và pilot hiện tại.
- Chưa có ORM, DDL, migration hoặc thay đổi database trong task thiết kế.
- Review độc lập: đã nhận 4 câu hỏi về membership, blocked merged sources,
  filesystem fencing và provenance nhiều nguồn. Bản draft đã bổ sung tại
  §5.9–5.10, §5.14, §7.2.1 và §8.6; chưa phải bằng chứng kiểm thử runtime.
- Lượt kiểm tra lại độc lập **của draft trước khi bổ sung §8.7–8.9 và các
  quy tắc recovery** kết luận không còn câu hỏi quan trọng cần giải
  quyết trước khi lập kế hoạch; đây là review tài liệu, không phải review
  hoặc test DDL/ORM đã chạy.
- Chủ dự án đã duyệt thiết kế ngày 2026-12-26. Việc duyệt kế hoạch và triển khai là các bước riêng.
