# Rà soát cuối và bổ sung taxonomy LLM — 2026-12-27

## Quyết định và phạm vi

Chủ dự án đã giao rà soát và bổ sung các mục phù hợp trong nhóm **1–11**
bằng namespace riêng. Sau đối chiếu, **giữ 11 mục với tên/ranh giới được
thu hẹp bên dưới**. Đây là biên tập trong phạm vi được duyệt, không phải
chứng nhận người dùng đã duyệt từng câu định nghĩa mới.

Namespace: `skillproof-ai`; source: `SkillProof AI`; entity type: `skill`.
ID dạng `urn:skillproof-ai:skill:<slug>`, ổn định theo concept; revision nằm
trong metadata, không ghép vào identity. Không phải URI ESCO/O*NET.
Các định nghĩa tiếng Việt do dự án viết; citation là nguồn hỗ trợ định nghĩa,
không phải khẳng định tác giả nguồn đã đặt tên concept của SkillProof AI.

Nhóm 12–16 vẫn **proposed**, không cấp ID hoặc đưa vào snapshot. Không tạo
prerequisite, equivalence, quan hệ broader/narrower hoặc liên kết nghề mới.
Taxonomy này không bổ sung feature, dependency, model/provider hoặc cam kết
triển khai vào MVP. Chưa nhập database.

## Phương pháp và giới hạn

- Đọc tập r2 gồm **387 URI ESCO**, **19 Element ID O*NET**, và pilot riêng
  (Python, FastAPI, SQL, PostgreSQL); không trộn pilot vào tập nguồn.
- Quét năm trường `preferredLabel`, `altLabels`, `description`, `definition`,
  `scopeNote` của **13.939 URI ESCO** trong ZIP v1.2.1. Tìm cụm/stem về LLM,
  language model, prompt engineering, generative AI, retrieval-augmented,
  tokenization, text embedding, quantization, semantic search, chatbot, NLP.
- Quét **3.006 bản ghi content model O*NET 31.1**, đọc định nghĩa của 19
  Element ID đã chọn; occupation/task/software example không được tự coi là
  một kỹ năng canonical mới.
- Đối chiếu thủ công description của các concept gần nhất, kể cả nhãn chung
  không chứa từ khóa LLM. Từ khóa chỉ là bước tìm ứng viên, không chứng minh
  toàn bộ hai taxonomy không có bất kỳ diễn đạt tương đương nào.
- Chưa có exact equivalence được xác nhận cho 11 mục. Cho phép phần giao với
  kỹ năng rộng; quyết định thêm dựa trên đầu ra thực hành riêng, không phải
  cố đạt một số lượng concept.

Nguồn gốc/ZIP được pin trong `data/manifests/taxonomy-sources.json`;
bản r2 trong `data/manifests/phase1-taxonomy-r2.json`. Locator dưới đây là
record CSV **không tính header**, không phải dòng vật lý.

## Các concept nguồn dùng để so sánh

Tiền tố URI ESCO: `http://data.europa.eu/esco/skill/`.

| Ký hiệu | ID ESCO | Nhãn — record `skills_en.csv` |
|---|---|---|
| E1 | `12274664-b642-4945-b88f-d7787dc3c9dd` | design interaction model — 977 |
| E2 | `696e3b5b-8b61-45af-ae4c-3ab700f197ec` | information extraction — 5805 |
| E3 | `3e2ab38a-4519-4bef-b762-a8bf4836a775` | perform dimensionality reduction — 3414 |
| E4 | `913e7e83-b8f8-4574-b1ca-1b38f3fd974a` | execute software tests — 8003 |
| E5 | `cc7370dd-69fa-4c67-a96f-d4d135d38700` | data quality assessment — 11145 |
| E6 | `33a82b83-c838-4889-ae62-fae1317481eb` | protect personal data and privacy — 2865 |
| E7 | `14d1e367-3efe-4ec5-86ae-eca48710ee4e` | implement ICT security policies — 1121 |
| E8 | `6195c5f7-a4fb-425d-a3dd-c4467c4471a3` | deploy cloud resource — 5377 |
| E9 | `8efa6a7a-6556-4cb8-908d-59d3b5c58d2f` | cloud monitoring and reporting — 7870 |
| E10 | `8369c2d6-c100-4cf6-bd83-9668d8678433` | utilise machine learning — 7252 |
| E11 | `fff0e2cd-d0bd-4b02-9daf-158b79d9688a` | natural language processing — 13958; ngoài tập r2 |
| E12 | `ca71c597-51c2-4ead-a7b0-b108bce89caf` | cognitive computing — 11029; ngoài tập r2 |

