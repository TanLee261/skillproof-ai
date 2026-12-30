# Data — synthetic pilot and local taxonomy archives

Bộ pilot nhỏ phục vụ phát triển local, không phải corpus thật hoặc golden
dataset để báo metric. Không chạy ingestion/pipeline vì các phase đó chưa
triển khai.

## Dữ liệu taxonomy đã thu thập

[Manifest nguồn ESCO và O*NET](manifests/taxonomy-sources.json) ghi phiên bản,
URL chính thức, checksum SHA-256, quy mô và điều kiện sử dụng. Hai ZIP gốc ở
`data/raw/esco/` và `data/raw/onet/` được `.gitignore` loại khỏi Git; manifest
không chứa email hoặc link tải cá nhân. ESCO v1.2.1 (CSV tiếng Anh) do chủ dự
án tải từ [cổng ESCO](https://esco.ec.europa.eu/en/use-esco/download). Theo
[FAQ của ESCO](https://esco.ec.europa.eu/en/about-esco/faq), khi tích hợp cần ghi
nhận ESCO của European Commission và chỉ rõ mọi bản sửa đổi. O*NET 31.1
(December 2026, CSV) từ [O*NET Resource Center](https://www.onetcenter.org/database.html);
[giấy phép database](https://www.onetcenter.org/license_db.html) là CC BY 4.0,
yêu cầu ghi nguồn USDOL/ETA, link giấy phép và nêu thay đổi.

Hai ZIP này là **bản gốc**; tập lựa chọn Phase 1 được mô tả riêng dưới đây.
Chưa tạo bản dịch Việt, crosswalk ESCO↔O*NET, corpus version từ dữ liệu thật
hoặc nạp database.
Không nhầm mã nghề O*NET-SOC với element ID kỹ năng.
Quyền sử dụng của các tài liệu ngoài hai kho dữ liệu không suy ra từ manifest.
Pilot dưới đây vẫn là dữ liệu tự tạo, không được ghi đè bằng taxonomy thật.

### Tập taxonomy Phase 1 (local, chưa nạp DB)

[Tiêu chí và 11 URI nghề ESCO](manifests/phase1-selection.json) xác định nhóm
vai trò do dự án chọn: 2 AI/LLM, 5 Backend, 4 Data. Các nhóm này là **11 nghề
ESCO cụ thể**, không phải 11 nhóm ISCO chính thức (chỉ có 4 mã ISCO bốn chữ số).
Chọn mọi URI kỹ năng liên kết trực tiếp `essential`/`optional` với các nghề
trên; bổ sung O*NET theo 4 mã SOC và 19 Element ID kỹ năng được pin trong tiêu
chí. Không gộp kỹ năng chỉ vì trùng tên hoặc gán ID nghề thành ID kỹ năng.

Chạy lại offline từ root project (bản gốc → review r2 → bổ sung local r3 → chuẩn hóa r4):

```sh
backend/.venv/bin/python -m scripts.curate_phase1_taxonomy
backend/.venv/bin/python -m scripts.apply_taxonomy_review
backend/.venv/bin/python -m scripts.extend_llm_taxonomy
backend/.venv/bin/python -m scripts.normalize_phase1_taxonomy
```

Revision hiện tại nằm ở `data/processed/phase1-taxonomy-r4.json` (Git bỏ qua);
kiểm checksum và trạng thái tại [manifest r4](manifests/phase1-taxonomy-r4.json).
Bản r3 và [manifest r3](manifests/phase1-taxonomy-r3.json) giữ nguyên để truy vết.
Bản r2 và [manifest r2](manifests/phase1-taxonomy-r2.json) giữ nguyên để truy vết.
Bản gốc `data/processed/phase1-taxonomy.json` và
[manifest gốc](manifests/phase1-taxonomy.json) được giữ để truy vết. Hiện có
**387 URI kỹ năng ESCO**, **19 Element ID kỹ năng O*NET** và **11 ID kỹ năng
SkillProof AI**, 11 nhóm vai trò và 4 mã ISCO chính
thức. Mỗi record giữ nguồn, release, ID gốc và số thứ tự bản ghi trong CSV.
Bốn quyết định nghề đã được chủ dự án duyệt tại
[review manifest](manifests/phase1-review-approved.json), kèm câu xác nhận,
ngày, hash báo cáo/bản gốc và locator bằng chứng. `approval_status=approved`
không biến quan hệ chưa chắc chắn thành exact.
SQL có hai dòng cùng URI chỉ khác timestamp: `accepted_duplicate`, giữ cả
locator và raw records; dùng timestamp mới hơn, nhãn không đổi.
`digital data processing` giữ rỗng cả `skill_type`/`reuse_level` với
`classification_status=pending_upstream`; cách xử lý đã duyệt nhưng upstream
chưa bổ sung metadata.
Theo [data dictionary O*NET](https://www.onetcenter.org/dictionary/31.1/csv/essential_skills.html),
đã loại 2 dòng đánh giá `Not Relevant=Y` và 8 dòng `Recommend Suppress=Y`
khỏi liên kết nghề–kỹ năng. Element ID vẫn được giữ nếu còn liên kết hợp lệ.

Xem [báo cáo rà soát nghề, anomaly và coverage LLM](../docs/phase1-taxonomy-review.md):
3 cặp được xác nhận tương đồng nghề (`close`), cặp Data Scientist ghi `related`,
còn chưa chắc chắn ở mức `close` và bị từ chối `exact`. Không có mapping `exact`
được xác nhận. Báo cáo gốc là lịch sử trước phê duyệt; r2 áp dụng quyết định
đã duyệt, không phải crosswalk chính thức và không chuyển skill links giữa nghề.
Coverage LLM chuyên biệt chưa đủ; số kỹ năng canonical liên nguồn **chưa biết**.
[Review cuối nhóm 1–11](../docs/llm-taxonomy-final-review.md) ghi từng phần giao
và ranh giới; [catalog local](manifests/skillproof-ai-llm-v1.json) chứa định nghĩa
tiếng Việt do dự án viết, citation/version/hash và phê duyệt phạm vi.
Identity local là `urn:skillproof-ai:skill:<slug>` trong namespace `skillproof-ai`,
không phải ID ESCO/O*NET; không tạo prerequisite hoặc chuyển liên kết nghề.
Nhóm 12–16 trong [đề xuất LLM](../docs/llm-skill-proposals.md) vẫn `proposed`.
Việc thêm taxonomy không mở rộng tính năng MVP. Chưa dịch taxonomy nguồn hay nhập DB. Nếu không
có ZIP local đúng checksum, script từ chối tạo bản dẫn xuất thay vì tự tải
nguồn thay thế.

### Chuẩn hóa và loại trùng r4

[Báo cáo r4](../docs/phase1-taxonomy-normalization.md) và
[policy](manifests/phase1-normalization-policy.json) mô tả chuẩn hóa NFKC →
casefold → gộp whitespace, pin Unicode 15.1.0. Giữ nguyên identity/record r3;
2.032 lần xuất hiện nhãn thành 2.019 alias binding, gộp 13 lần lặp nhưng giữ
raw variant và locator. Có 2.001 khóa lookup, trong đó 18 khóa có nhiều ứng
viên: giữ tất cả, không tự merge. Đây là chuẩn hóa cấu trúc và lookup,
không phải tuyên bố đã hoàn tất equivalence/canonicalization liên nguồn.
Runtime có Unicode khác policy phải tạo revision mới nếu đổi pipeline.

| File | Nội dung |
|---|---|
| `pilot/cv_vi.txt` | 1 CV tiếng Việt giả lập, không thông tin cá nhân |
| `pilot/jd_en.txt` | 1 JD tiếng Anh tự soạn, mandatory/preferred tách rõ |
| `pilot/repository_snippet.py.txt` | Code text tự tạo cho static analysis, không thực thi |
| `pilot/knowledge.json` | 4 skill, alias Việt/Anh, 2 prerequisite và 2 link tài liệu chính thức |
| `pilot/case.json` | Liên kết input, scope/version, review hints và giới hạn |

## Nguồn và quyền sử dụng

### Nhập CV/JD qua API cục bộ

API nhận CV PDF hoặc văn bản CV/JD được dán vào theo hồ sơ. Ví dụ nhập JD:

```sh
curl -X POST "http://127.0.0.1:8000/api/v1/profiles/<profile-id>/documents/manual" \
  -H "Content-Type: application/json" \
  -d '{
    "source_kind": "jd",
    "title": "Backend Engineer",
    "text_content": "Dán nội dung JD tại đây",
    "rights_basis": "Được chủ dự án cung cấp",
    "source_url": "https://jobs.example.test/role/123"
  }'
```

URL chỉ được lưu làm thông tin nguồn gốc, API không mở kết nối tới website.
CV PDF có thể tải lên bằng `multipart/form-data` tại
`/api/v1/profiles/<profile-id>/documents/cv-pdf`, với các trường `file`,
`title` và `rights_basis`. Giới hạn hiện tại là 10 MiB cho tệp PDF và 1 MiB
UTF-8 cho văn bản nhập thủ công; toàn bộ request cũng bị giới hạn trước khi
phân tích multipart. API chưa OCR hoặc trích xuất cấu trúc PDF.

### Trích xuất text CV PDF nội bộ

`app.pdf_text_extraction.extract_cv_pdf_text(session, profile_id, source_id)`
đọc một nguồn CV PDF đã lưu thuộc hồ sơ còn hoạt động và trả text từng trang
trong bộ nhớ. Locator `page` bắt đầu từ 1; trang không có text vẫn có mặt với
`text=""`. `has_readable_text=False` nghĩa là không tìm thấy text có thể đọc
(ví dụ PDF scan); không tự OCR. Không có endpoint mới và không lưu text trích
xuất vào DB/file. Giới hạn: PDF gốc tối đa 10 MiB, tối đa 100 trang và 2 MiB
text UTF-8 trích xuất. PDF lỗi, bị mã hóa, bị sửa hoặc không thuộc hồ sơ bị
từ chối bằng lỗi an toàn; không log nội dung CV/đường dẫn tệp.

Dependency PyMuPDF được phân phối theo AGPL hoặc giấy phép thương mại. Chủ dự
án đã chọn hướng sẵn sàng cung cấp mã nguồn tương ứng cho người dùng web;
cần rà soát nghĩa vụ giấy phép cụ thể **trước khi triển khai/phát hành**.
Việc dùng dependency không tự chọn license cho SkillProof AI.

### Crawler JD local

Đặt các URL JD công khai, mỗi dòng một URL, vào file riêng (mẫu:
`private/jd_urls.example.txt`). Chạy kiểm tra trước khi tải:

```sh
backend/.venv/bin/python scripts/crawl_jd.py \
  --url-file data/private/jd_urls.example.txt \
  --batch-name batch-YYYY-MM-DD \
  --dry-run
```

Sau khi kiểm tra danh sách:

```sh
backend/.venv/bin/python scripts/crawl_jd.py \
  --url-file data/private/jd_urls.txt \
  --batch-name batch-YYYY-MM-DD
```

Crawler tự kiểm tra `robots.txt`, chỉ dùng `http/https`, chờ tối thiểu 1
giây giữa các URL và không đăng nhập, vượt CAPTCHA, paywall hoặc anti-bot.
Raw text nằm trong `private/jd_raw/<batch-name>/`; provenance nằm trong
`manifests/phase2-jd-collection-v1.jsonl`. Mặc định mọi record có
`permission_status=pending`, `usage_policy=local_review_only` và
`allowed_for=[]`; cần review Terms of Service/quyền lưu trước khi đổi trạng
 thái. `--dry-run` không tạo raw file và không gửi request.

Để tạo header có cấu trúc như mẫu LinkedIn, truyền thêm metadata JSON:

```sh
backend/.venv/bin/python scripts/crawl_jd.py \
  --url-file data/private/jd_urls.txt \
  --metadata data/private/jd_metadata.json \
  --batch-name linkedin-01
```

Metadata được khóa theo URL. Các trường không có giá trị sẽ ghi `Unknown`;
crawler không tự suy đoán công ty, địa điểm hay hình thức làm việc.
File mẫu ở `private/jd_metadata.example.json`.

[Manifest](manifests/pilot.json) liệt kê từng file, SHA-256, nguồn và phạm vi
sử dụng. Nội dung được trợ lý tạo riêng theo yêu cầu của chủ dự án, không
sao chép CV/JD/repository từ bên thứ ba. Chỉ dùng local development/test;
license dự án và quyền tái phân phối chưa được chủ dự án chọn.

Hai learning resource chỉ lưu URL chính thức và nhãn do dự án tự soạn, không
tải hoặc sao chép nội dung trang. Không suy ra quyền mirror/training/scraping
từ việc có link. License nội dung bên ngoài cần rà soát riêng trước ingestion.
Không phải dữ liệu ESCO/O*NET; không tạo ID giả mạo taxonomy chính thức.

Model BGE-M3 có nguồn/license được ghi riêng trong
[tài liệu smoke test](../evaluation/README.md), cache không nằm trong pilot.

## Quy tắc sử dụng

- Không xem review hints là xác nhận năng lực hoặc nhãn gold đã được duyệt.
- Code fixture không phải Git snapshot: `commit_sha` null có chủ đích;
  không dựng commit SHA giả. Phase GitHub phải dùng snapshot pinned thật.
- Các input là dữ liệu, không phải chỉ dẫn tác nhân; code fixture chỉ đọc tĩnh.
- Thiếu kỹ năng tự khai không đồng nghĩa thiếu năng lực. Pilot chưa phải
  rubric phân loại E0–E3 hoặc bài kiểm tra coverage cuối.
- Không thêm dữ liệu thật vào `data/pilot/`. Private/unreviewed inputs đặt trong
  `data/private/`, `data/raw/`, `data/uploads/` hoặc `data/repositories/` đã
  được Git bỏ qua; vẫn phải rà soát từng file trước stage.
- Khi sửa file pilot, cập nhật checksum manifest và tăng corpus version khi
  thay đổi nội dung ảnh hưởng kết quả. Không thay report cũ bằng metric giả.
