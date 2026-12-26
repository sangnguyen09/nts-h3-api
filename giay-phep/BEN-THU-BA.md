# Phần mềm của bên thứ ba trong bộ cài máy H3 (Windows)

Bộ cài chỉ chứa mã nguồn nts-h3-api. Mọi phần dưới đây được tải từ nguồn gốc lúc cài, đúng bản ghi ở đây, kiểm mã từng tệp.

| Phần | Giấy phép | Nguồn | Ghi chú |
|---|---|---|---|
| MiniMax H3 (model) | MiniMax H3 Community License | https://huggingface.co/MiniMaxAI/MiniMax-H3 | Xem `MiniMax-H3-LICENSE.txt` và `NOTICE.txt`. Không được chạy model hay dùng, chiếu video làm ra ở Mỹ, Liên minh châu Âu, Anh, Hàn Quốc. |
| PRISM_DMAD_PDMD (model chế độ Chi tiết cao, chỉ tải khi chọn) | Theo kho gốc | https://huggingface.co/OliviaRossi/Minimax-h3_Singularity-x-10Eros-Max_PRISM | Model trộn từ MiniMax H3; một thành phần là 10Eros-Max. |
| Singularity V3 (model chế độ Singularity V3, chỉ tải khi chọn) | MiniMax H3 Community License | https://huggingface.co/DataifyResearch/Minimax-h3_Singularity_V3 | Bản tinh chỉnh và trộn từ MiniMax H3; cùng vùng cấm và điều kiện như MiniMax H3. |
| ComfyUI | GPL-3.0 | https://github.com/comfyanonymous/ComfyUI, bản 82994d9cb928d3d88cbf1c0e02d87a715aca6398 | Mã nguồn nằm nguyên ở `comfy\ComfyUI`, kèm LICENSE. nts-h3-api chạy ComfyUI như một chương trình riêng, gọi qua HTTP. |
| ComfyUI-MiniMaxH3-PrefixStream | MIT | https://github.com/knoic/ComfyUI-MiniMaxH3-PrefixStream, bản a14a063589a0fe906be7bd9d8720f9d4c485fe74 | Nối tiếp video bằng latent. Bỏ ảnh minh họa, kiểm thử, quy trình mẫu; giữ LICENSE. |
| ComfyUI-YCNodes-MiniMax-H3 | MIT | https://github.com/yichengup/ComfyUI-YCNodes-MiniMax-H3, bản efbe83f69ffa97a251a575ce42edc7bf8005da0c | Giữ LICENSE. |
| ComfyUI-H3AltAngle | MIT | https://github.com/CCpt5/ComfyUI-H3AltAngle, bản 874e803 | Chức năng góc máy khác: mẹo chia đôi khung của siraxe (Banodoco), theo bản nút của CCpt5; nút `NtsH3DatGoc` trong `comfy-nut/nts-h3-noi/goc_may.py` viết lại từ đó, không kèm mã gốc. |
| comfyui-SelfLift | Không ghi giấy phép | https://github.com/facok/comfyui-SelfLift, bản 835c3cf7919410f71f414688f049c6ca497789d0 | Không đóng kèm; bộ cài tải từ nguồn gốc. |
| uv | MIT hoặc Apache-2.0 | https://github.com/astral-sh/uv, bản 0.11.7 | Cài Python và thư viện. |
| Python 3.12 | PSF | https://github.com/astral-sh/python-build-standalone | uv tải về. |
| PyTorch, thư viện Python khác | Theo từng gói | PyPI, download.pytorch.org | Cài nguyên bản, không sửa. |
| Model phụ, LoRA trong `comfy\models` | Theo từng kho | Hugging Face, ModelScope; bộ cài in tên kho của từng tệp lúc tải | Tải nguyên bản, kiểm sha256; LoRA từ ModelScope được đổi tên khóa để ComfyUI đọc được. |
