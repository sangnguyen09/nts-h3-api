# Cài máy H3 trên máy của bạn

Máy H3 làm video kèm tiếng bằng model MiniMax H3, chạy ngay trên card đồ họa của bạn, không tốn tiền mỗi video. Bạn dùng nó qua app NTSVideoMaker.

## Máy cần có
- Windows 10 hoặc 11, bản 64-bit.
- Card NVIDIA có từ 24 GB bộ nhớ, ví dụ RTX 4090, RTX 5090. Cài driver NVIDIA mới nhất.
- RAM từ 64 GB.
- Ổ đĩa còn trống:
  - card RTX 50xx: khoảng 65 GB (48 GB model, 15 GB phần mềm);
  - card đời trước (RTX 40xx, RTX 30xx): khoảng 75 GB (58 GB model);
  - chọn thêm chế độ Chi tiết cao: thêm 20 GB;
  - chọn thêm chế độ Singularity V3: thêm 21 GB.
- Mạng ổn định. Lần cài đầu tải khoảng 55–80 GB, mất từ một tới vài giờ tùy mạng.

## Các bước cài
1. Giải nén gói vào một thư mục **không có dấu tiếng Việt**, ví dụ `D:\nts-h3`.
2. Mở thư mục đó. Bấm vào thanh địa chỉ phía trên, gõ `powershell` rồi nhấn Enter. Một cửa sổ PowerShell (cửa sổ gõ lệnh màu xanh hoặc đen) hiện ra, đã đứng sẵn trong thư mục này.
3. Gõ lệnh sau rồi nhấn Enter:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\cai-dat.ps1
   ```
4. Chờ tới khi thấy chữ **XONG**. Bộ cài làm 6 bước và in tiến độ từng bước. Cửa sổ phải để mở tới lúc xong.
5. Mở app NTSVideoMaker. Vào **Cấu hình AI**, kéo tới mục **Video**, chọn **Cấu hình Key Riêng**, rồi bấm **MiniMax H3 (máy này)**.
6. Đọc điều khoản, đánh dấu đồng ý.
7. Dán đường dẫn thư mục cài (ví dụ `D:\nts-h3`) vào ô **Thư mục cài máy H3**.
8. Bấm **Lưu và bật máy**.

Từ đó app tự bật máy H3 khi bạn tạo video. Rảnh 10 phút thì máy tự trả card đồ họa cho chương trình khác.

## Tùy chọn khi cài
Thêm vào cuối lệnh ở bước 3:
- `-ChiTiet`: tải thêm model chế độ **Chi tiết cao** (da và chi tiết thật hơn, chỉ nhận ảnh tham chiếu).
- `-SingularityV3`: tải thêm model chế độ **Singularity V3** (thử nghiệm: hiệu ứng có phần mạnh hơn, hợp clip ngắn, chỉ nhận ảnh tham chiếu).
- `-Models E:\h3-models`: để model ở ổ khác khi ổ đang cài không đủ chỗ.
- `-CoSan E:\models-cu`: thư mục đã có sẵn model MiniMax H3 (ví dụ của ComfyUI cũ). Tệp đúng cỡ ở đó thì không tải lại.

Ví dụ:
```powershell
powershell -ExecutionPolicy Bypass -File .\cai-dat.ps1 -ChiTiet -Models E:\h3-models
```

## Khi cài bị dừng giữa chừng
- Chạy lại đúng lệnh ở bước 3. Phần đã xong được bỏ qua, tệp tải dở được tải tiếp.
- «Không thấy card NVIDIA»: cài driver NVIDIA mới nhất từ nvidia.com rồi chạy lại.
- «PyTorch không thấy card NVIDIA»: driver cũ quá. Cập nhật driver rồi chạy lại.
- «Đường dẫn thư mục cài có chữ có dấu»: chép cả thư mục sang chỗ không dấu rồi chạy lại.
- «Ổ … còn … GB»: dọn ổ, hoặc thêm `-Models <thư mục ở ổ khác>`.

## Gỡ cài
1. Trong app, bấm **Tắt máy** ở mục MiniMax H3.
2. Xóa cả thư mục cài. Mọi thứ máy H3 dùng (Python, thư viện, model mặc định) đều nằm trong thư mục này.

## Điều cần biết
- Máy không đủ card 24 GB: thuê máy RunPod ngay trong app NTSVideoMaker. Đăng ký RunPod qua [link giới thiệu](https://runpod.io?ref=pelmuii5): nạp lần đầu 10 USD thì RunPod tặng một lần 5–500 USD tín dụng, và bạn ủng hộ được dự án mà không phải trả thêm.
- Bạn tự chịu trách nhiệm về mọi video bạn làm ra và cách bạn dùng chúng.
- Giấy phép MiniMax H3 cấm chạy model và cấm dùng, chiếu video làm ra ở Mỹ, Liên minh châu Âu, Anh, Hàn Quốc. Video đăng công khai phải ghi rõ là do AI tạo. Bản đầy đủ ở thư mục `giay-phep`.
- Máy H3 tự chặn lời dẫn có cảnh tình dục, khỏa thân, xâm hại trẻ em, tuyên truyền khủng bố, giả mạo người thật.
