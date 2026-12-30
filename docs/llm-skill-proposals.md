# Kỹ năng LLM — lịch sử đề xuất và trạng thái hiện tại

Ngày đề xuất và kiểm tra nguồn: **2026-12-27**.
Trạng thái cập nhật 2026-12-28: **nhóm 1–11 đã được rà soát và bổ sung local
trong revision r3**; **nhóm 12–16 vẫn proposed**, chưa cấp ID.

Tài liệu giữ 16 đề xuất gốc để truy vết từ [review coverage](phase1-taxonomy-review.md).
Bảng A dưới đây là nội dung ban đầu; **tên và ranh giới sau rà soát** nằm tại
[review cuối](llm-taxonomy-final-review.md) và
[catalog SkillProof AI](../data/manifests/skillproof-ai-llm-v1.json).
Số thứ tự không phải identity. Taxonomy r3 có **387 URI ESCO**, **19 Element ID
O*NET**, **11 ID namespace `skillproof-ai`**; số canonical liên nguồn chưa biết.
Việc thêm dữ liệu taxonomy không mở rộng phạm vi tính năng MVP.

Định nghĩa tiếng Việt bên dưới do dự án diễn giải, nguồn tham khảo hỗ trợ nội
dung kỹ thuật, không phải tuyên bố đây là nhãn chính thức ESCO/O*NET.
Đã quét kỹ năng ESCO đầy đủ/content model O*NET và đối chiếu các ứng viên gần
nghĩa cho 1–11; chưa xác nhận exact equivalence. Không gán quan hệ canonical,
broader/narrower hoặc prerequisite từ các nhãn “gần nhất”.

## A. Đề xuất gốc 1–11 — đã được tinh chỉnh trong revision r3

