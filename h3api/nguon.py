"""Tải mã nguồn đúng bản đã khóa trong config/nguon.json (ComfyUI và các bộ nút), kiểm mã nội dung từng tệp.

Chỉ dùng thư viện chuẩn và curl: bộ cài gọi trước khi cài thư viện nào, máy thuê không có git.
"""
from __future__ import annotations

import hashlib
import pathlib
import shutil
import subprocess
import tarfile
import tempfile

from .cau_hinh import doc_cau_hinh_goc
from .media import KHONG_CUA_SO


class LoiNguon(Exception):
    pass


def doc() -> dict:
    return doc_cau_hinh_goc("nguon.json")


def ma_noi_dung(goc: pathlib.Path) -> str:
    """Mã của cả thư mục: tên và sha256 từng tệp, xếp theo tên. Không phụ thuộc cách GitHub nén tệp tải về."""
    h = hashlib.sha256()
    # Xếp theo chuỗi tên: xếp đường dẫn thì Windows không phân biệt chữ hoa còn Linux có, ra hai mã khác nhau.
    tep = sorted((p.relative_to(goc).as_posix(), p) for p in goc.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    for ten, f in tep:
        h.update(ten.encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest())
    return h.hexdigest()


def lay(muc: dict, noi: pathlib.Path) -> bool:
    """Đặt mã nguồn của `muc` vào `noi`. Đã đúng bản thì thôi (trả False). Tải về sai mã thì báo lỗi, không đụng bản đang có.
    Bản đã bỏ bớt thư mục («bo») được nhận ra bằng tệp dấu `.nts-ma` ghi mã nội dung lúc tải."""
    dau = noi / ".nts-ma"
    if noi.is_dir() and dau.is_file() and dau.read_text(encoding="utf-8").strip() == muc["ma"]:
        return False
    if noi.is_dir() and not muc.get("bo") and ma_noi_dung(noi) == muc["ma"]:
        return False
    noi.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=noi.parent) as tam:
        goi = pathlib.Path(tam) / "nguon.tgz"
        try:
            subprocess.run(["curl", "-sSfL", "--retry", "5", "--retry-all-errors", "-o", str(goi), muc["url"]], check=True, timeout=900, creationflags=KHONG_CUA_SO)
        except (OSError, subprocess.SubprocessError) as e:
            raise LoiNguon(f"Không tải được {muc['ten']}: {e}") from None
        with tarfile.open(goi) as t:
            t.extractall(pathlib.Path(tam) / "ra", filter="data")
        (moc,) = (pathlib.Path(tam) / "ra").iterdir()
        if ma_noi_dung(moc) != muc["ma"]:
            raise LoiNguon(f"{muc['ten']} tải về không đúng bản đã khóa.")
        for bo in muc.get("bo", ()):
            shutil.rmtree(moc / bo, ignore_errors=True)
        (moc / ".nts-ma").write_text(muc["ma"] + "\n", encoding="utf-8")
        shutil.rmtree(noi, ignore_errors=True)
        shutil.move(str(moc), str(noi))
    return True


def lay_nut(comfy: pathlib.Path, ten: str) -> bool:
    (muc,) = (m for m in doc()["nut"] if m["ten"] == ten)
    return lay(muc, comfy / "custom_nodes" / ten)
