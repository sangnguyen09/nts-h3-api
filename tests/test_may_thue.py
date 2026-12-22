"""Phần chạy trên máy thuê: đọc cấu hình từ biến môi trường, kiểm vùng, tải model ngầm, tự tắt khi rảnh."""
import json
import pathlib
import subprocess
import threading
import time
import types

import pytest
from fastapi.testclient import TestClient

from h3api import may_thue, tai_model
from h3api.app import tao_app
from h3api.cau_hinh import GOC, CauHinh, doc
from h3api.comfy import MayComfy
from h3api.dat_viec import KhoModel

KHOA = "k" * 40


def test_bien_moi_truong_cua_may_thue(tmp_path, monkeypatch):
    for ten, gia in (("H3_TAI_MODEL", "1"), ("H3_TU_THOAT_PHUT", "7.5"), ("H3_BO_DOC_CHU", may_thue.DOC_CHU_CU)):
        monkeypatch.setenv(ten, gia)
    ch = doc(tmp_path / "khong-co.json")
    assert (ch.tai_model, ch.tu_thoat_phut, ch.bo_doc_chu) == (True, 7.5, may_thue.DOC_CHU_CU)
    monkeypatch.setenv("H3_TAI_MODEL", "0")
    assert doc(tmp_path / "khong-co.json").tai_model is False


def test_doi_bo_doc_chu_va_danh_sach_can_tai(tmp_path):
    kho = KhoModel(CauHinh(models=[tmp_path], bo_doc_chu=may_thue.DOC_CHU_CU))
    can = {m["ten"]: m["nhom"] for m in tai_model.can_cho_api(kho.che_do, kho.kieu, kho.khoa)}
    assert kho.che_do["tep"]["clip"] == may_thue.DOC_CHU_CU and may_thue.DOC_CHU_CU in kho.thieu("dep", "t2v")
    assert may_thue.DOC_CHU_CU in can and "qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors" not in can and "goc" not in can.values()
    assert {m["ten"] for m in tai_model.doc_khoa() if m["nhom"] == "kieu-phim"} | {c["tang_toc"][0] for c in kho.che_do["cach"].values() if c.get("tang_toc")} <= set(can)
    # Cách chạy có model riêng (PRISM của chế độ chi tiết cao) thì máy thuê tải cả model đó.
    assert can["PRISM_DMAD_PDMD_int8.safetensors"] == "chi-tiet"
    # LoRA tăng tốc không chế độ nào dùng thì không tải.
    assert "pika_h3_flex_fl2va_v1_bf16.safetensors" not in can
    with pytest.raises(SystemExit):
        KhoModel(CauHinh(models=[tmp_path], bo_doc_chu="minimax_h3_video_vae_int8_convrot.safetensors"))


@pytest.mark.parametrize("dc,duoc", [("EUR-IS-1", True), ("EUR-NO-2", True), ("CA-MTL-3", True), ("AP-JP-1", True), ("AP-IN-1", True),
                                     ("OC-AU-1", True), ("SEA-SG-1", True), ("SA-BR-1", True), ("EUR-CH-1", True), ("EUR-GB-1", False), ("AP-KR-1", False), ("EU-NL-1", False),
                                     ("US-TX-3", False), ("US-CA-2", False), ("EU-RO-1", False), ("EU-SE-1", False), ("EUR-FR-1", False), ("", False), (None, False), ("IS", False)])
def test_chi_chay_o_vung_giay_phep_cho_phep(dc, duoc):
    if duoc:
        may_thue.kiem_vung(dc)
    else:
        with pytest.raises(SystemExit):
            may_thue.kiem_vung(dc)


def test_chuan_bi_chon_bo_doc_chu_theo_card_va_dia_chi_cong_khai(tmp_path, monkeypatch):
    monkeypatch.setenv("RUNPOD_POD_ID", "abc123")
    monkeypatch.setenv("RUNPOD_DC_ID", "EUR-IS-1")
    monkeypatch.setattr(may_thue, "lay_selflift", lambda comfy: None)
    for cc, doi in (("8.9", may_thue.DOC_CHU_CU), ("12.0", "")):
        monkeypatch.setattr(may_thue.subprocess, "run", lambda *a, cc=cc, **k: types.SimpleNamespace(stdout=f"{cc}\n"))
        ch = CauHinh()
        may_thue.chuan_bi(ch)
        assert ch.bo_doc_chu == doi and ch.dia_chi_cong_khai == "https://abc123-8600.proxy.runpod.net"
    monkeypatch.setenv("RUNPOD_DC_ID", "US-CA-2")
    with pytest.raises(SystemExit):
        may_thue.chuan_bi(CauHinh())


