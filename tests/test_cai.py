"""Bộ cài trên máy khách (h3api/cai.py): chọn model theo card, giữ cấu hình cũ, chép đúng mã nguồn, cùng bản với gói máy thuê."""
import json
import pathlib
import re

import pytest

from h3api import cai, nguon
from h3api.cau_hinh import GOC
from h3api.may_thue import DOC_CHU_CU



def test_chon_model_theo_card_va_chi_tiet():
    ten = lambda muc: {m["ten"] for m in muc}  # noqa: E731
    moi, cu = ten(cai.can_tai(12.0, 32, False)), ten(cai.can_tai(8.9, 24, False))
    assert DOC_CHU_CU in cu and DOC_CHU_CU not in moi and "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors" in moi
    assert "PRISM_DMAD_PDMD_int8.safetensors" not in moi and "PRISM_DMAD_PDMD_int8.safetensors" in ten(cai.can_tai(12.0, 32, True))
    v3 = "Minimax-h3_Singularity_ref2va_v3_pruned_int8.safetensors"
    assert v3 not in moi | ten(cai.can_tai(12.0, 32, True)) and v3 in ten(cai.can_tai(12.0, 32, False, True))
    assert "PRISM_DMAD_PDMD_int8.safetensors" not in ten(cai.can_tai(12.0, 32, False, True)), "chọn V3 không kéo theo PRISM"
    sol = [t for t in moi if "sol" in t]
    assert sol and not set(sol) & cu, "card dưới 30 GB không dùng bộ giải mã Sol nên không tải"


def test_tai_bo_qua_tep_co_san_dung_co(tmp_path, monkeypatch):
    muc = [{"ten": "a.safetensors", "thu_muc": "vae", "co": 3, "kho": "x/y"}, {"ten": "b.safetensors", "thu_muc": "loras", "co": 2, "kho": "x/y"}]
    (tmp_path / "cu" / "vae").mkdir(parents=True)
    (tmp_path / "cu" / "vae" / "a.safetensors").write_bytes(b"abc")
    da = []
    monkeypatch.setattr(cai, "tai", lambda m, dich, bao: (da.append(m["ten"]), dich.write_bytes(b"x" * m["co"])))
    cai.tai_model(muc, tmp_path / "moi", [tmp_path / "cu"])
    assert da == ["b.safetensors"] and (tmp_path / "moi" / "loras" / "b.safetensors").is_file()


def test_ghi_cau_hinh_giu_muc_cu_va_tao_khoa(tmp_path):
    tep = tmp_path / "cau-hinh.json"
    tep.write_text('{"cong": 8611, "khoa": ""}', encoding="utf-8")
    cai.ghi_cau_hinh(tmp_path / "ComfyUI", tmp_path / "models", [tmp_path / "cu"], tep)
    d = json.loads(tep.read_text(encoding="utf-8"))
    assert d["cong"] == 8611 and len(d["khoa"]) >= 32 and d["models"] == [str(tmp_path / "models"), str(tmp_path / "cu")]
    assert d["comfy_co"] == ["--front-end-root", str(tmp_path / "ComfyUI" / "giao-dien-trong")]
    khoa = d["khoa"]
    cai.ghi_cau_hinh(tmp_path / "ComfyUI", tmp_path / "models", [], tep)
    assert json.loads(tep.read_text(encoding="utf-8"))["khoa"] == khoa, "chạy lại bộ cài không đổi khóa"


def test_lay_ma_nguon_chep_nut_rieng_va_bo_goi_giao_dien(tmp_path, monkeypatch):
    def lay_gia(muc, noi):
        noi.mkdir(parents=True, exist_ok=True)
        if muc["ten"] == "ComfyUI":
            (noi / "requirements.txt").write_text("torch\ncomfyui-frontend-package==1.60.3\ncomfyui-workflow-templates==0.11\naiohttp\n", encoding="utf-8")
        return True

    monkeypatch.setattr(nguon, "lay", lay_gia)
    with pytest.raises(cai.LoiCai):
        cai.lay_ma_nguon(tmp_path)
    (tmp_path / "comfy-nut" / "nts-h3-noi").mkdir(parents=True)
    (tmp_path / "comfy-nut" / "nts-h3-noi" / "__init__.py").write_text("from .loi_nut import *\n")
    comfy = cai.lay_ma_nguon(tmp_path)
    assert (comfy / "custom_nodes" / "nts-h3-noi" / "__init__.py").is_file() and (comfy / "giao-dien-trong" / "index.html").is_file()
    assert (comfy / "requirements-may-h3.txt").read_text(encoding="utf-8").split() == ["torch", "aiohttp"]


def test_cung_ban_voi_goi_may_thue():
    docker = (GOC / "cloud" / "Dockerfile").read_text(encoding="utf-8")
    assert all(t in docker for t in cai.TORCH) and cai.TORCH_NGUON in docker
    d = nguon.doc()
    for ten, muc in (("COMFY", d["comfyui"]), *((a, m) for a, m in zip(("PREFIX", "YC"), d["nut"]))):
        assert re.search(rf"ARG {ten}=(\w+)", docker)[1] == muc["url"].rsplit("/", 1)[1], ten


def test_chay_py_va_lenh_cai_khong_can_thu_vien_ngoai():
    import subprocess
    import sys
    ra = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, sys.argv[1]); import h3api.__main__, h3api.cai; "
                         "print(sorted(m for m in sys.modules if m.split('.')[0] in ('fastapi', 'pydantic', 'uvicorn', 'httpx')))", str(GOC)],
                        capture_output=True, text=True, check=True)
    assert ra.stdout.strip() == "[]"
    assert pathlib.Path(GOC / "chay.py").read_text(encoding="utf-8").count("main()") == 1
