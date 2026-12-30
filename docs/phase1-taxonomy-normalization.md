# Chuẩn hóa và loại trùng taxonomy Phase 1 — r4

## Phạm vi và căn cứ

Thực hiện yêu cầu tiếp tục chuẩn hóa dữ liệu, dựa trên thiết kế đã duyệt
[database/KB §5.9 và §8.7](superpowers/specs/database-knowledge-base-design.md):
identity là `(namespace, entity_type, external_id)`; lookup dùng Unicode NFKC,
casefold, trim/gộp whitespace; giữ dấu và ký hiệu. Một alias có thể trỏ nhiều
concept; không gộp concept vì trùng tên.

Đây là chuẩn hóa **cấu trúc, identity và alias của tập local hiện có**,
không phải khẳng định đã hoàn tất semantic canonicalization liên nguồn.
Các quyết định r2/r3 vẫn được giữ. Ghi chú r3 trong roadmap là lịch sử;
báo cáo này ghi kết quả bước chuẩn hóa tiếp theo.

## Artifact và cách tái tạo

- [Policy và input đã pin](../data/manifests/phase1-normalization-policy.json).
- [Manifest r4](../data/manifests/phase1-taxonomy-r4.json) pin output và generator.
- Snapshot local: `data/processed/phase1-taxonomy-r4.json` (Git-ignored).
- Generator: `scripts/normalize_phase1_taxonomy.py`.
- Test: `scripts/tests/test_normalize_phase1_taxonomy.py`.

Sau khi đã tái tạo r3 theo [hướng dẫn dữ liệu](../data/README.md), chạy offline:

```sh
backend/.venv/bin/python -m scripts.normalize_phase1_taxonomy
backend/.venv/bin/python -m pytest scripts/tests/test_normalize_phase1_taxonomy.py -q
```

Policy pin Unicode **15.1.0** để lookup tái lập. Runtime khác Unicode version
phải bị từ chối; không tự sửa policy/ghi đè snapshot cũ. Nếu cần thay pipeline,
tạo revision mới và rebuild index ở task tương ứng.

## Kết quả dữ liệu

| Chỉ số | Kết quả |
|---|---:|
| ID kỹ năng ESCO | 387 |
| Element ID kỹ năng O*NET | 19 |
| ID kỹ năng SkillProof AI | 11 |
| Record đầu vào / identity theo nguồn đầu ra | 417 / 417 |
| Record skill trùng hoàn toàn mới loại ở r4 | 0 |
| Lần xuất hiện preferred/alternative label | 2.032 |
| Binding identity + language + normalized label | 2.019 |
| Lần lặp alias được gộp vào binding đã có | 13 |
| Khóa lookup language + normalized label | 2.001 |
| Khóa lookup có nhiều ứng viên | 18 |
| Concept bị gộp | 0 |

417 là số **identity phân biệt theo nguồn**, không phải số concept canonical
duy nhất liên nguồn; số canonical vẫn `null`.

SQL trùng URI đã được xử lý ở r2, nên r4 không tuyên bố loại thêm một skill.
13 lần lặp alias bao gồm khác biệt spelling/casing/Unicode và lặp từ locator
nguồn; việc gộp binding vẫn giữ tất cả raw variant và provenance.

## Các alias mơ hồ

Quyết định cho cả 18 khóa: `retain_all_candidates_no_merge`. Đây là áp dụng
policy giữ ứng viên, không phải phê duyệt equivalence hay xóa alias upstream.

| Khóa lookup tiếng Anh | Preferred label của các concept được giữ |
|---|---|
| business analytics | business intelligence; business analytics |
| cascading style sheets | style sheet languages; CSS |
| cloud security and compliance | cloud security and compliance; implement cloud security and compliance |
| cognos data manager | IBM InfoSphere DataStage; data extraction, transformation and loading tools |
| css | style sheet languages; CSS |
| data processing | digital data processing; process data |
| dbms | operate relational database management system; database management systems |
| informix extended parallel server | IBM Informix; database management systems |
| matlab | computer vision; MATLAB |
| opencv | computer programming; computer vision |
| operations analysis | ESCO: operational research; O*NET: Operations Analysis |
| parallel computing | use concurrent programming; distributed computing |
| powercenter informatica | Informatica PowerCenter; data extraction, transformation and loading tools |
| process data | manage quantitative data; process data |
| rdb | database management systems; Oracle Relational Database |
| sparql | SPARQL; resource description framework query language |
| sql | SQL; database management systems |
| visual basic | Visual Basic; computer programming |

