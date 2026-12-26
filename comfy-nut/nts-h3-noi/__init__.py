"""Bộ nút ComfyUI của nts-h3-api: loi_nut.py giải mã đoạn nối tiếp và khóa ComfyUI, goc_may.py dựng khung đôi cho góc máy khác."""
from .goc_may import CatGoc, DatGoc
from .loi_nut import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS

NODE_CLASS_MAPPINGS.update(NtsH3DatGoc=DatGoc, NtsH3CatGoc=CatGoc)
NODE_DISPLAY_NAME_MAPPINGS.update(NtsH3DatGoc="nts-h3: đặt clip gốc cho góc máy khác", NtsH3CatGoc="nts-h3: cắt lấy góc máy mới")

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS"]
