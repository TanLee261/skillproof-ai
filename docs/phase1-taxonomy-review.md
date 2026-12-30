# Rà soát taxonomy Phase 1 — 2026-12-27

## Phạm vi, nguồn và cách đếm

Rà soát do trợ lý thực hiện từ ZIP local; đây là kết luận editorial của dự án,
không phải crosswalk chính thức ESCO/O*NET hoặc phê duyệt độc lập của chuyên gia.

- **387 URI kỹ năng ESCO** trong bản v1.2.1.
- **19 Element ID kỹ năng O*NET** trong bản 31.1 (December 2026).
- Chưa xác định số kỹ năng canonical duy nhất liên nguồn. Không cộng hai con số
  trên để tuyên bố số concept canonical.
- 11 nhóm vai trò là 11 nghề ESCO, thuộc 4 nhóm ISCO bốn chữ số.
- Phân tích trên toàn tập đã chọn; không phải đánh giá năng lực của một người.

Nguồn pin tại [manifest nguồn](../data/manifests/taxonomy-sources.json):

| Artifact | SHA-256 đã đối chiếu |
|---|---|
| ZIP ESCO v1.2.1 | `f9761b0b52be1828b38a3e5e0ae59a93a7b0ce358bc800f52f57a8b002adeb3e` |
| ZIP O*NET 31.1 | `34cc83255d3b112094f404470b2b122dee955261c56fed4a5fc7271ec3edb9cf` |
| `data/processed/phase1-taxonomy.json` | `8756483ae8c831058546c790435c8ed0c79df95d9fec50d2dbd480dffa602cc5` |

Locator `record N` dưới đây là bản ghi CSV thứ N, **không tính header**;
không phải số dòng vật lý vì CSV có trường nhiều dòng. File ESCO nằm tại root
ZIP; file O*NET nằm trong `db_31_1_csv/`.

## 1. Bốn cặp nghề

### Quy tắc quyết định

- `close`: nhiệm vụ cốt lõi tương đồng đủ để liên kết tham khảo giữa hai nghề.
  Không cho phép chuyển toàn bộ skill links, suy ra cùng cấp độ hay gộp ID.
- `exact`: hai phạm vi có thể thay thế nhau; đòi hỏi căn cứ về inclusion,
  exclusion và nhiệm vụ, không chỉ tên.
- `related`: có phần giao nhau nhưng chưa đủ căn cứ cho `close`/`exact`.
- “Xác nhận” dưới đây chỉ xác nhận **loại quan hệ được ghi rõ** trong báo cáo.
  Chưa có human approval hoặc mapping nào được áp dụng vào snapshot/import.

| ESCO → O*NET | Quyết định | Trạng thái `exact` |
|---|---|---|
| database administrator → `15-1242.00` Database Administrators | **Xác nhận `close`** | Chưa chắc chắn |
| software developer → `15-1252.00` Software Developers | **Xác nhận `close`** | Chưa chắc chắn |
| web developer → `15-1254.00` Web Developers | **Xác nhận `close`** | Chưa chắc chắn |
| data scientist → `15-2051.00` Data Scientists | **Còn chưa chắc chắn ở mức `close`**; chỉ ghi nhận `related` | **Từ chối `exact`** do phạm vi xung đột |

Không cặp nào bị bác bỏ hoàn toàn là “không liên quan”. Không xác nhận `exact`
cho bất kỳ cặp nào. Các kết luận nghề không phải mapping kỹ năng.

### Database administrator

- ESCO URI: `http://data.europa.eu/esco/occupation/8c57af09-719c-42b3-be40-6ed4946236cc`;
  `occupations_en.csv`, record **1746**, `description`, `scopeNote`.
- O*NET: `occupation_data.csv`, record **118**; `task_statements.csv`,
  Task ID **1300**, **1302**, **1298**, **1311**.