Ngoại trừ dòng ghi O*NET, các concept trong bảng thuộc ESCO. Identity đầy đủ
của từng ứng viên có trong `normalized_lookup.ambiguous_aliases` của snapshot.
Tên công cụ có thể là alias của concept rộng hơn; không suy ra hai concept
tương đương hoặc alias này luôn phù hợp với mọi câu người dùng.

## Quy tắc giữ nguồn và xử lý lỗi

- Giữ nguyên record skill r3, liên kết nghề, định nghĩa local, metadata còn
  thiếu và quyết định review. Không dịch nhãn nguồn hoặc tự tạo alias tiếng Việt.
- ESCO: preferred/altLabels lấy từ ZIP đã pin, kiểm URI và mọi source record;
  giữ `file`, record CSV, field và vị trí alias (0-based trong `splitlines()`).
  Record CSV là 1-based không tính header, không phải dòng vật lý.
- O*NET/local: preferred label có locator JSON Pointer vào r3 đã pin; r3
  giữ chuỗi provenance về ZIP/catalog tương ứng.
- Duplicate cùng identity chỉ gộp khi toàn bộ record bằng nhau; giữ tất cả
  locator đầu vào. Record xung đột phải báo lỗi, không dùng “latest wins”.
- Với các dòng ESCO cùng URI, chỉ chấp nhận khác timestamp đã được xử lý
  trong baseline; khác trường còn lại sẽ bị từ chối.
- Bản ghi lookup gồm `identity`, `language`, `normalized`, `variants`.
  Khóa mơ hồ không phải danh sách loại bỏ; consumer phải trả đủ ứng viên còn
  eligible theo scope/version/source policy rồi yêu cầu xác nhận khi cần.
- Từ chối sai checksum, Unicode version, release, namespace, entity type,
  source locator hoặc nhãn trống. Không ghi đè output khác nội dung.

## Giới hạn còn lại

`digital data processing` vẫn chờ metadata upstream. Các quan hệ nghề
`close/related` không trở thành mapping kỹ năng. Nhóm LLM 12–16 vẫn proposed.
Chưa nạp DB, xây API normalization hoặc mở rộng prerequisite graph.
Canonicalization ngữ nghĩa, alias dịch mới và sửa alias upstream cần căn cứ
và review riêng; không phải lý do xóa concept hiện có.

## Kiểm chứng thực tế

- TDD: 24 test ban đầu thất bại tại stub `NotImplementedError`; sau triển
  khai đạt 24/24. Một fixture Unicode thiếu dấu horn của chữ `ư` được sửa
  sau khi đối chiếu NFD; không đổi thuật toán để làm sai dấu tiếng Việt.
- Thêm integration test trên ZIP/r3 local: đối chiếu toàn bộ raw alias và
  locator, giữ nguyên skills/review/metadata và tái tạo cùng bytes.
- `backend/.venv/bin/python -m pytest backend scripts/tests -q --tb=line`:
  **125 passed** (PostgreSQL test URL lấy từ môi trường local).
- Kiểm độc lập checksum input/policy/generator/output, counts/bytes manifest,
  tái tạo r4 byte-identical, liên kết Markdown và whitespace: **PASS**.
- Không chạy benchmark chất lượng retrieval; không thay hành vi API hoặc DB.
- Review độc lập không phát hiện Critical/Important. Góp ý nhỏ về pin output
  đã được xử lý: integration test đối chiếu SHA-256 và số byte với manifest
  r4, không chỉ so hai lần sinh với nhau. Chạy lại nhóm normalization:
  **25 passed**. Reviewer là AI, không phải phê duyệt semantic mapping.
