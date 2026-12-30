# Thiết kế UI S02 CV Setup và S03 JD Setup

**Status:** Draft — đã qua builder check; chờ chủ dự án duyệt trước khi lập implementation plan.

## Mục tiêu

Kết nối hai màn S02 CV Setup và S03 JD Setup với input API và lifecycle
backend đã có, để chủ hồ sơ nhập CV/JD, xem/chỉnh kết quả trích xuất, lưu
draft và xác nhận snapshot. Nội dung riêng tư tiếp tục được xử lý local-first;
confirm chỉ xác nhận input record, không xác minh kỹ năng hay năng lực.

## Hiện trạng và căn cứ

- Frontend React/TypeScript/Vite/React Router hiện chỉ có trang placeholder;
  chưa có component hoặc route S02/S03.
- Backend đã có API tạo hồ sơ và nhập nguồn (manual CV/JD, CV PDF), cùng
  extractor, normalization, JD priority và service persisted draft/confirm.
  Các service lifecycle chưa có HTTP endpoints.
- `GET /api/v1/profiles` hiện trả 404; UI cần cách chọn hồ sơ đã có hoặc tạo
  hồ sơ local mới.
- Extractor hiện nhận candidate labels từ caller và giới hạn 256 nhãn trong
  một lần matcher. User đã chọn lấy catalog từ pinned corpus và đồng ý hỗ trợ
  toàn catalog, không truncate.
- Tài liệu SADD mô tả S02 upload/manual, chỉnh skill và confirm; S03 chỉnh
  requirement/priority và confirm. Không có mockup/wireframe chi tiết trong
  repository.

## Các phương án

1. **Vertical slice đầy đủ — được chọn.** Bổ sung API cho profile list và
   input-version lifecycle; server lấy candidate labels từ exact active
   published skill-normalization index/corpus, tự chạy pipeline rồi lưu draft.
   S02/S03 gọi API để nhập, review, chỉnh sửa, lưu và confirm. Giữ cùng source
   pin và không tin candidate/canonical IDs do client tự đề xuất.
2. **Chỉ nối source input.** UI upload/dán và lưu `SourceDocument`, chưa chạy
   extraction/review/confirm. Ít backend hơn nhưng không đáp ứng mục tiêu của
   S02/S03; không chọn.
3. **Client tự gửi candidate labels/normalization.** UI có thể dựng danh sách
   riêng nhưng làm yếu provenance và cho client kiểm soát extraction proposal;
   không chọn.

## Quyết định đã xác nhận

- Dùng approach 1.
- Candidate catalog phải lấy từ pinned corpus, không cấu hình rời.
- Corpus có hơn 256 nhãn phải được hỗ trợ đầy đủ qua xử lý nội bộ theo batch;
  không truncate catalog và không yêu cầu người dùng chọn role để né giới hạn.

## UX và hành vi

### Khung và profile

- Route `/cv-setup` là S02; `/jd-setup` là S03. Home có link rõ ràng tới cả hai.
- Trên mỗi màn, người dùng chọn hồ sơ trong danh sách local hoặc tạo hồ sơ mới
  bằng tên. API list chỉ trả ID, display name và timestamp; không trả dữ liệu CV/JD.
- Không cần login/cloud account. Profile ID có thể lưu trong local browser state
  để giữ lựa chọn gần nhất; đây không phải credential. Người dùng vẫn có thể đổi
  hồ sơ tường minh.

### S02 — CV Setup

1. Chọn/tạo profile.
2. Chọn nhập văn bản CV hoặc upload PDF; nhập title và rights basis theo input API.
3. Tạo source, sau đó gọi draft API. UI phân biệt lỗi lưu source với lỗi tạo
   draft để có thể retry pipeline trên source ID đã lưu, không tạo source trùng.
4. Review từng item: label, exact source excerpt, page/manual locator, polarity,
   canonical candidate options và trạng thái mapping. User có thể sửa label/
   polarity, chọn candidate, đánh dấu unresolved, thêm item từ span nguồn exact,
   hoặc xóa false positive.
5. Lưu draft sau mỗi chỉnh sửa qua optimistic `edit_version`; confirm bị khóa
   khi còn `pending` mapping.

### S03 — JD Setup

1. Chọn/tạo profile; nhập JD text, title, rights basis và source URL tùy chọn
   (chỉ lưu provenance, không fetch).
2. Tạo source rồi gọi draft API như S02.
3. Review requirement với label, exact source excerpt, priority
   (`mandatory`/`preferred`/`uncertain`), bounded reason và canonical candidates.
   CV polarity controls không hiện trên S03; JD priority controls không hiện S02.
4. Add/delete/edit/save/confirm tuân cùng lifecycle và optimistic version rules
   như S02.

### Trạng thái cần hiển thị