- ESCO mô tả kiểm thử, triển khai, quản trị database và lập kế hoạch bảo vệ
  database; O*NET cũng mô tả quản trị/kiểm thử/triển khai, bảo vệ và xử lý
  performance, capacity, scalability. Task 1300 kiểm thử/sửa lỗi, 1302 giám sát
  cài đặt/kiểm thử, 1298 chuẩn bảo vệ thông tin, 1311 theo dõi hiệu năng.
- Căn cứ vượt mức tên giống nhau: cùng đối tượng database và cùng vòng đời vận
  hành. `close` có căn cứ mạnh. ESCO bao gồm managerial activities và tùy chỉnh
  bằng script/config; các mô tả không chứng minh toàn bộ ranh giới hai nghề
  trùng nhau, nên chưa nâng lên `exact`.

### Software developer

- ESCO URI: `http://data.europa.eu/esco/occupation/f2b15a0e-e65a-438a-affb-29b9d50b77d1`;
  `occupations_en.csv`, record **2888**.
- O*NET: `occupation_data.csv`, record **123**; Task ID **21662**, **21667**,
  **21669**, **21670** trong `task_statements.csv`.
- ESCO triển khai/lập trình phần mềm từ specification/design; scope note có
  software design. O*NET thiết kế/phát triển phần mềm, phân tích yêu cầu,
  cập nhật và bảo trì; các task xác nhận requirements, thiết kế, test và sửa lỗi.
- Xác nhận `close`. O*NET còn nêu nghiên cứu, tích hợp hardware/software và
  performance requirements; chưa có chứng cứ hai phạm vi đồng nhất hoàn toàn.
  Cũng không coi cặp này là nghề Backend chuyên biệt.

### Web developer

- ESCO URI: `http://data.europa.eu/esco/occupation/c40a2919-48a9-40ea-b506-1f34f693496d`;
  `occupations_en.csv`, record **2405**.
- O*NET: `occupation_data.csv`, record **125**; Task ID **14707**, **14700**,
  **14704**, **14706**, **14719** trong `task_statements.csv`.
- ESCO phát triển/triển khai/tài liệu hóa phần mềm truy cập qua web, sửa lỗi
  và cải tiến ứng dụng theo chiến lược kinh doanh. O*NET phát triển website,
  web app, database ứng dụng và giao diện; các task gồm viết code, kiểm tra
  code, database web, tích hợp chiến lược kinh doanh và cải thiện hiệu năng.
- Xác nhận `close`. O*NET nêu rõ browser/device compatibility, interactive
  interfaces và server-side optimization; ESCO có phạm vi mô tả ít chi tiết
  hơn. Chưa đủ căn cứ `exact`. Cả hai đều rộng hơn backend-only.

### Data scientist

- ESCO URI: `http://data.europa.eu/esco/occupation/258e46f9-0075-4a2e-adae-1ff0477e0f30`;
  `occupations_en.csv`, record **482**, đặc biệt `scopeNote`.
- O*NET: `occupation_data.csv`, record **143**; Task ID **21823**, **21828**,
  **21837**, **21838** trong `task_statements.csv`.
- Phần giao nhau: dữ liệu lớn, mô hình toán/thống kê, trực quan hóa và truyền
  đạt kết quả. Vì vậy có căn cứ `related`.
- ESCO ghi: “Excludes people performing engineering and programming activities.”
  O*NET mô tả dùng data-oriented programming languages, NLP và machine learning;
  Task **21838** là **Core**: viết hàm/ứng dụng bằng ngôn ngữ lập trình để phân
  tích. Đây là khác biệt phạm vi trực tiếp, không chỉ khác cách đặt tên.
- **Từ chối `exact` ở release đang xét**. Tạm giữ `close` chưa chắc chắn vì
  cần chuyên gia giải thích ranh giới “programming activities” của ESCO và đối
  chiếu đầy đủ inclusion/exclusion. Không tự kết luận quan hệ rộng/hẹp: chưa
  chứng minh bao hàm một chiều.
- Không đổi nghề này thành “LLM Engineer” chỉ vì O*NET có NLP trong mô tả.

## 2. Hai bất thường ESCO

### SQL — lặp bản ghi cùng identity

