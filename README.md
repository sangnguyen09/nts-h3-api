# nts-h3-api

API tạo video kèm tiếng bằng model **MiniMax H3**, chạy ngay trên máy của bạn (card NVIDIA từ 24 GB) hoặc trên máy thuê RunPod. Miễn phí, mã nguồn mở theo giấy phép GPL-3.0. Dùng kèm app NTSVideoMaker, hoặc gọi thẳng qua HTTP.

> **English:** a self-hosted HTTP API for the MiniMax H3 video model (text-, image- and reference-to-video with audio). It drives a private ComfyUI on a local NVIDIA GPU (24 GB+) or a RunPod pod, ships a one-command Windows installer, normalises prompts to H3's format, chains clips seamlessly (PrefixStream), and re-shoots an existing clip from a second camera angle. Free software under GPL-3.0. Documentation is in Vietnamese. If you rent GPUs, you can support the project by signing up for RunPod via [this referral link](https://runpod.io?ref=pelmuii5): after your first $10 deposit RunPod gives you a one-time $5–500 credit.

## Làm được gì
- Tạo video kèm tiếng: từ chữ (`t2v`), từ ảnh khung đầu và khung cuối (`i2v`), từ ảnh, video, giọng tham chiếu (`r2v`). Dài 4–15 giây; cỡ 480p, 768p, 1080p.
- Ba chế độ, thêm một chế độ thử nghiệm:
  - **Nhanh**: 8 bước, để thử ý, xem diễn xuất;
  - **Đẹp**: vẽ hai chặng (SelfLift), tới 1080p;
  - **Chi tiết cao**: model trộn PRISM, da và chi tiết thật hơn, chỉ nhận ảnh tham chiếu;
  - **Singularity V3** (thử nghiệm): hiệu ứng có phần mạnh hơn, hợp clip ngắn ít góc máy, chỉ nhận ảnh tham chiếu, chưa có trên máy thuê.
- Nối tiếp video thành cảnh dài liền mạch (`continue_from`).
- Góc máy khác cho clip có sẵn (`source_clip`): đưa vào một cú quay, nhận lại đúng khoảnh khắc đó từ chỗ đặt máy khác, cùng động tác, cùng tiếng. Chưa có trên máy thuê (gói 0.2.2).
- Bốn kiểu phim gắn sẵn LoRA (tệp nhỏ gắn thêm để đổi phong cách): người thật, hoạt hình 3D, hoạt hình 3D Trung Quốc, hành động.
- Một hàng chờ, mỗi lúc làm một video; hủy được; gửi trùng không tạo hai việc.
- Tự chặn lời dẫn có cảnh tình dục, khỏa thân, xâm hại trẻ em, tuyên truyền khủng bố, giả mạo người thật.

## Máy cần có
- Windows 10/11 64-bit (bộ cài một lệnh), hoặc Linux (cài tay, chưa thử bộ cài).
- Card NVIDIA từ 24 GB, driver hỗ trợ CUDA 13.0.
- RAM từ 64 GB (ComfyUI giữ khoảng 43 GB sau mỗi video).
- Ổ trống khoảng 65 GB (card RTX 50xx) hoặc 75 GB (card đời trước); thêm 20 GB nếu dùng chế độ Chi tiết cao, thêm 21 GB nếu dùng Singularity V3.