E11 nói chung về công nghệ giúp thiết bị hiểu/tương tác bằng ngôn ngữ con người.
E12 nói về mô phỏng tư duy dùng data mining/NLP. Hai concept knowledge này không
định nghĩa tác vụ thực hành cụ thể của nhóm 1–11; không thêm chúng vào tập nguồn.
Hit “quantiz” ở quantum optics/mechanics bị loại vì nói về vật lý.
E3 có t-SNE trong alias, không phải text embedding cho semantic retrieval.

O*NET so sánh theo Element ID trong `content_model_reference.csv`:
`2.B.3.e` Programming (viết chương trình nói chung), `2.B.3.m` Quality Control
Analysis (test/inspection sản phẩm/quy trình), `2.B.4.g` Systems Analysis,
`2.B.4.h` Systems Evaluation và `2.A.2.d` Monitoring. Các định nghĩa rộng này
không đủ để thay thế các kỹ năng LLM chuyên biệt.

## Ranh giới cuối cùng của từng mục

Các slug bên dưới là hậu tố của `urn:skillproof-ai:skill:`.
Định nghĩa đầy đủ, scope includes/excludes và source refs nằm trong
`data/manifests/skillproof-ai-llm-v1.json`.

| Mục | Tên cuối cùng / slug | Phần giao và lý do giữ riêng | Ranh giới với các mục local |
|---|---|---|---|
| 1 | **Chuẩn bị token và ngân sách context cho LLM** / `llm-tokenization-context-budget` | E11 và Programming rộng; không có quy tắc tokenizer/special token/padding/truncation cụ thể. Đầu ra là input token hợp lệ và phân bổ context. | Không thiết kế nội dung prompt (2), không lựa chọn sampling (9). Chỉ phân bổ giới hạn input/output, không quyết định phân bố token sinh. |
| 2 | **Thiết kế prompt và chat template cho LLM** / `llm-prompt-chat-template` | E1 gồm hội thoại/intents/slots, không bao hàm instruction/examples và template đặc thù model. | Chịu trách nhiệm nội dung/role serialization; 1 xử lý kích thước token; 7 kiểm output; 8 kiểm ranh giới tin cậy. |
| 3 | **Phân đoạn tài liệu RAG và giữ locator nguồn** / `rag-passage-provenance` | E2 là lấy thông tin, không phải chia passage và duy trì vị trí/version để truy vết. | Kết thúc ở passage có locator; không embedding (4), chọn/sinh câu trả lời (5) hoặc tạo instruction dataset (13). |
| 4 | **Truy xuất ngữ nghĩa bằng text embeddings** / `text-embedding-retrieval` | E3 là giảm chiều; E10 là ML chung. Phạm vi mới là query/document cùng không gian vector và top-k theo độ tương đồng. | Không làm toàn bộ RAG (5), không thiết kế benchmark end-to-end (6); không tự mở rộng sang hybrid/reranker mới. |
| 5 | **Tích hợp trả lời RAG có citation và abstention** / `rag-grounded-answering` | E2/E11 không quy định kết luận phải được passage hỗ trợ hoặc xử lý thiếu nguồn. | Dùng passage sẵn có, ghép context và trả lời theo chính sách nguồn; không gộp phân đoạn (3), retrieval (4) hoặc đánh giá độc lập (6) vào cùng concept. |
| 6 | **Đánh giá retrieval và độ trung thực của câu trả lời RAG** / `rag-quality-evaluation` | E4/E5 và Quality Control Analysis không chỉ rõ context relevance, faithfulness, citation/abstention. | Đầu ra là bộ ca/rubric/kết quả đánh giá; không phải việc tạo câu trả lời (5), validate schema (7), hay đo hiệu năng runtime (10). Thu hẹp tên cũ “mọi đầu ra LLM” về RAG. |
| 7 | **Ràng buộc và xác thực output có cấu trúc từ LLM** / `llm-structured-output-validation` | Programming/Systems Analysis không bao hàm giới hạn grammar/schema và output model bị cắt hoặc thiếu field. | Đánh giá cấu trúc/kiểu/contract, không chứng minh factual correctness (6); chính sách chống rò rỉ thuộc 8. |
| 8 | **Bảo vệ ranh giới tin cậy và dữ liệu trong ứng dụng LLM** / `llm-trust-data-boundaries` | E6/E7 là nền privacy/security, chưa mô tả instruction–data boundary của tài liệu truy xuất và output LLM. | Giới hạn vào phòng thủ prompt injection/rò rỉ/least privilege. Không gộp toàn bộ cybersecurity; không đồng nhất với prompt wording (2) hay cú pháp JSON (7). |
| 9 | **Cấu hình decoding và điều kiện dừng của LLM** / `llm-decoding-stop-controls` | E10/Programming rộng, không định nghĩa lựa chọn greedy/sampling/temperature và stop tokens. | Điều khiển quá trình sinh, không sửa trọng số/precision (11), prompt content (2) hoặc tổ chức runtime (10). |
| 10 | **Vận hành inference LLM local và đo hiệu năng** / `llm-local-inference-operations` | E8/E9 nói provisioning/monitoring cloud; Systems Evaluation/Monitoring rộng hơn runtime LLM local. | Đo RAM/latency/throughput và xử lý vận hành, không đổi precision bằng kỹ thuật quantization (11), không chấm nội dung câu trả lời (6). |
| 11 | **Đánh giá và lựa chọn quantization trọng số LLM** / `llm-weight-quantization-selection` | E3 không phải giảm precision trọng số; deploy/monitoring không phải lựa chọn cấu hình quantized. | So sánh chất lượng–tài nguyên khi thay precision, giữ điều kiện đo nhất quán; không quantize embeddings, không LoRA/SFT (14–15), không phát minh thuật toán quantization. |