- Loading cho profile/source/extraction/save/confirm; submit bị khóa khi request
  đang chạy để tránh duplicate source/version.
- Empty profile list có CTA tạo profile.
- `no_mentions` hiển thị trạng thái không tìm thấy mention và cho phép thêm item
  dựa trên source span; empty snapshot confirm vẫn theo backend contract.
- `no_readable_text` của PDF nêu rõ không có text để trích xuất/OCR chưa hỗ trợ;
  confirm bị khóa nếu chưa có item hợp lệ.
- Pending mapping, extraction unavailable, thiếu published index/corpus và lỗi
  stale edit được hiển thị bằng nội dung có thể hành động; conflict reloads
  version hiện hành, không ghi đè draft mới.
- Sau confirm, màn chỉ đọc snapshot và có action “Tạo draft mới từ bản này”.
- Form giữ lại nội dung người dùng nhập khi lỗi validation/network phù hợp,
  nhưng không đưa text vào logs.

### Visual direction

Đề xuất giao diện tool chuyên nghiệp, sáng, tối giản và content-first; dùng
typography/spacing hiện có làm điểm bắt đầu, không thêm UI dependency. Hai
màn giữ cùng cấu trúc form → review list → primary action, responsive từ
375px lên desktop. Dùng token CSS nhất quán, contrast rõ, keyboard focus, label
cho form và không chỉ dùng màu để thể hiện pending/confirmed/error.

```text
SkillProof AI                 [Hồ sơ ▼]  S02 CV Setup | S03 JD Setup

CV Setup
[ Upload CV PDF ] [ Dán văn bản CV ]
[ Tên tài liệu                 ]
[ Nội dung / file              ] [Rights basis]

Kết quả rà soát (draft v2)                       3 mục
┌ Python     “...Python...”   trang 1   [Affirmed ▼] [Chọn canonical ▼] [Xóa]
└ ...
[+ Thêm mục từ đoạn nguồn]

[Lưu draft]                     [Xác nhận snapshot]
```

S03 thay CV entry bằng JD text và mỗi item có priority badge/control cùng reason;
thông tin source excerpt/locator luôn ở gần item để người dùng rà soát provenance.

## HTTP/API boundary đề xuất

Base path `/api/v1/profiles`. Error response không chứa source body, đường dẫn
local hoặc SQL.

- `GET /profiles` — list active profiles.
- Existing `POST /profiles`, `POST /{profile_id}/documents/manual`, and
  `POST /{profile_id}/documents/cv-pdf` remain the source/profile entry points.
- `POST /{profile_id}/input-versions/{kind}/drafts` — body contains only
  `source_document_id`; `kind` is `cv | jd`. Server validates source kind and
  ownership, resolves the unique active published metadata index once, derives
  its corpus label catalog, executes extract → normalize → priority (JD only),
  and persists the resulting draft. The exact index/corpus and catalog revision
  are pinned into the version. No “latest” substitution after that resolution.
- `GET /{profile_id}/input-versions/{kind}/{version_id}` — detail DTO with child
  source snippets/locators and candidate IDs plus safe display labels for those
  IDs, looked up only in that version's pinned corpus.
- `PATCH /{profile_id}/input-versions/{kind}/{version_id}/items/{item_id}` —
  `expected_edit_version` plus only editable fields. Does not permit client
  changes to source pin, candidate snapshot or origin.
- `POST /{profile_id}/input-versions/{kind}/{version_id}/items` — exact source
  span and editable label/polarity/priority inputs. Server validates span and
  computes canonical candidates from the version's pinned corpus/index; client
  cannot supply candidate IDs as authority.
- `DELETE /{profile_id}/input-versions/{kind}/{version_id}/items/{item_id}` —
  requires expected version.
- `POST /{profile_id}/input-versions/{kind}/{version_id}/confirm` — requires
  expected version; returns immutable snapshot.
- `POST /{profile_id}/input-versions/{kind}/{version_id}/next-draft` — clone
  confirmed snapshot into a new draft.

Each HTTP handler starts its transaction before performing any query and
executes a lifecycle mutation atomically in that transaction. Source creation
remains the existing separate request/transaction; if draft creation later
fails, preserve that source and allow retry by source ID. Map stale edit/state to
409, inaccessible profile/source/version to indistinguishable 404, invalid
fields/span to 422, unavailable pinned catalog to a stable safe 409/503 class.
Keep exception bodies free of SQL or private excerpts. No API takes arbitrary
`MentionResult`, `NormalizationBatch`, `PriorityBatch`, candidate labels or
canonical candidate IDs from the browser.

## Candidate catalog and bounded extraction

- Resolve the one active published `skill_normalization` metadata index and
  validate it using existing eligibility rules. Read the entire catalog from
  the exact pinned corpus: preferred labels and alias texts, deduplicated by
  the matcher's NFC/casefold identity while preserving deterministic original
  labels.