URI `http://data.europa.eu/esco/skill/598de5b0-5b58-4ea7-8058-a4bc4d18c742`,
`skills_en.csv`, records **4912, 4913**.

Đã so sánh mọi cột: **chỉ `modifiedDate` khác nhau**:

- record 4912: `2025-07-31T09:45:14.168Z`;
- record 4913: `2025-11-26T10:14:58.688Z`.

Cả hai có `preferredLabel=SQL`, `skillType=knowledge`, `status=released`;
description, aliases và các trường khác trùng nhau. Đây là duplicate record
trong artifact, không phải hai concept khác nhau. Chưa có căn cứ giải thích
nguyên nhân upstream tạo duplicate.

**Đề xuất:** chấp nhận một identity ESCO cho URI này, giữ cả locator, giữ anomaly
để audit; timestamp mới hơn là quy tắc chọn metadata có thể chấp nhận trong
trường hợp cụ thể này. Không phải merge liên nguồn. Nhãn không thay đổi nên
không nên mô tả đây là “chọn nhãn mới hơn”. Nếu lần sau label/type/description
khác nhau thì chuyển sang conflict review, không tự dùng “latest wins”.
Phân loại: **đã giải thích được khác biệt dữ liệu; nguyên nhân upstream chưa rõ**.

### Digital data processing — thiếu metadata phân loại

URI `http://data.europa.eu/esco/skill/629685b8-5f9e-4522-8cff-b3e2c4ec625a`,
`skills_en.csv`, record **5431**.

- `skillType` **và `reuseLevel` đều rỗng**; không chỉ thiếu `skillType`.
- `status=released`, `conceptType=KnowledgeSkillCompetence`.
- `inScheme` chứa `http://data.europa.eu/esco/concept-scheme/digcomp`.
- Description nói về tìm, lấy, lưu, tổ chức, phân tích thông tin số và đánh giá
  sự phù hợp/mục đích. Không nêu loại `knowledge` hay `skill/competence`.

Scheme DigComp và cách viết description không đủ để suy ra hai trường thiếu.
`released` cũng không đồng nghĩa metadata đầy đủ.

**Đề xuất:** giữ identity và raw blank, ghi nhận cả hai trường thiếu trong
review; nếu sau này schema đòi loại thì để pending/quarantine ở bước phân loại,
không ép một giá trị và không xóa concept khỏi kiểm kê nguồn. Tra cứu bản sửa
hoặc xác nhận chính thức từ ESCO trước khi bổ sung; revision mới phải có
provenance riêng. Phân loại: **chưa giải quyết được metadata**, không phải
concept vô hiệu. Báo cáo này ghi bổ sung phát hiện `reuseLevel`; chưa sửa
generator hoặc snapshot.

## 3. Mức bao phủ kỹ năng LLM chuyên biệt

### Phương pháp và giới hạn

Đã đọc danh sách 387 nhãn ESCO, đối chiếu bản ghi nguồn của các mục liên quan
và tìm dấu hiệu chuyên biệt trong `preferredLabel`, `altLabels`, `description`,
`definition`, `scopeNote` của toàn bộ URI được chọn. Đọc danh sách 19 Element
ID O*NET; không coi nội dung mô tả nghề là một skill ID đã được chọn.

Các chiều dưới đây là rubric rà soát cho công việc LLM, **không phải concept mới
được thêm vào taxonomy**. “Chưa thấy” chỉ nói về tập lựa chọn hiện tại; không
khẳng định toàn bộ ESCO/O*NET thiếu nội dung đó. Không có golden set nên không
báo phần trăm coverage/recall.

### Căn cứ ESCO có trong tập

Tiền tố của ID trong bảng là `http://data.europa.eu/esco/skill/`.

