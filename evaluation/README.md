# Evaluation — rubric, mẫu đánh giá và smoke test

## Bộ khởi đầu Phase 1

- [Rubric starter-v1](rubric.md): extraction, retrieval, E0–E3, citation,
  roadmap và abstention.
- [Protocol](protocol.md): gán nhãn, người review, bất đồng, split và freeze.
- [Template JSON](templates/annotation.json): copy, điền và xóa instructions.
- [18 ca giả lập](fixtures/starter-cases.jsonl) và
  [manifest draft](manifests/starter-v1.json): 12 dev, 6 test minh họa,
  không giao profile/repo lineage giữa hai split.
- [Pilot nhãn repo Phase 3](manifests/phase3-repo-evidence-pilot.json) có
  [4 case dev](fixtures/phase3-repo-evidence-pilot.jsonl): E2 config-only,
  hai E3 logic code, E0 giới hạn trong snapshot chọn lọc. Theo
  [biên bản duyệt từng case](reviews/phase3-repo-evidence-pilot-owner-review.json),
  cả 4 case đã được owner duyệt sau khi `p3-ev-03` sửa locator. Chỉ áp dụng
  trạng thái đã duyệt khi checksum của
  từng case và rubric khớp biên bản; pilot chưa phải gold. Kiểm locator/checksum
  nguồn trên snapshot local trong `data/repositories/phase3-fixtures-v1`
  (không được commit).

Chủ dự án đã rà soát và duyệt rubric cùng 18 nhãn do AI soạn; xem
[biên bản duyệt](reviews/starter-v1-owner-approval.json). Trạng thái hiện tại
là `reviewed` theo biên bản có checksum; `annotation` trong JSONL giữ lịch sử
lúc soạn nhãn (cách áp dụng tại [protocol](protocol.md#ghi-nhận-duyệt-starter-v1)).
Test minh họa công khai chưa freeze và không phải gold holdout nghiệm thu. Bộ này chuẩn bị dữ liệu
đánh giá; benchmark sản phẩm **Not Run**, D5/D6 còn mở.
Nguồn/ngưỡng: [yêu cầu](../docs/project_requirements.md).

## BGE-M3 / pgvector — smoke test local

## Phạm vi và kết quả thực tế

Đã chạy ngày 2026-12-26 trên macOS 15.7 ARM64, Python 3.13.5, RAM vật lý
16 GiB; Docker stack local đang chạy. Không dùng CV/JD hoặc repository thật.

| Hạng mục | Kết quả |
|---|---|
| Model | `BAAI/bge-m3` |
| Revision | `5617a9f61b028005a4858fdac845db406aefb181` |
| Runtime | PyTorch 2.10.0, Transformers 4.57.3; CPU float32, 4 threads |
| Input | 3 câu giả lập Anh/Việt; batch 1, giới hạn 128 token, không phải test chuỗi dài |
| Pooling | CLS + L2 normalization theo cấu hình upstream |
| Output | 3 × 1024, hữu hạn, chuẩn L2 đạt kiểm tra |
| Tải model + load lần đầu | 59,334 giây; gồm mạng/cache, không phải latency inference |
| Encode đầu tiên, cả 3 câu | 0,633 giây |
| Encode warm, cả 3 câu, 3 lượt | 0,421 / 0,428 / 0,426 giây |
| Peak RSS tiến trình | 1.989.410.816 byte ≈ 1,853 GiB |
| PostgreSQL / pgvector | `vector(1024)` insert/read, cosine self-match distance 0; pgvector 0.8.7 |
| Sai kích thước | Vector 1023 chiều bị database từ chối |
| Dữ liệu test DB | Bảng tạm, tự drop; kiểm tra sau chạy không còn `bge_smoke` |
| Unit test validator | 3 test đạt: hợp lệ, sai shape/norm, NaN/Inf |
| Dependency consistency | `pip check` đạt |

Peak RSS dùng `resource.getrusage(RUSAGE_SELF).ru_maxrss`; trên macOS đơn vị
gốc là byte. Đây là peak của **một tiến trình Python**, không phải tổng RAM
hệ thống/Docker, GPU/MPS, swap hoặc workload đầy đủ. Con số thấp hơn mốc tham
chiếu 12 GiB cho máy 16 GiB trong brief, nhưng **không chứng minh đạt mục tiêu
RAM toàn hệ thống**. Chưa đo BGE-M3 ở 8192 token, batch lớn, corpus 10.000 chunk,
P95, Recall hoặc chất lượng retrieval.

## Tái chạy

Từ root project, cần Docker stack và `.env` local đã thiết lập. Cài công cụ
trong môi trường riêng, không thêm torch/model vào backend image:

```sh
python3 -m venv evaluation/.venv
evaluation/.venv/bin/python -m pip install -r evaluation/requirements-smoke.txt
PYTHONPATH=evaluation evaluation/.venv/bin/python -m unittest discover -s evaluation/tests -v
evaluation/.venv/bin/python evaluation/smoke_bge_m3.py
```

Script đọc thông tin DB từ `.env` (biến shell ưu tiên), không in credential.
Report JSON mặc định tại `evaluation/results/bge-m3-smoke.json` và có thể bị
ghi đè khi tái chạy; bảng trên giữ số đo lần đầu. Đây là artifact local bị Git
bỏ qua; tài liệu này là bản tóm tắt được theo dõi.

Model cache tại `data/models/huggingface/`, môi trường `evaluation/.venv/` và
report local đều bị Git bỏ qua. Lần đầu cần mạng và vài GB dung lượng;
lần sau dùng cache. Các dependency chính được pin, dependency gián tiếp chưa
lock nên không cam kết tái lập bit-for-bit.

## Nguồn và an toàn model

- [Model card tại revision đã dùng](https://huggingface.co/BAAI/bge-m3/blob/5617a9f61b028005a4858fdac845db406aefb181/README.md)
  khai báo giấy phép **MIT**, dense dimension 1024 và hỗ trợ Transformers.
- [Pooling config](https://huggingface.co/BAAI/bge-m3/blob/5617a9f61b028005a4858fdac845db406aefb181/1_Pooling/config.json)
  chỉ định CLS, không mean pooling.
- Không chạy remote custom model code (`trust_remote_code=False`).
  Revision này chỉ có trọng số `.bin`, dùng Torch 2.10 với
  `weights_only=True`, không vô hiệu cơ chế giới hạn pickle.
- Tắt Hugging Face telemetry; chỉ tải model và xử lý các câu giả lập trong
  script tại local. Không gửi private CV/code lên dịch vụ inference.
- SQL dùng parameter binding và bảng tạm `ON COMMIT DROP`; không tạo bảng
  nghiệp vụ hoặc lưu embedding lâu dài.
