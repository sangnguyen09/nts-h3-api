"""Cài máy H3 trên máy khách: python chay.py cai [--models <thư mục>] [--co-san <thư mục> ...] [--chi-tiet] [--uv <uv.exe>]

Bộ cài PowerShell (cai-dat.ps1 ở gốc dự án) chỉ dựng Python 3.12 và .venv rồi gọi lệnh này. Chạy lại bao nhiêu lần cũng được:
phần nào đã đúng thì bỏ qua, tải dở thì tải tiếp.
1. Kiểm card NVIDIA.
2. Tải ComfyUI và các bộ nút đúng bản (config/nguon.json), chép nút riêng nts-h3-noi.
3. Cài PyTorch và thư viện vào chính Python đang chạy lệnh này.
4. Tải model theo card (config/models.lock.json).
5. Ghi cau-hinh.json, tạo khóa nếu chưa có.
6. Thử PyTorch thấy card.
Phần 1, 2, 5 chỉ dùng thư viện chuẩn, vì lúc đó chưa cài thư viện nào.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import time

from . import nguon
from .cau_hinh import GOC, TEP, tao_khoa
from .media import KHONG_CUA_SO
from .may_thue import DOC_CHU_CU, cc_card
from .tai_model import LoiTai, tai

# Cùng bản với cloud/Dockerfile.
TORCH = ["torch==2.14.1+cu130", "torchvision==0.29.1+cu130", "torchaudio==2.11.0+cu130"]
TORCH_NGUON = "https://download.pytorch.org/whl/cu130"
# App chỉ gọi ComfyUI qua API: không cài gói giao diện web, mẫu quy trình, tài liệu (khoảng 800 MB).
BO_GOI = ("comfyui-frontend-package", "comfyui-workflow-templates", "comfyui-embedded-docs")
CARD_TOI_THIEU_GB = 24


def bao(chu: str) -> None:
    print(f"== {chu}", flush=True)


class LoiCai(Exception):
    pass


def kiem_card() -> tuple[str, int, float | None]:
    try:
        ra = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=20,
                            creationflags=KHONG_CUA_SO).stdout
        ten, mb = ra.strip().splitlines()[0].rsplit(",", 1)
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        raise LoiCai("Không thấy card NVIDIA. Cài driver NVIDIA mới nhất rồi chạy lại.") from None
    gb = round(int(mb) / 1024)
    if gb < CARD_TOI_THIEU_GB:
        raise LoiCai(f"Card {ten.strip()} có {gb} GB, máy H3 cần card từ {CARD_TOI_THIEU_GB} GB.")
    return ten.strip(), gb, cc_card()


def lay_ma_nguon(goc: pathlib.Path) -> pathlib.Path:
    """Đặt ComfyUI và các bộ nút vào <goc>/comfy/ComfyUI. Trả thư mục ComfyUI."""
    d = nguon.doc()
    comfy = goc / "comfy" / "ComfyUI"
    for muc, noi in [(d["comfyui"], comfy), *((m, comfy / "custom_nodes" / m["ten"]) for m in d["nut"])]:
        moi = nguon.lay(muc, noi)
        print(f"   {'đã tải' if moi else 'có sẵn'}  {muc['ten']}", flush=True)
    # Nút riêng của API (giải mã đoạn nối tiếp).
    rieng = goc / "comfy-nut" / "nts-h3-noi"
    if not (rieng / "__init__.py").is_file():
        raise LoiCai(f"Thiếu {rieng}. Giải nén lại cả gói rồi chạy lại.")
    dich = comfy / "custom_nodes" / "nts-h3-noi"
    if dich.is_symlink() or (dich.exists() and dich.resolve() == rieng.resolve()):
        pass  # máy làm mã: đã nối thẳng vào thư mục mã nguồn
    else:
        shutil.rmtree(dich, ignore_errors=True)
        shutil.copytree(rieng, dich, ignore=shutil.ignore_patterns("__pycache__"))
    trong = comfy / "giao-dien-trong"
    trong.mkdir(exist_ok=True)
    (trong / "index.html").write_text("<!doctype html><title>nts-h3-api</title>\n", encoding="utf-8")
    dong = (comfy / "requirements.txt").read_text(encoding="utf-8").splitlines()
    (comfy / "requirements-may-h3.txt").write_text("\n".join(x for x in dong if not x.strip().lower().startswith(BO_GOI)) + "\n", encoding="utf-8")
    return comfy


def cai_thu_vien(uv: str, goc: pathlib.Path, comfy: pathlib.Path) -> None:
    py = ["--python", sys.executable]
    for lenh in ([uv, "pip", "install", *py, *TORCH, "--index-url", TORCH_NGUON],
                 [uv, "pip", "install", *py, "-r", str(comfy / "requirements-may-h3.txt"), "-r", str(goc / "cloud" / "thu-vien-api.txt"),
                  "-c", str(goc / "cloud" / "rang-buoc.txt")]):
        if subprocess.run(lenh).returncode:
            raise LoiCai("Cài thư viện hỏng (xem dòng báo lỗi ở trên). Kiểm mạng rồi chạy lại bộ cài.")


def can_tai(cc: float | None, gb: int | None, chi_tiet: bool, singularity: bool = False) -> list[dict]:
    """Các tệp model máy này cần: theo card (card trước đời Blackwell dùng bộ đọc chữ int8), model tùy chọn chỉ có khi được chọn."""
    from .cau_hinh import CauHinh
    from .dat_viec import KhoModel
    from .tai_model import can_cho_api
    kho = KhoModel(CauHinh(models=[], bo_doc_chu=DOC_CHU_CU if cc is not None and cc < 10 else ""), gb)
    return can_cho_api(kho.che_do, kho.kieu, kho.khoa, bo={n for n, chon in (("chi-tiet", chi_tiet), ("singularity", singularity)) if not chon})


def tai_model(muc: list[dict], models: pathlib.Path, co_san: list[pathlib.Path]) -> None:
    thieu = []
    for m in muc:
        if any((d / m["thu_muc"] / m["ten"]).is_file() and (d / m["thu_muc"] / m["ten"]).stat().st_size == m["co"] for d in [models, *co_san]):
            continue
        thieu.append(m)
    tong = sum(m["co"] for m in thieu)
    print(f"   cần tải {len(thieu)} tệp, {tong / 1e9:.1f} GB (đã có {len(muc) - len(thieu)} tệp)", flush=True)
    co_o = next(d for d in [models, *models.parents] if d.exists())
    if thieu and (trong := shutil.disk_usage(co_o).free) < tong + 5e9:
        raise LoiCai(f"Ổ chứa {models} còn {trong / 1e9:.0f} GB, cần {tong / 1e9 + 5:.0f} GB. Dọn ổ hoặc chạy lại với -Models <thư mục ở ổ khác>.")
    xong = 0
    for i, m in enumerate(thieu, 1):
        dich = models / m["thu_muc"] / m["ten"]
        dich.parent.mkdir(parents=True, exist_ok=True)
        dau, lan_in = time.time(), [0.0]

        def tien_do(n: int, m=m) -> None:
            if time.time() - lan_in[0] >= 15:
                lan_in[0] = time.time()
                print(f"      {100 * (xong + min(n, m['co'])) / tong:.0f}% tổng", flush=True)

        print(f"   [{i}/{len(thieu)}] {m['ten']}  {m['co'] / 1e9:.2f} GB  (từ {m.get('kho') or m.get('url')})", flush=True)
        try:
            tai(m, dich, tien_do)
        except LoiTai as e:
            raise LoiCai(f"{e}. Chạy lại bộ cài để tải tiếp.") from None
        xong += m["co"]
        print(f"      xong sau {time.time() - dau:.0f} giây", flush=True)


def ghi_cau_hinh(comfy: pathlib.Path, models: pathlib.Path, co_san: list[pathlib.Path], tep: pathlib.Path = TEP) -> None:
    """Giữ các mục người dùng đã đặt (khóa, cổng…), chỉ ghi các đường dẫn bộ cài biết."""
    tho = json.loads(tep.read_text(encoding="utf-8-sig")) if tep.exists() else {}
    tho.update({"comfy": str(comfy), "comfy_python": sys.executable, "models": [str(models), *(str(d) for d in co_san)],
                "comfy_co": ["--front-end-root", str(comfy / "giao-dien-trong")]})
    tep.write_text(json.dumps(tho, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if not tho.get("khoa"):
        tao_khoa(tep)


def thu_torch() -> str:
    ra = subprocess.run([sys.executable, "-c", "import torch; assert torch.cuda.is_available(); print(torch.__version__, torch.cuda.get_device_name(0))"],
                        capture_output=True, text=True)
    if ra.returncode:
        raise LoiCai("PyTorch không thấy card NVIDIA. Cập nhật driver NVIDIA (cần bản hỗ trợ CUDA 13.0) rồi chạy lại.")
    return ra.stdout.strip()


def chay(doi: list[str], goc: pathlib.Path = GOC) -> None:
    p = argparse.ArgumentParser(prog="chay.py cai", description="Cài máy H3.")
    p.add_argument("--models", type=pathlib.Path, default=goc / "comfy" / "models", help="thư mục để model (mặc định comfy\\models)")
    p.add_argument("--co-san", type=pathlib.Path, nargs="*", default=[], help="thư mục models đã có; tệp đúng cỡ ở đó thì không tải lại")
    p.add_argument("--chi-tiet", action="store_true", help="tải thêm model chế độ Chi tiết cao (PRISM, 20,3 GB)")
    p.add_argument("--singularity-v3", action="store_true", help="tải thêm model chế độ Singularity V3 (21 GB)")
    p.add_argument("--uv", default=shutil.which("uv") or "uv", help="đường dẫn uv.exe")
    a = p.parse_args(doi)
    dau = time.time()
    try:
        bao("1/6 Kiểm card")
        ten, gb, cc = kiem_card()
        print(f"   {ten}, {gb} GB" + ("" if cc is None or cc >= 10 else ", đời trước Blackwell: dùng bộ đọc chữ int8"), flush=True)
        bao("2/6 Tải ComfyUI và các bộ nút")
        comfy = lay_ma_nguon(goc)
        bao("3/6 Cài PyTorch và thư viện (lần đầu khoảng 5 GB)")
        cai_thu_vien(a.uv, goc, comfy)
        bao("4/6 Tải model")
        tai_model(can_tai(cc, gb, a.chi_tiet, a.singularity_v3), a.models.resolve(), [d.resolve() for d in a.co_san])
        bao("5/6 Ghi cấu hình")
        ghi_cau_hinh(comfy, a.models.resolve(), [d.resolve() for d in a.co_san], goc / "cau-hinh.json")
        bao("6/6 Thử PyTorch")
        print(f"   {thu_torch()}", flush=True)
    except (LoiCai, nguon.LoiNguon) as e:
        raise SystemExit(f"\nCÀI CHƯA XONG: {e}") from None
    print(f"\nXONG sau {(time.time() - dau) / 60:.0f} phút. Mở app NTSVideoMaker, Cấu hình AI, mục Video, MiniMax H3, "
          f"dán thư mục này vào ô «Thư mục cài máy H3»:\n   {goc}", flush=True)
