"""Tải model theo config/models.lock.json: tải tiếp được khi đứt, kiểm sha256 từng tệp, đổi khóa LoRA DiffSynth.

Bộ cài gọi qua `cai-dat/tai_model.py`. Máy thuê gọi `TaiModel` khi bật: tải ngầm, API vẫn trả lời và báo phần trăm.
Tải bằng curl vì curl dùng kho chứng chỉ của hệ điều hành, chạy được cả khi phần mềm diệt virus soi HTTPS.
"""
from __future__ import annotations

import hashlib
import json
import logging
import pathlib
import re
import shutil
import subprocess
import threading
import time
from typing import Callable, Collection

from .cau_hinh import CauHinh, doc_cau_hinh_goc
from .media import KHONG_CUA_SO

log = logging.getLogger("h3api")

# Model của chế độ tùy chọn: nhóm trong models.lock.json → công tắc của cai-dat.ps1.
NHOM_TUY_CHON = {"chi-tiet": "-ChiTiet", "singularity": "-SingularityV3"}


class LoiTai(Exception):
    pass


def doc_khoa() -> list[dict]:
    return doc_cau_hinh_goc("models.lock.json")["tep"]


def ma_kiem(tep: pathlib.Path) -> str:
    with tep.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def doi_lora(vao: str, ra: str) -> int:
    """LoRA H3 huấn luyện bằng DiffSynth-Studio → tên khóa ComfyUI đọc được. Chỉ sửa phần đầu tệp, số liệu giữ nguyên từng byte.
    «blocks.N.….lora_A.default.weight» → «diffusion_model.blocks.N.….lora_A.weight». Nạp tệp gốc thì ComfyUI bỏ qua hết mà không dừng."""
    with open(vao, "rb") as f:
        dau = json.loads(f.read(int.from_bytes(f.read(8), "little")))
        moi = {}
        for k, v in dau.items():
            if k == "__metadata__":
                continue
            m = re.fullmatch(r"(blocks\.\d+\..+?)\.lora_([AB])\.default\.weight", k)
            if not m:
                raise LoiTai(f"Khóa lạ, không đổi: {k}")
            moi[f"diffusion_model.{m[1]}.lora_{m[2]}.weight"] = v
        chu = json.dumps(moi, separators=(",", ":")).encode()
        chu += b" " * (-len(chu) % 8)
        with open(ra, "wb") as g:
            g.write(len(chu).to_bytes(8, "little"))
            g.write(chu)
            shutil.copyfileobj(f, g, 64 * 1024 * 1024)
    return len(moi)


def tai(muc: dict, dich: pathlib.Path, bao: Callable[[int], None] = lambda n: None, truc_tiep: bool = False) -> None:
    """Tải một tệp về `dich`. `bao(số byte đã có)` được gọi mỗi giây trong lúc tải.
    `truc_tiep`: ghi thẳng vào tên cuối, không đổi tên sau khi tải. Ổ chung toàn cầu của RunPod không đổi tên nguyên khối được
    (đổi tên tệp 20 GB thành chép lại cả tệp). Tệp dở dang có tên cuối nhưng thiếu cỡ, nên vẫn bị coi là thiếu và tải tiếp."""
    tam = dich if truc_tiep and muc.get("doi") != "diffsynth" else dich.with_name(dich.name + ".dang-tai")
    url = muc.get("url") or f"https://huggingface.co/{muc['kho']}/resolve/{muc['phien_ban']}/{muc['duong']}"
    co, ma = muc.get("goc_co", muc["co"]), muc.get("goc_sha256", muc["sha256"])
    for lan in range(1, 6):
        p = subprocess.Popen(["curl", "-sSfL", "-C", "-", "--retry", "5", "--retry-all-errors", "--retry-delay", "5", "-o", str(tam), url],
                             stdin=subprocess.DEVNULL, creationflags=KHONG_CUA_SO)
        while p.poll() is None:
            bao(tam.stat().st_size if tam.exists() else 0)
            time.sleep(1)
        if tam.exists() and tam.stat().st_size >= co:
            break
        log.warning("tải %s đứt ở lần %d, tải tiếp", muc["ten"], lan)
        time.sleep(5)
    if not tam.exists() or tam.stat().st_size != co:
        raise LoiTai(f"{muc['ten']} chưa tải đủ, bật lại để tải tiếp")
    if ma_kiem(tam) != ma:
        tam.unlink()
        raise LoiTai(f"{muc['ten']} sai mã kiểm, đã xóa để tải lại")
    if muc.get("doi") == "diffsynth":
        xong = dich if truc_tiep else dich.with_name(dich.name + ".dang-doi")
        doi_lora(str(tam), str(xong))
        tam.unlink()
        if ma_kiem(xong) != muc["sha256"]:
            xong.unlink()
            raise LoiTai(f"{muc['ten']} đổi khóa ra sai mã kiểm")
        tam = xong
    if tam != dich:
        tam.replace(dich)


def can_cho_api(che_do: dict, kieu: dict, khoa: dict, bo: Collection[str] = ()) -> list[dict]:
    """Các tệp API cần để chạy mọi chế độ và mọi kiểu phim, không lấy bản model gốc dự phòng. `bo`: nhóm tùy chọn không tải."""
    ten = set(che_do["tep"].values()) | {c["tang_toc"][0] for c in che_do["cach"].values() if c.get("tang_toc")} | {t for k in kieu.values() for t, _ in k["loras"]}
    ten |= {c["model"] for c in che_do["cach"].values() if c.get("model")}
    ten |= {t for t, m in khoa.items() if m["nhom"] == "kieu-phim"}
    return [khoa[t] for t in sorted(ten) if khoa[t]["nhom"] not in bo]


class TaiModel(threading.Thread):
    """Tải ngầm các tệp còn thiếu vào thư mục models đầu tiên."""

    def __init__(self, ch: CauHinh, muc: list[dict]):
        super().__init__(daemon=True, name="tai-model")
        self.ch, self.muc = ch, muc
        self.tong, self.da_xong, self.dang, self.tep, self.loi = sum(m["co"] for m in muc), 0, 0, None, None
        self.xong = threading.Event()

    def trang_thai(self) -> dict:
        return {"downloading": not self.xong.is_set(), "file": self.tep, "done_bytes": self.da_xong + self.dang, "total_bytes": self.tong, "error": self.loi}

    def phan_tram(self) -> int:
        return int(100 * (self.da_xong + self.dang) / self.tong) if self.tong else 100

    def run(self) -> None:
        try:
            for m in self.muc:
                self.tep, self.dang = m["ten"], 0
                dich = self.ch.models[0] / m["thu_muc"] / m["ten"]
                dich.parent.mkdir(parents=True, exist_ok=True)
                dau = time.time()
                tai(m, dich, lambda n: setattr(self, "dang", min(n, m["co"])), truc_tiep=True)
                self.da_xong += m["co"]
                self.dang = 0
                log.info("đã tải %s, %.2f GB, %.0f giây", m["ten"], m["co"] / 1e9, time.time() - dau)
        except (LoiTai, OSError) as e:
            self.loi = str(e)
            log.error("tải model hỏng: %s", e)
        finally:
            self.tep = None
            self.xong.set()
