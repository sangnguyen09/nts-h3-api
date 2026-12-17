"""Đổi LoRA H3 huấn luyện bằng DiffSynth-Studio (ModelScope) sang tên khóa ComfyUI đọc được. Chỉ sửa phần đầu tệp, số liệu giữ nguyên từng byte.

Dùng: python cai-dat/doi_lora_diffsynth.py <vào.safetensors> <ra.safetensors>
Mã thật ở h3api/tai_model.py (`doi_lora`)."""
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from h3api.tai_model import doi_lora  # noqa: E402

if __name__ == "__main__":
    print(doi_lora(*sys.argv[1:3]), "khóa")
