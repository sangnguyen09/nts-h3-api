# Phần mềm của bên thứ ba trong gói này

| Phần | Giấy phép | Nguồn | Ghi chú |
|---|---|---|---|
| ComfyUI | GPL-3.0 | https://github.com/comfyanonymous/ComfyUI, bản 82994d9cb928d3d88cbf1c0e02d87a715aca6398 | Mã nguồn nằm nguyên ở /opt/ComfyUI, kèm LICENSE. nts-h3-api chạy ComfyUI như một chương trình riêng, gọi qua HTTP. |
| ComfyUI-MiniMaxH3-PrefixStream | MIT | https://github.com/knoic/ComfyUI-MiniMaxH3-PrefixStream, bản a14a063589a0fe906be7bd9d8720f9d4c485fe74 | Nối tiếp video bằng latent. Kèm LICENSE; bỏ ảnh minh họa, kiểm thử, quy trình mẫu. |
| ComfyUI-YCNodes-MiniMax-H3 | MIT | https://github.com/yichengup/ComfyUI-YCNodes-MiniMax-H3, bản efbe83f69ffa97a251a575ce42edc7bf8005da0c | Kèm LICENSE trong thư mục nút. |
| ComfyUI-H3AltAngle | MIT | https://github.com/CCpt5/ComfyUI-H3AltAngle, bản 874e803 | Chức năng góc máy khác: mẹo chia đôi khung của siraxe (Banodoco), theo bản nút của CCpt5; nút `NtsH3DatGoc` trong `comfy-nut/nts-h3-noi/goc_may.py` viết lại từ đó, không kèm mã gốc. |
| comfyui-SelfLift | Không ghi giấy phép | https://github.com/facok/comfyui-SelfLift, bản 835c3cf7919410f71f414688f049c6ca497789d0 | Không đóng kèm. Máy tự tải từ nguồn gốc mỗi lần bật. |
| FFmpeg (ffmpeg, ffprobe đóng sẵn một tệp) | GPL | https://ffmpeg.org, bản dựng https://github.com/wader/static-ffmpeg, ảnh mwader/static-ffmpeg:9.1-1 (sha256:52d9dd0e…) | Chép nguyên hai tệp chạy vào /usr/local/bin. |
| PyTorch, thư viện Python khác | Theo từng gói | PyPI, download.pytorch.org | Cài nguyên bản, không sửa. |
| MiniMax H3 (model) | MiniMax H3 Community License | https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/LICENSE | Không đóng kèm. Máy tự tải về ổ của người thuê. Không được chạy model hay dùng video ở Mỹ, Liên minh châu Âu, Anh, Hàn Quốc. |