| Ký hiệu | ID | Nhãn; record `skills_en.csv` |
|---|---|---|
| E1 | `8369c2d6-c100-4cf6-bd83-9668d8678433` | utilise machine learning; 7252 |
| E2 | `ecc4552a-92c5-4222-b18d-faf5ac841080` | deep learning; 12853 |
| E3 | `5608d5a0-6d5e-43b7-be37-616501729bb4` | artificial neural networks; 4739 |
| E4 | `696e3b5b-8b61-45af-ae4c-3ab700f197ec` | information extraction; 5805 |
| E5 | `12274664-b642-4945-b88f-d7787dc3c9dd` | design interaction model; 977 |
| E6 | `906323f4-00c4-4c3b-ab5a-8af77be3456e` | create data sets; 7945 |
| E7 | `cc7370dd-69fa-4c67-a96f-d4d135d38700` | data quality assessment; 11145 |
| E8 | `913e7e83-b8f8-4574-b1ca-1b38f3fd974a` | execute software tests; 8003 |
| E9 | `6195c5f7-a4fb-425d-a3dd-c4467c4471a3` | deploy cloud resource; 5377 |
| E10 | `33a82b83-c838-4889-ae62-fae1317481eb` | protect personal data and privacy; 2865 |
| E11 | `e9575f7f-053a-439e-8074-f93df3334e92` | data ethics; 12668 |
| E12 | `e465a154-93f7-4973-9ce1-31659fe16dd2` | principles of artificial intelligence; 12402 |

| Chiều công việc LLM | Bằng chứng hiện tại | Kết luận |
|---|---|---|
| Nền AI/ML/DL | E1–E3, E12 | Có nền chung; E2 mô tả perceptron, feed-forward, CNN/RNN, không đủ chứng minh transformer/LLM |
| NLP, tokenization, transformer, language modelling | E4 là trích xuất thông tin từ tài liệu phi/bán cấu trúc | Có nền xử lý thông tin; chưa thấy nội dung LLM chuyên biệt rõ |
| Prompting, context design, hội thoại | E5 nêu multi-turn, intents/slots, đa phương thức | Có phần giao ở thiết kế hội thoại; chưa chứng minh prompt engineering, context window, structured generation |
| RAG, chunking, embeddings, vector retrieval/rerank, citation | E4, query languages/SQL và semantic integration là nền dữ liệu | Chưa thấy mô tả chuỗi retrieval–generation hoặc kỹ thuật RAG chuyên biệt |
| Chuẩn bị dữ liệu huấn luyện LLM, SFT, LoRA/PEFT, preference alignment | E6–E7 chỉ là tạo tập dữ liệu và chất lượng dữ liệu chung | Chưa thấy instruction dataset, fine-tuning hoặc alignment chuyên biệt |
| Evaluation: hallucination, faithfulness, grounded citation, abstention | E7–E8 là data quality/software tests | Chưa đủ để đánh giá đầu ra sinh ngôn ngữ hoặc độ trung thực với nguồn |
| Serving local, inference, quantization, batching/KV cache, latency/token cost | E9 provisioning cloud, có GPU | Có nền triển khai; chưa thấy vận hành/tối ưu LLM inference chuyên biệt |
| Tool calling, LLM agents và orchestration | E12 có intelligent agents/multi-agent systems | Nền AI chung; chưa chứng minh LLM tool calling hoặc vòng lặp agent |
| An toàn LLM: prompt injection, dữ liệu nhạy cảm trong prompt/output, guardrails | E10–E11 privacy/ethics chung | Có nền bảo vệ dữ liệu; chưa thấy xử lý rủi ro LLM chuyên biệt |

Tìm kiếm không có hit cho các cụm/stem: `large language`, `language model`,
`natural language`, `prompt`, `retrieval augmented`, `retrieval-augmented`,
`tokeniz`, `transformer`, `fine-tun`, `fine tun`, `LoRA`, `RLHF`, `hallucin`,
`quantiz`, `vector database`, `generative` trong năm trường trên của tập ESCO.
Đây là kiểm tra hỗ trợ, không thay thế đọc ngữ nghĩa.

Các hit dễ gây kết luận sai đã kiểm tra:

- `embedding` là alias t-SNE của `perform dimensionality reduction`
  (`3e2ab38a-4519-4bef-b762-a8bf4836a775`, record 3414), không xác nhận
  text embedding cho semantic retrieval.
