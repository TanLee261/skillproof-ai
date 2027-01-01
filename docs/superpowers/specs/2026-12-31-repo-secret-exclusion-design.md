# Loại secret khỏi dữ liệu code chờ index

**Trạng thái:** Feature Spec đã được người dùng duyệt. Người dùng đã chọn loại toàn bộ chunk
thay vì che secret rồi giữ chunk. Phạm vi COMPLEX, Phase 3.

## Mục tiêu và hiện trạng

`repo_code_chunks` chứa code thô bất biến, trạng thái `pending_secret_review`.
Snapshot và source thuộc profile scope, có checksum và commit đã pin.
Chưa có private hybrid index. Feature này tạo tập chunk đủ điều kiện cho
consumer index tương lai, không triển khai embedding/BM25 hoặc publish index.

Theo REQ-03/05/12, code repository không được thực thi; không gửi nội dung
ra mạng; locator và scope phải được giữ. Không coi quét không có finding là
bảo đảm tuyệt đối không có secret.

## Phương án đã chọn

1. **Loại chunk:** finding có khoảng dòng loại mọi chunk giao khoảng đó,
   bao gồm class/function bao ngoài và method lồng nhau. Giữ text của chunk
   được nhận nguyên vẹn. Người dùng đã chọn phương án này.
2. Che chuỗi secret rồi index chunk: giữ thêm bằng chứng nhưng có nguy cơ
   sót thông tin và làm sai nội dung citation. Không chọn.

## Bộ phát hiện đề xuất

- Dùng Gitleaks local, không tự viết một bộ regex nhỏ rồi coi là bộ dò đầy
  đủ. Pin phiên bản executable, checksum binary và hash cấu hình/rules trong
  implementation plan trước triển khai. Dùng bản phát hành hỗ trợ macOS ARM64,
  kiểm license; không tự cài global hoặc tải công cụ trước khi plan được duyệt.
  Hiện `gitleaks` chưa có trong PATH.
- Quét bytes toàn file đã kiểm hash, không chỉ text chunk: finding ngoài
  function vẫn được ghi nhận và secret nhiều dòng không bị cắt mất ngữ cảnh.
  Kiểm các trường text sẽ đi vào index (tên chunk, đường dẫn) bằng policy
  tương ứng; không mặc định metadata là an toàn.
- Cấu hình do ứng dụng quản lý; không đọc config/ignore của repository,
  không cho comment `gitleaks:allow` hay allowlist do nguồn cung cấp tắt dò.
  Các mẫu thử thuộc tests của ứng dụng, không trở thành allowlist production.
- Kiểm token có định dạng provider, credential được gán trong code/config,
  private-key block và URL có credentials. Rules/version quyết định phạm vi
  phát hiện; bộ test dùng giá trị giả, không dùng secret thật.
- Có denylist cho file credential nhạy cảm như `.env`, private-key và credential
  config: file bị deny loại toàn bộ chunk dù regex không có finding. Không đọc
  lại file đã bị loại ở inventory hoặc mở rộng tập file của snapshot.
- Chạy subprocess không shell, giới hạn thời gian/kích thước output và input.
  File tạm nếu cần nằm trong private root, quyền 0700/0600, dùng tên opaque
  do server sinh; dọn đúng artifact của attempt sau thành công/lỗi.
  Tắt telemetry/network và không thực thi code repo.

## Quy tắc quyết định

- Finding với dòng `[start,end]` loại chunk nếu
  `chunk.start <= end AND chunk.end >= start`.
- Finding có vị trí không hợp lệ hoặc không ánh xạ được: không coi là sạch;
  chặn toàn file, hoặc toàn lượt nếu không xác định được file.
- File bị deny hoặc metadata nhạy cảm: loại toàn file khỏi tập chunk index.
- Source blocked, sai scope/snapshot/hash, chunk text/locator không khớp bytes:
  từ chối cấp dữ liệu. Chỉ nhận source Python hợp lệ có chunk truy vết được.
- Thiếu binary, sai version/config, timeout, process lỗi hoặc report sai:
  trạng thái lỗi và **không trả tập đủ điều kiện** cho lượt đó.
  Không fallback bỏ kiểm tra; không tái dùng kết quả của phiên bản policy khác.
- Chunk sạch còn lại được nhận dù chunk bao ngoài bị loại; không ghép đoạn,
  không cắt sửa text và không tự nâng trạng thái snapshot partial thành complete.
- Nếu tất cả chunk bị loại: trả tập rỗng với tổng số bị loại rõ ràng,
  không kết luận người dùng thiếu kỹ năng.

## Lưu kết quả và cổng đọc

- Thêm bản ghi review bất biến theo scope, snapshot, input digest, chunker
  version và fingerprint detector/policy. Raw source/chunk không đổi.
- Mỗi quyết định gắn typed FK tới raw chunk cùng scope/snapshot và review,
  gồm accepted/excluded cùng mã lý do; finding lưu source ID, rule ID, dòng.
  Không lưu match, secret, excerpt, stdout/stderr hay report thô vào DB/log.
- Digest đầu vào bao phủ danh sách source/hash và chunk/locator/text để
  kết quả không được dùng lại trên nội dung khác. Retry cùng đầu vào/policy
  không nhân đôi bản review hoàn chỉnh. Review lỗi không được dùng như review
  sạch; lưu mã lỗi an toàn nếu có lưu attempt.
- Service cấp chunk cho index chỉ nhận profile ID, snapshot ID và review ID
  cụ thể; kiểm active scope, quyền source hiện tại, fingerprint và toàn vẹn
  bytes/locator trước khi trả **chỉ chunk accepted**. Không có fallback truy vấn
  trực tiếp bảng raw. Chặn đọc khi profile deleting hoặc source blocked.
- Phase 4 phải dùng cổng này cho mọi code-index build và pin review/policy
  trong build. Task hiện tại không tạo `IndexVersion`, vector hoặc HTTP route;
  không tuyên bố đã kiểm thử một pipeline retrieval chưa tồn tại.

## Kiểm thử nghiệm thu

- Detector thật với input synthetic: token/provider, credential assignment,
  private key nhiều dòng, URL credential; ca sạch như đọc biến môi trường.
- Secret trong method loại method và class bao ngoài; method sạch khác vẫn
  được nhận; ca decorator, nested function, CRLF, Unicode, biên dòng inclusive.
- Finding ngoài chunk, metadata nhạy cảm, file denylist, comment/config
  suppression của nguồn và finding thiếu/vượt khoảng dòng.
- Thiếu executable, version mismatch, timeout, malformed report và exit code
  lỗi không cấp chunk; phân biệt exit code finding với lỗi công cụ.
- Cùng snapshot ở hai profile không dùng chéo review; policy đổi không dùng
  review cũ; source bị blocked/tampered sau review bị chặn; retry idempotent.
- Assert secret giả không có trong error/log/kết quả review; toàn bộ chunk
  excluded không lọt qua cổng đọc, kể cả chồng lấp; raw chunk không bị sửa.
- Migration upgrade/downgrade và backend/evaluation regression trên DB
  disposable. Chỉ đánh dấu roadmap sau khi detector thật và integration pass.

## Giới hạn

Không đảm bảo phát hiện mọi secret tùy ý/obfuscation hoặc toàn bộ PII. Không
thu hồi credential, xóa raw snapshot, làm API/job/UI hoặc hybrid retrieval.
Pin version/rules và test contract sẽ được cụ thể hóa trong implementation
plan. Chỉ cập nhật checkbox tiến độ trong plan theo yêu cầu người dùng,
không thêm báo cáo thực thi vào plan.