| STT | Kỹ năng đề xuất | Định nghĩa và ranh giới | Bằng chứng thực hành có thể kiểm tra | Nguồn |
|---|---|---|---|---|
| 1 | **Sử dụng tokenizer và quản lý ngân sách context LLM** | Chọn tokenizer phù hợp model, xử lý special tokens/padding/truncation, phân bổ token cho chỉ dẫn, bằng chứng và đầu ra trong giới hạn model. Không đồng nghĩa xử lý chuỗi văn bản thông thường. | Test input dài, đếm token, chứng minh không cắt mất chỉ dẫn/citation quan trọng; lưu model/tokenizer revision. | S1 |
| 2 | **Thiết kế prompt và chat template có kiểm thử** | Tách vai trò, chỉ dẫn, ví dụ và dữ liệu đầu vào; dùng đúng chat template của model và so sánh phiên bản prompt bằng bộ ca cố định. Không suy ra chất lượng từ độ dài prompt. | Prompt version, bộ ca hồi quy và kết quả đối chiếu; dữ liệu tài liệu được phân biệt với chỉ dẫn. | S1, S5 |
| 3 | **Chuẩn bị passage cho RAG có provenance** | Chia tài liệu thành đơn vị truy xuất theo cấu trúc/ngân sách token, giữ locator, nguồn và revision để truy ngược từ passage. Phạm vi là đầu vào RAG, không phải mọi ETL. | Đối chiếu chunk với trang/đoạn nguồn; test biên đoạn, tài liệu thay đổi và trùng nội dung. | S2, S3; quy tắc provenance của dự án |
| 4 | **Sử dụng text embeddings cho semantic retrieval** | Mã hóa query/document trong không gian tương thích, chọn độ tương đồng và truy xuất top-k; đánh giá đúng loại truy vấn/ngôn ngữ. Không đánh đồng với t-SNE hay generic dimensionality reduction. | Kiểm tra model/dimension/version; tập query–passage có nhãn và kết quả truy xuất. | S3 |
| 5 | **Tích hợp RAG với trả lời có căn cứ** | Kết hợp passage được truy xuất với LLM, liên kết kết luận tới citation hỗ trợ; xử lý thiếu bằng chứng bằng abstention/fallback theo chính sách ứng dụng. Không coi citation tồn tại là bằng chứng citation đúng. | Ca trả lời có nguồn, nguồn không hỗ trợ, nguồn mâu thuẫn và không đủ nguồn; kiểm tra locator và kết luận. | S2; quy tắc citation/abstain của dự án |
| 6 | **Đánh giá chất lượng RAG và đầu ra LLM** | Đánh giá riêng độ phù hợp context, độ trung thực với nguồn và chất lượng câu trả lời; dùng dữ liệu kiểm thử cố định, rubric và rà soát con người. Không coi điểm LLM-as-judge là ground truth. | Bộ ca có expected evidence/abstention, phân tích lỗi retrieval so với generation; kết quả có cấu hình/revision. | S4; yêu cầu evaluation của dự án |
| 7 | **Ràng buộc và kiểm tra đầu ra có cấu trúc** | Dùng schema/grammar khi runtime hỗ trợ và validator ứng dụng để kiểm tra JSON/type/required fields; xử lý đầu ra sai hoặc thiếu. Hợp lệ cú pháp không đảm bảo đúng sự thật. | Test schema hợp lệ, output bị cắt, thiếu field và sai giá trị nghiệp vụ; đường lỗi/fallback rõ ràng. | S6, S5 |
| 8 | **Bảo vệ ranh giới dữ liệu và chỉ dẫn trong ứng dụng LLM** | Xử lý tài liệu truy xuất và output model như dữ liệu không tin cậy; giới hạn quyền truy cập, lọc thông tin nhạy cảm và kiểm tra output để giảm tác động prompt injection/rò rỉ. Không tuyên bố prompt đơn lẻ chặn được mọi injection. | Test phòng thủ với nội dung ngoài luồng chỉ dẫn, truy xuất sai scope và output chứa dữ liệu không được phép; log không lộ dữ liệu riêng. | S5; local-first/privacy policy của dự án |
| 9 | **Cấu hình và kiểm thử quá trình sinh token** | Lựa chọn greedy/sampling, temperature, giới hạn token và điều kiện dừng phù hợp tác vụ; ghi cấu hình để so sánh chất lượng và tính ổn định. Không đồng nghĩa training hoặc prompt design. | So sánh cùng bộ ca với cấu hình khác nhau, kiểm tra stop/truncation; không hứa tái lập bitwise trên mọi runtime. | S1 |
| 10 | **Triển khai inference LLM local và đo vận hành** | Chạy model qua runtime local, quản lý tải model, context và request; đo RAM, latency, throughput trên phần cứng thực tế. Không mặc định cloud/GPU trả phí. | Runbook local, log benchmark có cấu hình/phần cứng và xử lý lỗi thiếu bộ nhớ/timeout. | S7, S1 |
| 11 | **Lựa chọn quantization LLM bằng đánh giá chất lượng–tài nguyên** | Chọn mức biểu diễn trọng số giảm precision được runtime hỗ trợ, đối chiếu bộ nhớ và chất lượng đầu ra với baseline. Không đồng nghĩa quantization embeddings hoặc cam kết model sẽ vừa RAM. | Bảng so sánh cấu hình/model revision, RAM và kết quả cùng bộ ca; ghi rõ runtime/backend hỗ trợ. | S1 |

Các mục 3–4 là kỹ năng hỗ trợ RAG, không độc quyền cho LLM. Chúng vẫn cần
định nghĩa riêng vì “query languages”, “information extraction” hoặc
“perform dimensionality reduction” trong tập hiện tại chưa thể hiện đúng
phạm vi này. Mục 5 là tích hợp hành vi trả lời; mục 6 là thiết kế phép đánh giá,
không dùng cùng một bằng chứng để tự động xác nhận cả hai.

Mục 8 là tên và định nghĩa kỹ năng phòng thủ được đề xuất, chưa triển khai một
feature security. Mục 10–11 không chọn provider/model mới cho dự án; khả năng
chạy trên Mac M1 cần RAM thực tế và benchmark khi được giao triển khai.

