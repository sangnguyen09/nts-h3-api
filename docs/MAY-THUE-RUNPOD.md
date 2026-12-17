# Chạy nts-h3-api trên máy thuê RunPod

Chưa có tài khoản RunPod: [đăng ký qua link giới thiệu](https://runpod.io?ref=pelmuii5). Nạp lần đầu 10 USD thì RunPod tặng một lần 5–500 USD tín dụng; dự án cũng nhận phần thưởng giới thiệu do RunPod trả, bạn không phải trả thêm.

Tra tài liệu RunPod ngày 16/12/2026. Nguồn chính: `https://api.runpod.io/v2/openapi.json`, `https://docs.runpod.io`.

## Cách chạy
1. App NTSVideoMaker thuê máy bằng API v2 của RunPod (`src-tauri/src/h3_cloud.rs` bên app). Chỉ thuê khi người dùng bấm Bật.
2. Máy chạy gói `cloud/Dockerfile`: ComfyUI, bộ nút YCNodes, mã nguồn `h3api`. Gói không có model, khóa. Cấu hình đọc thẳng từ `config/*.json` trong gói.
3. Khi bật, `h3api/may_thue.py` làm ba việc:
   - kiểm vùng: vùng thuộc nước giấy phép cấm (Mỹ, Liên minh châu Âu, Anh, Hàn Quốc và lãnh thổ của họ) thì thoát. Mọi vùng khác được chạy;
   - tải SelfLift đúng bản: bộ này không ghi giấy phép nên không được đóng kèm;
   - card trước đời Blackwell thì đổi sang bộ đọc chữ int8.
4. Model còn thiếu thì tải ngầm vào ổ chung toàn cầu, gắn ở `/mnt/h3`. `GET /v1/health` báo phần trăm tải; trong lúc tải, `POST /v1/videos` trả 503 `MODELS_DOWNLOADING`.
5. Rảnh quá `H3_TU_THOAT_PHUT` phút thì API thoát. App tạo máy với `restarts {"policy":"NEVER","terminateOnExit":true}`, nên RunPod xóa máy theo.

## Biến môi trường trong gói
| Biến | Mặc định trong gói | Ý nghĩa |
|---|---|---|
| `H3_KHOA` | app tạo mới cho từng máy, 48 ký tự | khóa gọi API |
| `H3_TU_THOAT_PHUT` | 10 | rảnh bao lâu thì tắt hẳn |
| `H3_TAI_MODEL` | 1 | tự tải model thiếu |
| `H3_MODELS` | `/mnt/h3/models` | nơi giữ model |
| `H3_BO_DOC_CHU` | trống | đổi bộ đọc chữ; trống thì tự chọn theo card |
| `H3_DIA_CHI_CONG_KHAI` | `https://<pod>-8600.proxy.runpod.net` | địa chỉ trong đường tải video |
| `H3_CHUA_CARD_GB` | 0,5 | bộ nhớ card chừa lại |
| `H3_GIAI_MA` | trống | bộ giải mã hình: `sol`, `goc` (ép cả hai chế độ); trống thì Đẹp dùng bộ gốc, Nhanh dùng Sol |

## Gói đã đăng
`ghcr.io/sangnguyen09/nts-h3-api:0.2.0` (mã băm `sha256:9069282487e0523b5cc02ad9d2ddffa90c8c48ff9163d18254cccbbf7df46e3a`), công khai trên ghcr.io, dựng từ mã nguồn kho này. App NTSVideoMaker ghim đúng mã băm đó (`IMAGE` trong `src-tauri/src/h3_cloud.rs`). Đăng bản mới thì đổi cả tên lẫn mã băm bên app.

## Dựng và thử gói ở máy nhà
```
docker build -f cloud/Dockerfile -t nts-h3-api:<bản> .
docker run --rm --gpus all -p 127.0.0.1:8650:8600 -e RUNPOD_POD_ID=thu -e RUNPOD_DC_ID=EUR-IS-1 -e H3_KHOA=<48 ký tự> -e H3_DIA_CHI_CONG_KHAI=http://127.0.0.1:8650 -v <thư mục models>:/mnt/h3/models:ro nts-h3-api:<bản>
```
- Chạy lệnh trên bằng PowerShell, đừng dùng Git Bash: Git Bash tự đổi các đường dẫn bắt đầu bằng `/` (như `/mnt/h3/models`) thành đường dẫn Windows, gói không thấy model và tải lại cả 68 GB vào ổ của Docker. Model nằm ở hai thư mục thì gắn cả hai và đặt `-e H3_MODELS=/mnt/h3/models:/mnt/h3/models2`.
- Gói 0.2.0: 7,4 GB khi bung, 3,6 GB khi nén (cỡ đi qua mạng). Docker Desktop báo lớn hơn vì đếm cả bản nén cất kèm. Từ 17/12/2026 gói chép thẳng mã nguồn `h3api`, `config`, `chay.py` vào `/opt/nts-h3` (không dịch Nuitka nữa); dựng lại và chạy thử đạt cùng ngày: video 480p 5 giây 111 giây máy (lần đầu, gồm nạp model từ ổ Windows), Docker Desktop báo 11,15 GB (gói dịch cũ 11,03 GB).
- Đã làm gọn: không có giao diện web, mẫu quy trình, tài liệu của ComfyUI (ComfyUI chạy với `--front-end-root` trỏ vào thư mục trống; nhật ký báo thiếu `comfyui-workflow-templates` là bình thường); ffmpeg bản đóng sẵn một tệp thay bản Debian (bản Debian kéo theo mesa, llvm); không có git (SelfLift tải bằng curl, kiểm bằng `ma_noi_dung`).
- Phần nặng không bỏ được: thư viện CUDA 3,2 GB, PyTorch 1,2 GB, Triton 0,9 GB.
- PyTorch 2.14.1 chỉ có bản Linux dựng cho CUDA 13.0, nên app xin máy `minCudaVersion 13.0`.

## Đăng gói
- Kho gói GitHub (ghcr.io): gói công khai được lưu và tải miễn phí («currently free», GitHub hứa báo trước một tháng nếu đổi). Gói riêng tư trên tài khoản miễn phí chỉ có 500 MB.
- Giới hạn: mỗi lớp tối đa 10 GB, mỗi lần đẩy một lớp tối đa 10 phút. Lớp PyTorch khoảng 3 GB khi nén: mạng tải lên 8–9 MB/giây thì phải đẩy từng lớp một (`max-concurrent-uploads` = 1).
- Docker Hub giới hạn 100 lượt tải mỗi 6 giờ cho mỗi địa chỉ mạng khi không đăng nhập; máy RunPod dùng chung địa chỉ nên dễ chạm. Dùng ghcr.io.

## Sự thật về RunPod cần nhớ
- REST v1 (`rest.runpod.io`) đã ngừng từ 15/11/2026. Dùng `https://api.runpod.io/v2/...`, đầu `Authorization: Bearer`.
- Vùng: RunPod không ghi quốc gia trong mã vùng (dạng `EUR-IS-1`, `OC-AU-1`, `US-TX-3`) nhưng danh mục card lọc được theo nước (`countryCodes`). App hỏi hai lần, một lần mọi vùng, một lần riêng các nước bị cấm, rồi bỏ những vùng ở lần sau; hỏng lần sau thì không thuê. Gói chặn thêm theo mã vùng.
- Người dùng tự chọn máy trong danh sách đang còn (loại card, vùng, giá), hoặc để app tự chọn máy rẻ nhất.
- Mỗi lần tạo máy chỉ xin được một loại card. Hết card trả 400, chỉ có câu chữ, không có mã riêng. Phải thử lần lượt từng cặp card và vùng.
- Thiếu tiền trả 402: phải đủ tiền chạy 1 giờ. Thiếu quyền trả 403. Gửi kèm `Idempotency-Key` thì gửi trùng không tạo máy thứ hai.
- `stopAt` (Beta từ 09/12/2026) chỉ DỪNG máy, không xóa. Máy dừng mà không có ổ riêng thì không tốn tiền. App gia hạn 60 phút, mỗi 10 phút một lần.
- Ổ chung toàn cầu: 100 GB đầu miễn phí, không gắn với vùng. Ổ mạng gắn vùng thì 0,07–0,09 USD/GB/tháng, không có phần miễn phí.
- Lớp chuyển tiếp HTTPS `https://<pod>-<cổng>.proxy.runpod.net` cắt sau 100 giây chờ trả lời. API trả lời ngay rồi để app hỏi lại.
- Giá Secure ngày 11/12/2026: RTX 5090 1,39; L40S 1,09; RTX 4090 0,89; RTX PRO 6000 2,69 USD/giờ.
- Quyền khóa cần: `pods:read`, `pods:write`, `catalog:read`, `volumes:read`, `volumes:write`.

## Ổ chung toàn cầu chỉ để model
- Tài liệu RunPod: ổ chung toàn cầu không giữ quyền chạy của tệp, không khóa tệp, không đổi tên nguyên khối. Môi trường Python (PyTorch, ComfyUI) đặt ở đó thì không chạy được, nên chúng nằm trong gói Docker.
- Vì không đổi tên nguyên khối được, máy thuê tải model thẳng vào tên cuối (`tai(..., truc_tiep=True)`). Tệp dở dang thiếu cỡ nên vẫn bị coi là thiếu và tải tiếp.
- Đọc và ghi trên ổ này tính phí theo số lần gọi; đọc model vài chục GB mỗi lần bật chỉ tốn vài xu.

## Bộ nhớ máy
- Đo trong gói trên RTX 5090 ở nhà (16/12/2026): ComfyUI giữ 43 GB RAM sau một video Nhanh 480p.
- Máy RTX 5090 mặc định trên RunPod chỉ có 35 GB RAM, nên app xin `minRamPerGpu 60`. L40S mặc định 94 GB.

## Chưa kiểm được (cần chạy thật)
- Tốc độ đọc model từ ổ chung toàn cầu.
- Lớp chuyển tiếp nhận tệp gửi lên lớn tới đâu.
- Có đủ máy RTX 5090 từ 60 GB RAM ở các vùng được phép không.
- Thời gian kéo gói 12,6 GB lần đầu.