## Cài trên Windows bằng một lệnh
1. Tải kho này (nút **Code**, **Download ZIP**), giải nén vào thư mục không dấu, ví dụ `D:\nts-h3`.
2. Mở PowerShell trong thư mục đó.
3. Chạy lệnh:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\cai-dat.ps1
   ```

Bộ cài tự tải uv, Python 3.12, ComfyUI, các bộ nút, thư viện và model theo card, rồi tạo khóa API. Mọi thứ nằm trong thư mục cài; xóa thư mục là gỡ sạch. Hướng dẫn đầy đủ, tùy chọn, cách xử lý lỗi: [docs/CAI-DAT-KHACH.md](docs/CAI-DAT-KHACH.md).

## Cài trên Linux
1. Cài [uv](https://github.com/astral-sh/uv), `ffmpeg`, driver NVIDIA.
2. Tạo môi trường Python trong thư mục kho:
   ```bash
   uv venv --python 3.12 .venv
   ```
3. Chạy bộ cài (cùng phần việc với bản Windows, chưa thử trên Linux):
   ```bash
   .venv/bin/python chay.py cai
   ```
4. Bật máy:
   ```bash
   .venv/bin/python chay.py
   ```

## Bật máy và gọi thử
1. Bật: `python chay.py` bằng Python trong `.venv` (app NTSVideoMaker tự bật bằng tệp này).
2. Mở `http://127.0.0.1:8600/v1/health`, thấy `"ok": true` là máy đã chạy.
3. Khóa API nằm ở mục `khoa` trong `cau-hinh.json`. Muốn đổi khóa: `python chay.py khoa`.
4. Đặt một video:
   ```bash
   curl -X POST http://127.0.0.1:8600/v1/videos -H "Authorization: Bearer <khóa>" -H "Content-Type: application/json" -d '{"prompt": "A fluffy orange kitten chases a falling leaf across a sunny courtyard.", "quality": "nhanh", "resolution": "480p", "seconds": 5}'
   ```
5. Hỏi trạng thái bằng `GET /v1/videos/<id>` tới khi `status` là `succeeded`.
6. Tải video bằng `GET /v1/videos/<id>/content`.

Đường gọi, tham số, mã lỗi: [docs/API.md](docs/API.md). Cách viết lời dẫn cho H3: [docs/VIET-PROMPT-H3.md](docs/VIET-PROMPT-H3.md).

### Cấu hình
`cau-hinh.json` ở thư mục kho. Bộ cài ghi sẵn; cài tay thì tự ghi, ví dụ:
```json
{
 "comfy": "D:/nts-h3/comfy/ComfyUI",
 "comfy_python": "D:/nts-h3/.venv/Scripts/python.exe",
 "models": ["D:/nts-h3/comfy/models"]
}
```
Mục nào cũng ghi đè được bằng biến môi trường `H3_<TÊN VIẾT HOA>`, ví dụ `H3_KHOA`. Danh sách đủ ở `h3api/cau_hinh.py`. API chỉ nghe `127.0.0.1`; mở ra mạng thì khóa phải dài từ 32 ký tự.

## Dùng trong app NTSVideoMaker
1. Mở **Cấu hình AI**, kéo tới mục **Video**, chọn **Cấu hình Key Riêng**.
2. Bấm **MiniMax H3 (máy này)**.
3. Đọc điều khoản rồi đánh dấu đồng ý.
4. Dán đường dẫn thư mục cài vào ô **Thư mục cài máy H3**.
5. Bấm **Lưu và bật máy**.

App tự lấy khóa trong `cau-hinh.json` và tự bật máy khi bạn tạo video. Rảnh 10 phút thì máy tự trả card đồ họa (`tra_card_phut`).