## B. Đề xuất mở rộng coverage nghề, chưa ưu tiên triển khai MVP

| STT | Kỹ năng đề xuất | Định nghĩa và ranh giới | Bằng chứng thực hành có thể kiểm tra | Nguồn |
|---|---|---|---|---|
| 12 | **Giải thích kiến trúc Transformer cho mô hình ngôn ngữ** | Giải thích attention, biểu diễn vị trí và khác biệt encoder/decoder; liên hệ với cách model xử lý chuỗi. Không coi kiến thức neural networks chung là đủ. | Tài liệu giải thích cấu trúc model và cách token/context đi qua các thành phần; tách encoder–decoder gốc khỏi decoder-only LLM. | S8, S1 |
| 13 | **Chuẩn bị instruction/conversation dataset cho LLM** | Xây dữ liệu prompt–completion hoặc hội thoại đúng role/template, quản lý tokenization/masking; tách tập đánh giá và kiểm quyền sử dụng dữ liệu. Phạm vi là dữ liệu post-training, không phải generic create data sets. | Validator định dạng, ca role/mask sai, truy vết nguồn và kiểm tra trùng train/eval. | S9; yêu cầu nguồn/privacy của dự án |
| 14 | **Supervised fine-tuning mô hình ngôn ngữ** | Điều chỉnh model theo ví dụ input–output bằng objective dự đoán token, cấu hình loss/masking và đánh giá trên tập giữ lại. Không đồng nghĩa RAG hoặc prompt engineering. | Cấu hình, training/evaluation log, checkpoint provenance và so sánh với model chưa fine-tune. | S9 |
| 15 | **Fine-tuning tiết kiệm tham số bằng LoRA** | Giữ trọng số nền đóng băng, huấn luyện các cập nhật hạng thấp, quản lý target modules/rank và tương thích adapter với base model. Không suy ra khả năng huấn luyện đầy đủ hoặc mọi PEFT method. | Adapter config, số tham số trainable, base revision và kết quả đánh giá; test tải lại adapter. | S10 |
| 16 | **Tích hợp LLM tool/function calling có kiểm soát** | Mô tả tool bằng schema, đọc yêu cầu gọi tool do model sinh, kiểm tra tên/đối số/quyền, thực thi trong ứng dụng và đưa kết quả trở lại hội thoại. Không cấp quyền chạy code tùy ý từ output model. | Test tool không tồn tại, đối số sai, tool lỗi và vòng gọi bị giới hạn; phân biệt request từ model với execution thực. | S11, S5 |

Mục 12 là **knowledge**, các mục còn lại thiên về **skill/competence** theo
cách phân loại dự kiến của dự án; chưa gắn loại này vào bất kỳ record ESCO nào.
LoRA là một cách thực hiện fine-tuning: không gộp 14 và 15 nhưng cũng không
đếm bằng chứng thực hành của 15 như hai thành tích độc lập một cách máy móc.
Chưa đề xuất multi-agent frameworks, pretraining quy mô lớn hoặc RLHF/DPO
trong đợt này; phạm vi nguồn và MVP chưa cần chúng.

## Nguồn đã đọc và phần hỗ trợ định nghĩa

Chỉ lưu citation/link và phần diễn giải tự viết, không nhập nội dung tài liệu
vào corpus. Các trang `main`/không version có thể thay đổi; ngày truy cập ở trên
không phải version bất biến. Nếu sau này dùng làm nguồn KB, cần pin revision
và kiểm quyền tái sử dụng theo artifact cụ thể.