- `inference` là alias của `state estimation`
  (`d38871eb-b988-495e-8fca-345677b597a8`); description nói về trạng thái hệ thống năng lượng,
  không phải LLM serving. Truy vết theo URI.
- `ML (computer programming)` là ngôn ngữ lập trình ML, không phải bằng chứng
  machine learning; `use automatic programming` là sinh code từ specifications,
  không tự động đồng nghĩa LLM code generation.

### Báo cáo riêng 19 Element ID O*NET

| Element ID | Nhãn |
|---|---|
| 2.A.1.a | Reading Comprehension |
| 2.A.1.b | Active Listening |
| 2.A.1.c | Writing |
| 2.A.1.d | Speaking |
| 2.A.1.e | Mathematics |
| 2.A.1.f | Science |
| 2.A.2.a | Critical Thinking |
| 2.A.2.b | Active Learning |
| 2.A.2.c | Learning Strategies |
| 2.A.2.d | Monitoring |
| 2.B.2.i | Complex Problem Solving |
| 2.B.3.a | Operations Analysis |
| 2.B.3.b | Technology Design |
| 2.B.3.e | Programming |
| 2.B.3.k | Troubleshooting |
| 2.B.3.m | Quality Control Analysis |
| 2.B.4.e | Judgment and Decision Making |
| 2.B.4.g | Systems Analysis |
| 2.B.4.h | Systems Evaluation |

Nguồn: `essential_skills.csv` và `transferable_skills.csv`; locator từng rating
được giữ trong snapshot. Đã đối chiếu định nghĩa theo Element ID trong
`content_model_reference.csv`. Đây là các kỹ năng nền tảng/transferable, **không có
Element ID nào trong 19 mục này xác định một kỹ năng LLM chuyên biệt**.
“Active Learning” ở đây không được dùng để suy ra kỹ thuật active learning ML.
NLP/ML trong description nghề Data Scientists không làm tăng số skill ID.

### Kết luận và đề xuất bước sau

Tập hiện tại có nền software/data/AI, nhưng **chưa đủ chi tiết để dùng làm
taxonomy đánh giá skill gap LLM Engineer chuyên sâu**. Đạt quy mô ID nguồn
không chứng minh coverage LLM. Không suy ra thiếu năng lực của người dùng từ
những khoảng trống taxonomy này.

Ưu tiên rà soát tiếp nếu được giao: rubric RAG/citation/evaluation và
prompt/context/privacy phù hợp MVP; sau đó serving local và fine-tuning theo
phạm vi công việc thực. Chỉ quyết định bổ sung concept khi có nguồn, định
nghĩa, ranh giới và phê duyệt riêng.

## 4. Trạng thái artifact và kiểm chứng

Kết luận review lưu trong tài liệu này. `phase1-selection.json`, manifest đầu ra
và snapshot vẫn là bản lựa chọn ban đầu (`needs_review`); đó không phải trạng
thái quyết định mới của báo cáo. Chưa phát hành revision crosswalk, chưa merge
concept, chưa thêm kỹ năng, chưa nhập DB. Số canonical liên nguồn vẫn chưa biết.

Đã kiểm tra SHA-256 ZIP, selection/output theo manifest; đếm ID theo namespace;
đối chiếu descriptions/scope notes, Task IDs và metadata hai anomaly trực tiếp
trong ZIP. Kiểm chứng tài liệu/locator thay cho test sản phẩm vì task chỉ tạo
báo cáo và sửa diễn đạt tài liệu. Product tests: **Not Run** cho task review này.
Các link mới của review đã kiểm tra. Kiểm tra link toàn roadmap gặp link cũ
`../SkillProof_AI_Design_Brief.docx` không tồn tại trong workspace hiện tại;
review dùng ZIP nguồn và spec identity đã có, không dựa vào file thiếu này.

Nguồn: ESCO classification, European Commission; O*NET 31.1 Database,
USDOL/ETA, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Bản phân tích tiếng Việt và quyết định editorial do dự án tạo.