- Keep candidate-to-skill ambiguity: one alias may resolve to multiple skill
  IDs. UI receives candidate display labels, not evidence provenance or raw
  taxonomy source records.
- Process catalogs larger than the matcher's per-call 256 label bound in
  deterministic bounded batches against already-read source text. Merge
  overlapping/duplicate raw spans across batches with the existing matcher
  longest-span/non-overlap semantics, then derive polarity once from the final
  span set. Do not read a PDF repeatedly for each batch or drop a label silently.
- The current 256-mention limit is separate from the candidate-label limit.
  If the final merged mention set has more than 256 items, reject draft creation
  with a safe actionable 422 response; never persist only the first 256. The
  source is already saved as a separate request, so UI can explain that no draft
  was created and the owner can submit a revised/shorter source.
- Bound the server catalog at 4096 distinct normalized labels and each label
  at 512 Unicode code points. These bounds cover the current Phase 1 manifest
  (2,001 lookup keys) while keeping matching bounded; a corpus exceeding either
  bound is reported as unavailable rather than silently filtered/truncated.
- Candidate version is a deterministic corpus pin (for example
  `corpus:<corpus_version_id>`), with exact `index_id` and `corpus_version_id`
  stored on the draft. If no eligible active index/corpus is available, do not
  pick another source or manufacture a fallback catalog; return a safe
  not-ready response.

## Technical approach

- Frontend: existing React, TypeScript, Vite and React Router; native Fetch API,
  typed API client and feature-local components/hooks. No new runtime dependency.
- Vite dev server proxies `/api` to local FastAPI; deployed/same-origin mode
  uses the same relative URLs.
- Backend: small API router/Pydantic schemas map safe HTTP requests to existing
  profile, document-input, extractor, normalization, priority and input-version
  services. Keep business logic out of handlers.
- API response uses version DTO and adds safe candidate display labels from
  pinned corpus. API writes use transaction boundaries; each mutation returns
  authoritative current version for UI state.
- No auth redesign, cloud, worker/job orchestration, OCR, public KB writes,
  benchmark claim, report calculation or GitHub flow in this task.

## Privacy and safety

- CV/JD input remains local. Do not fetch JD `source_url`.
- All source/version/item queries are scoped to the selected active profile;
  responses from another profile are not distinguishable from missing rows.
- The browser may hold a version's source excerpts to render the review screen,
  but no analytics or logs capture those values. Do not persist source text in
  localStorage; only selected profile ID may be cached.
- Confirm does not promote CV polarity, unknown mappings or uncertain JD
  priority. Pending mappings block confirmation; user can explicitly resolve
  or leave unresolved.
- UI cannot change source bytes, source revision/hash, pinned corpus/index,
  candidate snapshot or `origin`.

## Out of scope

- S01 dashboard redesign, S04+ screens, analyses/reports, repo processing,
  evidence coverage, learning roadmap, deletion UI, LLM and OCR.
- New taxonomy ingestion/import or new cross-source skill mapping. Only the
  corpus already present and eligible in the local DB is usable.
- Dynamic catalog configuration or user-defined extraction dictionary.
- Benchmarking extraction quality on development/held-out data; roadmap keeps
  that as its separate item.

## Acceptance criteria

- User can create/select an active profile and reach S02/S03 routes.
- S02 can submit manual CV or CV PDF; S03 can submit manual JD with optional
  source URL; source URL is not fetched.
- Each screen creates a persisted draft from server-generated extraction and
  pinned metadata catalog, then reads the authoritative draft.
- Full catalogs above 256 labels are processed without truncation; tests cover
  duplicate/overlapping matches across batch boundaries and stable polarity.
- Review UI shows source text/locator and safe candidate labels; edits, adds,
  deletes and saves use optimistic version checks. Added item candidates are
  generated server-side from exact source text and pinned corpus/index.
- Pending mappings block confirm; users can select a saved candidate or mark
  unresolved. JD priority and CV polarity stay distinct.
- Confirm is idempotent; confirmed screen is read-only and can create a next
  draft without changing the previous snapshot.
- Loading, empty, validation, unavailable-catalog, stale-conflict and server
  error states are explicit and accessible. User-provided input remains on
  recoverable request errors.
- API and UI tests cover profile isolation, source-kind mismatch, malformed
  inputs, request failures, loading and retry behavior. No private content is
  committed to fixtures/logs.

## Remaining implementation decisions

- Final endpoint response models and HTTP status mapping should follow existing
  safe error conventions and the lifecycle service API.
- Use stable normalized-label ordering; for the same source start choose the
  longest span across all batches, then deterministic lexical label tie-break.
  Apply non-overlap selection and polarity once globally; add tests before
  implementation.
- Decide the exact component split and visual CSS tokens while preserving the
  shared S02/S03 interaction pattern and no new dependency.