| Mã | Nguồn và locator | Phạm vi hỗ trợ |
|---|---|---|
| S1 | [Hugging Face Transformers — Text generation](https://huggingface.co/docs/transformers/en/llm_tutorial), bản trang trả về v5.27.0; “Default generate”, “Generation configuration”, “Pitfalls” | Tokenizer/padding, max tokens, sampling, chat template, inference và quantization; không đảm bảo backend ví dụ tương thích Mac |
| S2 | [Lewis et al., Retrieval-Augmented Generation](https://arxiv.org/abs/2005.11401v4), abstract, v4 (2021) | Kết hợp parametric memory với dense passage index để sinh câu trả lời; citation/abstention cụ thể là chính sách bổ sung của dự án |
| S3 | [Sentence Transformers — Semantic Search](https://www.sbert.net/examples/sentence_transformer/applications/semantic-search/README.html), “Background”, “Symmetric vs. Asymmetric”, “Question & Answer Retrieval” | Vector query/document, top-k, chia tài liệu thành paragraph, retrieve/rerank; locator/version là yêu cầu bổ sung của dự án |
| S4 | [Es et al., Ragas](https://arxiv.org/abs/2309.15217v2), abstract, v2 (2025) | Các chiều context relevance, faithful use of passages và generation quality; không bắt buộc dùng thư viện Ragas hoặc model judge |
| S5 | [OWASP LLM01:2025 Prompt Injection](https://genai.owasp.org/llmrisk/llm01-prompt-injection/), “Prevention and Mitigation Strategies” | Tách nội dung không tin cậy, least privilege, kiểm định input/output, giới hạn của biện pháp phòng vệ |
| S6 | [llama.cpp — GBNF Guide](https://raw.githubusercontent.com/ggml-org/llama.cpp/master/grammars/README.md), “JSON Schemas → GBNF”, “known limitations” | Ràng buộc output, hỗ trợ subset JSON Schema và các giới hạn; không coi grammar là kiểm định nội dung |
| S7 | [ggml-org/llama.cpp](https://github.com/ggml-org/llama.cpp), “Description”, “Quick start”, “Documentation” | Runtime inference local và API server; tiêu chí RAM/latency là phép đo cần thực hiện của dự án |
| S8 | [Vaswani et al., Attention Is All You Need](https://arxiv.org/abs/1706.03762v7), abstract, v7 (2023) | Nền Transformer dựa trên attention, khác recurrence/convolution; đây không phải định nghĩa đầy đủ mọi LLM hiện đại |
| S9 | [Hugging Face TRL — SFT Trainer](https://huggingface.co/docs/trl/en/sft_trainer), bản trang trả về v1.20.0; “Expected dataset type”, “Looking deeper”, “Label shifting and masking” | Conversation/prompt-completion, tokenization, objective SFT và masking; data rights/leakage là yêu cầu dự án |
| S10 | [Hugging Face PEFT — LoRA](https://huggingface.co/docs/peft/main/en/conceptual_guides/lora), “LoRA”, “Common LoRA parameters” | Frozen base, low-rank updates, rank/target modules, adapter; URL stable ban đầu trả trang không tồn tại, đã dùng trang `main` có nội dung |
| S11 | [Hugging Face Transformers — Tool use](https://huggingface.co/docs/transformers/en/chat_extras), bản trang trả về v5.27.0; “Passing tools”, “Tool-calling Example” | Tool schema, xử lý request và trả kết quả; ứng dụng mới là bên thực thi tool |

Nguồn nội bộ bổ sung: [yêu cầu dự án](project_requirements.md),
[quy tắc phát triển](../AGENTS.md), [spec identity/provenance](superpowers/specs/database-knowledge-base-design.md).
Nguồn nội bộ chỉ hỗ trợ ràng buộc ứng dụng, không được coi là taxonomy quốc tế.

## Trạng thái quyết định

Chủ dự án đã giao rà soát và thêm các mục phù hợp 1–11 bằng namespace riêng.
Kết quả: giữ 11 mục sau khi thu hẹp ranh giới, nguồn/provenance nằm trong
[manifest r3](../data/manifests/phase1-taxonomy-r3.json). Đây không phải bằng
chứng năng lực người dùng hoặc exact mapping sang ESCO/O*NET.

**12–16 vẫn chờ duyệt**, không thuộc taxonomy. Chưa có prerequisite mới,
chưa nhập DB hoặc triển khai thêm tính năng MVP.