## Chạy trên máy thuê RunPod
Chưa có tài khoản RunPod? [Đăng ký qua link giới thiệu](https://runpod.io?ref=pelmuii5): nạp lần đầu 10 USD thì RunPod tặng một lần 5–500 USD tín dụng, và bạn ủng hộ được dự án (xem mục «Ủng hộ dự án»).

App NTSVideoMaker thuê máy khi bạn bấm Bật, chạy gói dựng sẵn `ghcr.io/sangnguyen09/nts-h3-api:0.2.2` (từ `cloud/Dockerfile`), máy rảnh thì tự tắt và tự xóa. Chi tiết, giá, cách dựng gói: [docs/MAY-THUE-RUNPOD.md](docs/MAY-THUE-RUNPOD.md).

## Số đo tham khảo (RTX 5090, 32 GB)
Đo ngày 22/12/2026 trên máy Windows 11, 96 GB RAM, model trên ổ NVMe. «Giây máy» tính từ lúc máy bắt đầu làm tới lúc có tệp MP4, model đã nạp sẵn. Khung 16:9, có tiếng.

Video 5 giây từ 2 ảnh và 1 giọng tham chiếu:

| Chế độ | 480p | 768p | 1080p |
|---|---|---|---|
| Nhanh | 22 | 66 | chưa đo |
| Đẹp | 29 | 82 | 219 |
| Chi tiết cao | chưa đo | 86 | 231 |
| Singularity V3 | chưa đo | 85 | 234 |

Chế độ Đẹp, 768p, loại khác:

| Việc | Giây máy |
|---|---|
| Chỉ từ chữ, 5 giây | 47 |
| Từ 2 ảnh và giọng, 10 giây | 201 |
| Từ 2 ảnh và giọng, 15 giây | 374 |
| Từ 4 ảnh và 1 video tham chiếu, 6 giây | 193 |
| Nối tiếp (đè 39 khung; đo 17/12/2026) | khoảng 22 cho mỗi giây video mới |

Góc máy khác cho clip 5 giây, kèm 3 ảnh (đo 25/12/2026): 480p 63, 768p 264, 1080p 735; clip 8 giây ở 480p 148. Không gửi ảnh nền thì thêm khoảng 30%.

- Video đầu tiên sau khi bật máy chậm thêm khoảng 20 giây để nạp model; đổi chế độ chậm thêm 3–8 giây.
- Video dài tốn nhiều hơn theo tỉ lệ: 15 giây mất gấp khoảng 4,5 lần 5 giây.
- Mỗi ô phần lớn là một lượt đo; hai lượt Đẹp 768p lệch nhau 0,5 giây. Card khác, RAM ít hơn hay ổ chậm hơn thì số sẽ khác.

## Đóng gói zip cho người dùng khác
`uv run python cai-dat/dong_goi.py --ra <thư mục ra>` nén phần máy H3 cần lúc chạy, lấy từ bản đã commit, kèm giấy phép MiniMax H3 và tệp NOTICE.

## Kiểm thử
`uv run pytest` (dùng ComfyUI giả, không cần card; cần `ffmpeg`).

## Ủng hộ dự án
nts-h3-api miễn phí. Nếu bạn thuê máy chạy H3, hãy đăng ký RunPod qua [link giới thiệu này](https://runpod.io?ref=pelmuii5):
- **Bạn nhận:** đăng ký qua link rồi nạp lần đầu 10 USD thì RunPod tặng một lần tín dụng (tiền dùng để thuê máy) từ 5 đến 500 USD. Mức cụ thể do RunPod quyết, theo điều kiện của RunPod.
- **Dự án nhận:** một lần tín dụng từ 5 đến 500 USD, cộng tín dụng bằng 3% số tiền bạn thuê máy trong 6 tháng đầu. Khoản này RunPod trả, bạn không phải trả thêm đồng nào.

Theo trang chương trình giới thiệu của RunPod, xem ngày 17/12/2026; RunPod có thể đổi.

## Giấy phép
- **Mã nts-h3-api:** Copyright (C) 2026 NTS Gen AI. Phát hành theo [GNU GPL phiên bản 3](LICENSE). Bạn được dùng, sửa, phát hành lại; bản phát hành lại cũng phải theo GPL-3.0 và kèm mã nguồn.
- **Model MiniMax H3:** theo MiniMax H3 Community License ([giay-phep/MiniMax-H3-LICENSE.txt](giay-phep/MiniMax-H3-LICENSE.txt), [NOTICE](giay-phep/NOTICE.txt)). Không được chạy model hay dùng, chiếu video làm ra ở Mỹ, Liên minh châu Âu, Anh, Hàn Quốc. Doanh thu trên 20 triệu USD một năm phải xin phép MiniMax. Video đăng công khai phải ghi rõ là do AI tạo. Kho này không kèm model; bộ cài tải từ nguồn gốc.
- **Phần mềm bên thứ ba** (ComfyUI, các bộ nút, uv…): [giay-phep/BEN-THU-BA.md](giay-phep/BEN-THU-BA.md).
- Bạn tự chịu trách nhiệm về mọi video bạn làm ra và cách bạn dùng chúng.
