"""Cấu hình của bản cài: đọc cau-hinh.json ở gốc dự án, biến môi trường H3_<TÊN> ghi đè (dùng trên máy thuê)."""
from __future__ import annotations

import json
import os
import pathlib
import secrets
from dataclasses import dataclass, field, fields

GOC = pathlib.Path(__file__).resolve().parent.parent
TEP = GOC / "cau-hinh.json"
TAI_CHO = ("127.0.0.1", "localhost", "::1")


@dataclass
class CauHinh:
    khoa: str = ""
    dia_chi: str = "127.0.0.1"
    cong: int = 8600
    # Địa chỉ người gọi dùng để tải video, khi API đứng sau một lớp chuyển tiếp. Trống = lấy theo yêu cầu.
    dia_chi_cong_khai: str = ""
    du_lieu: pathlib.Path = GOC / "du-lieu"
    comfy: pathlib.Path = GOC / "comfy" / "ComfyUI"
    comfy_python: pathlib.Path = GOC / "comfy" / "venv" / "Scripts" / "python.exe"
    comfy_cong: int = 8195
    comfy_co: list[str] = field(default_factory=list)
    # Bộ nhớ card luôn chừa trống cho các chương trình khác. Để 0 trên máy có màn hình thì Windows phải tráo bộ nhớ, có lượt chậm gấp 10 lần (đo 16/12/2026).
    chua_card_gb: float = 3.0
    models: list[pathlib.Path] = field(default_factory=lambda: [GOC / "comfy" / "models"])
    ffmpeg: str = ""  # thư mục có ffmpeg, ffprobe; trống = tìm trong PATH
    giu_gio: float = 48.0
    toi_da_phut: float = 60.0
    # Rảnh chừng này phút thì tắt ComfyUI để trả card cho chương trình khác; việc sau tự bật lại, chậm thêm khoảng 30 giây. 0 = không tắt.
    tra_card_phut: float = 10.0
    # Máy thuê: rảnh chừng này phút thì tắt hẳn API; RunPod xóa máy theo (terminateOnExit). 0 = không bao giờ.
    tu_thoat_phut: float = 0.0
    # Máy thuê: bật lên thì tự tải model còn thiếu vào thư mục models đầu tiên, API vẫn trả lời và báo phần trăm.
    tai_model: bool = False
    # Đổi bộ đọc chữ (tên tệp trong models.lock.json). Trống = theo config/che-do.json. Card trước đời Blackwell không chạy nhanh được bản nvfp4.
    bo_doc_chu: str = ""
    # Bộ giải mã hình: "sol", "goc", trống = tự chọn theo card (Sol khi card từ 30 GB, vì Sol tốn thêm 2–6 GB lúc giải mã).
    giai_ma: str = ""

    def kiem(self) -> None:
        if self.giai_ma not in ("", "sol", "goc"):
            raise SystemExit("Mục giai_ma chỉ nhận «sol», «goc» hoặc để trống.")
        if len(self.khoa) < 24:
            raise SystemExit("Khóa API phải dài từ 24 ký tự. Chạy «python -m h3api khoa» để tạo khóa mới.")
        if self.dia_chi not in TAI_CHO and len(self.khoa) < 32:
            raise SystemExit("API mở ra ngoài máy thì khóa phải dài từ 32 ký tự.")


def doc_cau_hinh_goc(ten: str) -> dict:
    """Đọc một tệp trong config/."""
    return json.loads((GOC / "config" / ten).read_text(encoding="utf-8"))


def doc(tep: pathlib.Path = TEP) -> CauHinh:
    tho = json.loads(tep.read_text(encoding="utf-8")) if tep.exists() else {}
    for f in fields(CauHinh):
        if (v := os.environ.get(f"H3_{f.name.upper()}")) is not None:
            tho[f.name] = v.split(os.pathsep) if f.name in ("models", "comfy_co") else v
    la = set(tho) - {f.name for f in fields(CauHinh)}
    if la:
        raise SystemExit(f"cau-hinh.json có mục lạ: {', '.join(sorted(la))}")
    for ten in ("du_lieu", "comfy", "comfy_python"):
        if ten in tho:
            tho[ten] = pathlib.Path(tho[ten])
    if "models" in tho:
        tho["models"] = [pathlib.Path(m) for m in tho["models"] if m]
    for ten, kieu in (("cong", int), ("comfy_cong", int), ("giu_gio", float), ("toi_da_phut", float), ("tra_card_phut", float), ("chua_card_gb", float), ("tu_thoat_phut", float)):
        if ten in tho:
            tho[ten] = kieu(tho[ten])
    if isinstance(tho.get("tai_model"), str):
        tho["tai_model"] = tho["tai_model"].strip().lower() in ("1", "true", "yes", "co")
    return CauHinh(**tho)


def tao_khoa(tep: pathlib.Path = TEP) -> str:
    """Ghi khóa mới vào cau-hinh.json, giữ các mục khác."""
    tho = json.loads(tep.read_text(encoding="utf-8")) if tep.exists() else {}
    tho["khoa"] = secrets.token_urlsafe(32)
    tep.write_text(json.dumps(tho, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return tho["khoa"]