@pytest.fixture
def moi_truong(tmp_path, monkeypatch):
    """Thư mục models chỉ có một phần; `co` chỉ xem tệp có hay không, khỏi tạo tệp hàng chục GB. Singularity V3 cũng thiếu."""
    khoa = tai_model.doc_khoa()
    for t in khoa[2:]:
        if t["nhom"] == "singularity":
            continue
        f = tmp_path / "models" / t["thu_muc"] / t["ten"]
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x")
    monkeypatch.setattr(KhoModel, "co", lambda self, ten: ten in self.khoa and any((m / self.khoa[ten]["thu_muc"] / ten).is_file() for m in self.ch.models))
    return tmp_path


def test_tai_model_ngam_thi_bao_phan_tram_va_chua_nhan_viec(moi_truong, monkeypatch):
    cho, da_tai = threading.Event(), []

    def tai_gia(muc, dich, bao, truc_tiep):
        assert truc_tiep, "máy thuê phải ghi thẳng tên cuối"
        bao(muc["co"] // 2)
        assert cho.wait(10)
        dich.write_bytes(b"x")
        da_tai.append(muc["ten"])

    monkeypatch.setattr(tai_model, "tai", tai_gia)
    ch = CauHinh(khoa=KHOA, du_lieu=moi_truong / "du-lieu", models=[moi_truong / "models"], tai_model=True)
    with TestClient(tao_app(ch, MayComfy(ch)), headers={"Authorization": f"Bearer {KHOA}"}) as c:
        time.sleep(0.3)
        s = c.get("/v1/health").json()
        assert s["ok"] and not s["ready"] and s["models"]["downloading"] and 0 < s["models"]["done_bytes"] < s["models"]["total_bytes"]
        r = c.post("/v1/videos", json={"prompt": "A dog runs.", "resolution": "480p"})
        assert r.status_code == 503 and r.json()["error"]["code"] == "MODELS_DOWNLOADING"
        cho.set()
        for _ in range(50):
            if (s := c.get("/v1/health").json())["ready"]:
                break
            time.sleep(0.1)
        assert s["ready"] and not s["models"]["downloading"] and s["models"]["done_bytes"] == s["models"]["total_bytes"]
        # Chỉ tải phần thiếu mà API cần: bộ đọc chữ int8 cho card cũ không cần nên không tải. Singularity V3 thiếu nhưng là tùy chọn:
        # máy thuê vẫn báo sẵn sàng và không tự tải 21 GB.
        assert set(da_tai) == {t["ten"] for t in tai_model.doc_khoa()[:2]} - {may_thue.DOC_CHU_CU}


def test_tai_model_hong_thi_bao_loi(moi_truong, monkeypatch):
    def tai_hong(muc, dich, bao, truc_tiep):
        raise tai_model.LoiTai(f"{muc['ten']} sai mã kiểm")

    monkeypatch.setattr(tai_model, "tai", tai_hong)
    ch = CauHinh(khoa=KHOA, du_lieu=moi_truong / "du-lieu", models=[moi_truong / "models"], tai_model=True)
    with TestClient(tao_app(ch, MayComfy(ch)), headers={"Authorization": f"Bearer {KHOA}"}) as c:
        for _ in range(50):
            if (s := c.get("/v1/health").json())["models"]["error"]:
                break
            time.sleep(0.1)
        assert not s["ready"] and "sai mã kiểm" in s["models"]["error"]
        r = c.post("/v1/videos", json={"prompt": "A dog runs.", "resolution": "480p"})
        assert r.status_code == 503 and r.json()["error"]["code"] == "MODELS_DOWNLOAD_FAILED"


def test_ranh_qua_han_thi_tat_han_api(tmp_path):
    da_tat = threading.Event()
    ch = CauHinh(khoa=KHOA, du_lieu=tmp_path / "du-lieu", models=[tmp_path], tu_thoat_phut=0.02)
    with TestClient(tao_app(ch, MayComfy(ch), tat=da_tat.set)) as c:
        con = c.get("/v1/health").json()["idle_exit_seconds"]
        assert con is not None and 0 <= con <= 2
        assert da_tat.wait(10)


def test_may_nha_khong_tu_tat_va_khong_tai(tmp_path):
    ch = CauHinh(khoa=KHOA, du_lieu=tmp_path / "du-lieu", models=[tmp_path])
    with TestClient(tao_app(ch, MayComfy(ch))) as c:
        s = c.get("/v1/health").json()
        assert s["ready"] and s["models"] is None and s["idle_exit_seconds"] is None and s["region"] is None


def test_doi_khoa_lora_giu_nguyen_so_lieu(tmp_path):
    dau = json.dumps({"__metadata__": {"a": "b"}, "blocks.3.attn.q.lora_A.default.weight": {"dtype": "F32", "shape": [1], "data_offsets": [0, 4]}}).encode()
    vao = tmp_path / "vao.safetensors"
    vao.write_bytes(len(dau).to_bytes(8, "little") + dau + b"\x01\x02\x03\x04")
    assert tai_model.doi_lora(str(vao), str(tmp_path / "ra.safetensors")) == 1
    ra = (tmp_path / "ra.safetensors").read_bytes()
    n = int.from_bytes(ra[:8], "little")
    assert list(json.loads(ra[8:8 + n])) == ["diffusion_model.blocks.3.attn.q.lora_A.weight"] and ra[8 + n:] == b"\x01\x02\x03\x04" and n % 8 == 0


def test_tai_thang_ten_cuoi_tai_tiep_duoc_va_kiem_ma(tmp_path, monkeypatch):
    """Giả curl: lần đầu đứt giữa chừng, lần sau tải tiếp vào chính tệp đó. Không có tệp tạm, không đổi tên."""
    noi_dung = b"mo hinh gia " * 1000
    muc = {"ten": "x.safetensors", "co": len(noi_dung), "sha256": __import__("hashlib").sha256(noi_dung).hexdigest(), "url": "https://vi-du.invalid/x"}
    lan = []

    class CurlGia:
        def __init__(self, lenh, **k):
            ra = pathlib.Path(lenh[lenh.index("-o") + 1])
            lan.append(ra.name)
            co = ra.stat().st_size if ra.exists() else 0
            ra.write_bytes(noi_dung[:len(noi_dung) // 2] if not lan[1:] else noi_dung[: co] + noi_dung[co:])

        def poll(self):
            return 0

    monkeypatch.setattr(tai_model.subprocess, "Popen", CurlGia)
    monkeypatch.setattr(tai_model.time, "sleep", lambda s: None)
    dich = tmp_path / "x.safetensors"
    tai_model.tai(muc, dich, truc_tiep=True)
    assert dich.read_bytes() == noi_dung and lan == ["x.safetensors", "x.safetensors"] and list(tmp_path.iterdir()) == [dich]
    muc["sha256"] = "0" * 64
    dich.unlink()
    with pytest.raises(tai_model.LoiTai):
        tai_model.tai(muc, dich, truc_tiep=True)
    assert not dich.exists(), "sai mã kiểm thì xóa để lần sau tải lại"


@pytest.mark.parametrize("card,dat,dep,nhanh", [(32, "", "goc", "sol"), (45, "", "goc", "sol"), (None, "", "goc", "sol"), (24, "", "goc", "goc"),
                                               (24, "sol", "sol", "sol"), (32, "goc", "goc", "goc")])
def test_chon_bo_giai_ma_theo_che_do_va_card(tmp_path, card, dat, dep, nhanh):
    kho = KhoModel(CauHinh(models=[tmp_path], giai_ma=dat), card)
    ten = {q: kho.tep_cho(q)["vae_hinh"] for q in ("dep", "nhanh")}
    assert {q: "sol" if "sol_vae" in t else "goc" for q, t in ten.items()} == {"dep": dep, "nhanh": nhanh}
    assert not any(k.startswith("vae_hinh_") for k in kho.tep_cho("dep")) and ten["dep"] in kho.thieu("dep", "t2v") and ten["nhanh"] in kho.thieu("nhanh", "t2v")
    # Máy thuê tải đủ bộ giải mã của cả hai chế độ, không thừa.
    can = {m["ten"] for m in tai_model.can_cho_api(kho.che_do, kho.kieu, kho.khoa)}
    assert {t for t in can if t.startswith("minimax_h3_") and "_vae_" in t and "audio" not in t} == set(ten.values())


def test_giai_ma_la_thi_khong_khoi_dong(tmp_path):
    with pytest.raises(SystemExit):
        tao_app(CauHinh(khoa=KHOA, du_lieu=tmp_path, giai_ma="nhanh"))
