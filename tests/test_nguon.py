"""Tải mã nguồn đúng bản đã khóa: ComfyUI và các bộ nút, dùng chung cho bộ cài và máy thuê."""
import hashlib
import pathlib
import tarfile

import pytest

from h3api import may_thue, nguon


@pytest.fixture
def goi(tmp_path, monkeypatch):
    """Một gói .tgz giả và curl giả chép gói đó; trả (mục khóa, danh sách lệnh curl đã gọi)."""
    goc = tmp_path / "nguon" / "comfyui-SelfLift-835c3cf"
    (goc / "selflift").mkdir(parents=True)
    (goc / "tests").mkdir()
    (goc / "__init__.py").write_text("NODE_CLASS_MAPPINGS = {}\n")
    (goc / "selflift" / "nodes.py").write_text("x = 1\n")
    (goc / "tests" / "t.py").write_text("thu\n")
    tep = tmp_path / "goi.tgz"
    with tarfile.open(tep, "w:gz") as t:
        t.add(goc, arcname=goc.name)
    da_goi = []

    def curl_gia(lenh, **k):
        da_goi.append(lenh)
        pathlib.Path(lenh[lenh.index("-o") + 1]).write_bytes(tep.read_bytes())

    monkeypatch.setattr(nguon.subprocess, "run", curl_gia)
    return {"ten": "comfyui-SelfLift", "url": "https://vi-du.invalid/goi.tgz", "ma": nguon.ma_noi_dung(goc)}, da_goi


def test_tai_dung_ban_bo_thu_muc_thua_va_khong_tai_lai(tmp_path, goi):
    muc, da_goi = goi
    noi = tmp_path / "ComfyUI" / "custom_nodes" / "x"
    assert nguon.lay({**muc, "bo": ["tests"]}, noi) is True
    assert (noi / "selflift" / "nodes.py").read_text() == "x = 1\n" and not (noi / "tests").exists()
    (noi / "__pycache__").mkdir()
    assert nguon.lay({**muc, "bo": ["tests"]}, noi) is False and len(da_goi) == 1, "đã có đúng bản thì không tải lại"


def test_sai_ma_thi_bao_loi_va_giu_ban_dang_co(tmp_path, goi):
    muc, _ = goi
    noi = tmp_path / "x"
    nguon.lay(muc, noi)
    with pytest.raises(nguon.LoiNguon):
        nguon.lay({**muc, "ma": "0" * 64}, noi)
    assert (noi / "selflift" / "nodes.py").is_file()


def test_may_thue_lay_selflift_theo_danh_sach_khoa(tmp_path, goi, monkeypatch):
    muc, da_goi = goi
    monkeypatch.setattr(nguon, "doc", lambda: {"nut": [muc]})
    may_thue.lay_selflift(tmp_path / "ComfyUI")
    assert (tmp_path / "ComfyUI" / "custom_nodes" / "comfyui-SelfLift" / "__init__.py").is_file()
    monkeypatch.setattr(nguon, "doc", lambda: {"nut": [{**muc, "ma": "1" * 64}]})
    with pytest.raises(SystemExit):
        may_thue.lay_selflift(tmp_path / "ComfyUI")


def test_danh_sach_khoa_du_bon_bo_ma_va_khop_nut_cho_phep():
    from h3api.comfy import NUT_CHO_PHEP
    d = nguon.doc()
    assert d["comfyui"]["url"].endswith("82994d9cb928d3d88cbf1c0e02d87a715aca6398")
    assert {m["ten"] for m in d["nut"]} | {"nts-h3-noi"} == set(NUT_CHO_PHEP)
    assert all(len(m["ma"]) == 64 and m["url"].startswith("https://codeload.github.com/") for m in [d["comfyui"], *d["nut"]])


def test_ma_noi_dung_khong_phu_thuoc_chu_hoa_cua_he_dieu_hanh(tmp_path):
    for ten in ("nodes.py", "README.md", "__init__.py", "a/B.py", "a/a.py"):
        (tmp_path / ten).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / ten).write_text(ten)
    mong = hashlib.sha256()
    for ten in sorted(["nodes.py", "README.md", "__init__.py", "a/B.py", "a/a.py"]):
        mong.update(ten.encode() + b"\0" + hashlib.sha256(ten.encode()).digest())
    assert nguon.ma_noi_dung(tmp_path) == mong.hexdigest()