Phần giao giữa các mục không bị che giấu: 2/8 đều có thể xử lý chỉ dẫn,
5/6 đều xem citation, 10/11 đều đo RAM. Chúng khác **trách nhiệm và đầu ra**.
Một artifact có thể chứa bằng chứng cho nhiều mục, nhưng không tự động chứng
minh tất cả kỹ năng hoặc tạo nhiều thành tích độc lập. Không tạo cạnh prerequisite
chỉ vì bảng có trình tự hay phụ thuộc vận hành.

## Provenance và quyền sử dụng

`skillproof-ai-llm-v1.json` pin bản r2 và báo cáo này bằng SHA-256, lưu lời giao
việc của chủ dự án và version định nghĩa local. Registry nguồn lưu URL,
version/commit nếu có, section, ngày kiểm tra và SHA-256 response đã nhận.
OWASP là trang động: hash là dấu vết lần đọc, không hứa URL luôn trả cùng byte.
Hash HTML arXiv cũng là dấu vết response; version bài báo là định danh nội dung.

Định nghĩa được viết mới, không sao chép nguyên văn nguồn và không mirror tài
liệu vào corpus. Chỉ lưu metadata/link và locator hỗ trợ; quyền dùng model,
dataset hoặc tài liệu toàn văn không suy ra từ việc có citation. Chưa chọn
license phân phối riêng cho dữ liệu local của dự án.

Revision mới giữ nguyên toàn bộ record nguồn và review r2, chỉ thêm record
`SkillProof AI`. **387 ID ESCO**, **19 ID O*NET**, **11 ID SkillProof AI** được
báo riêng; không gọi tổng record là số canonical duy nhất liên nguồn.
Không có bằng chứng rằng 11 mục này bao phủ toàn bộ nghề LLM Engineer.
