"""Chuẩn bị khi chạy trên máy thuê RunPod (có biến RUNPOD_POD_ID).

1. Kiểm vùng: giấy phép MiniMax H3 cấm chạy ở Mỹ, Liên minh châu Âu, Anh, Hàn Quốc. Sai vùng thì thoát; RunPod xóa máy theo.
2. Tải bộ nút SelfLift đúng bản: bộ này không ghi giấy phép nên gói Docker không được đóng kèm, mỗi máy tự tải từ nguồn gốc.
3. Chọn bộ đọc chữ hợp card: bản nvfp4 chỉ chạy nhanh trên card đời Blackwell (compute capability từ 10).
"""
from __future__ import annotations

import logging
import os
import pathlib
import subprocess

from .cau_hinh import CauHinh
from .media import KHONG_CUA_SO
from .nguon import LoiNguon, lay_nut

log = logging.getLogger("h3api")

# Mã vùng RunPod ở Iceland, Na Uy, Canada, Nhật, Ấn Độ. App cũng chỉ thuê ở các vùng này; đây là lớp chặn thứ hai.
VUNG_CHO_PHEP = ("EUR-IS-", "EUR-NO-", "CA-MTL-", "AP-JP-", "AP-IN-")
DOC_CHU_CU = "qwen3vl_32b_minimax_h3_int8_convrot.safetensors"


def tren_may_thue() -> bool:
    return bool(os.environ.get("RUNPOD_POD_ID"))


def kiem_vung(dc: str | None) -> None:
    if not dc or not dc.startswith(VUNG_CHO_PHEP):
        raise SystemExit(f"Máy thuê ở vùng {dc or 'không rõ'}: giấy phép MiniMax H3 không cho chạy ở đây. Tắt máy.")


def lay_selflift(comfy: pathlib.Path) -> None:
    try:
        lay_nut(comfy, "comfyui-SelfLift")
    except LoiNguon as e:
        raise SystemExit(f"{e} Tắt máy.") from None


def cc_card() -> float | None:
    """Compute capability của card đầu tiên, None khi không đọc được."""
    try:
        return float(subprocess.run(["nvidia-smi", "--query-gpu=compute_cap", "--format=csv,noheader"], capture_output=True, text=True, timeout=20,
                                    creationflags=KHONG_CUA_SO).stdout.split()[0])
    except (OSError, IndexError, ValueError, subprocess.TimeoutExpired):
        return None


def doi_doc_chu(ch: CauHinh) -> None:
    """Card trước đời Blackwell dùng bộ đọc chữ int8. Gọi cả ở máy thuê lẫn bản cài trên máy khách."""
    if ch.bo_doc_chu or (cc := cc_card()) is None:
        return
    if cc < 10:
        log.info("card compute capability %s, dùng bộ đọc chữ int8", cc)
        ch.bo_doc_chu = DOC_CHU_CU


def chuan_bi(ch: CauHinh) -> None:
    kiem_vung(os.environ.get("RUNPOD_DC_ID"))
    lay_selflift(ch.comfy)
    doi_doc_chu(ch)
    # Đường tải video phải là địa chỉ HTTPS của lớp chuyển tiếp RunPod, không phải địa chỉ trong máy.
    if not ch.dia_chi_cong_khai:
        ch.dia_chi_cong_khai = f"https://{os.environ['RUNPOD_POD_ID']}-{ch.cong}.proxy.runpod.net"
