"""Góc máy khác cho clip có sẵn (operation `angle`): lời dẫn, quy trình, soát lỗi, và chạy trọn qua API với ComfyUI giả."""
import subprocess

import pytest
from test_api import cho, dat, moi, quy_trinh  # noqa: F401  (moi là fixture dùng chung)

from h3api import goc_may
from h3api.graph import ViecVe, dung, khung_hop_le
from h3api.loi import Loi
from h3api.media import CongCu

MAY = "behind the two men at the back of the shop, looking past their backs out to the street, the big man on the left"
CD = {"cach": "thang", "bo_mau": "euler", "buoc": 8, "shift_hinh": 12.0, "shift_tieng": 3.0}
TEP = {k: k for k in ("model", "clip", "vae_hinh", "vae_tieng", "phong_to")}


@pytest.fixture(scope="module")
def goc(moi):
    """Clip ngang 30 khung/giây có tiếng, clip dọc câm, clip có chỗ cắt cảnh, một ảnh, một tệp tiếng."""
    c, _, _, d = moi
    ff = lambda ten, *v: subprocess.run(["ffmpeg", "-y", "-v", "error", *v, str(d / ten)], check=True)  # noqa: E731
    dai = "gradients=s=640x360:r=30:d=3:c0=black:c1=white:x0=0:y0=0:x1=639:y1=0:speed=0.00001"
    ff("ngang.mp4", "-f", "lavfi", "-i", dai, "-f", "lavfi", "-i", "sine=d=3")
    ff("doc.mp4", "-f", "lavfi", "-i", "testsrc=s=360x640:r=24:d=2")
    ff("cat.mp4", "-f", "lavfi", "-i", "color=black:s=640x360:r=24:d=1", "-f", "lavfi", "-i", "color=white:s=640x360:r=24:d=1", "-filter_complex", "[0][1]concat")
    ff("nen.png", "-f", "lavfi", "-i", "color=red:s=1280x720", "-frames:v", "1")
    ff("tieng.wav", "-f", "lavfi", "-i", "sine=d=3")
    return {t: c.post("/v1/files", content=(d / f).read_bytes()).json()["id"] for t, f in (("ngang", "ngang.mp4"), ("doc", "doc.mp4"), ("cat", "cat.mp4"), ("nen", "nen.png"), ("tieng", "tieng.wav"))}


# ---------- Lời dẫn ----------
def test_loi_dan_ghi_cho_dat_may_anh_nen_va_mot_cu_lien():
    chu, bao = goc_may.loi_dan("The slim man is @Image 1. He whispers a plan", MAY, True, [("", False), ("a heavyset man", False), ("the shop front", True)])
    assert f"seen from {MAY}, with exactly the camera position and framing of <Picture 3>." in chu and "side by side" in chu and "The right view is a second camera" in chu
    assert "He whispers a plan. " in chu and "<Picture 2> shows a heavyset man; keep that exact appearance." in chu and "the place shown in <Picture 3> (the shop front)" in chu
    assert chu.count("<Picture 1>") == 1, "ảnh đã được nhắc trong lời dẫn thì không thêm câu nữa"
    assert "It is one unbroken take: this view keeps this same camera position from the first frame to the last, with no cut" in chu and bao == []


def test_loi_dan_clip_doc_may_chuyen_dong_va_danh_sach_app_chen():
    chu, bao = goc_may.loi_dan("REFERENCE MEDIA:\n<Picture 1> — Mặt Lộc\n\nA man walks.", "a slow orbit around the man at chest height, starting on his left side and ending behind him", False, [("", False)])
    assert "one above the other" in chu and "horizontal divider" in chu and "The bottom view is a second camera" in chu
    assert "is one continuous shot from the first frame" in chu and "keeps this same camera position" not in chu
    assert "REFERENCE MEDIA" not in chu and "<Picture 1> shows Mặt Lộc;" in chu
    assert len(bao) == 1 and "background" in bao[0]


def test_loi_dan_thieu_hoac_sai_thi_chan():
    for canh, may, anh, ma in ((" ", MAY, [], "PROMPT_EMPTY"), ("x", None, [], "CAMERA_MISSING"), ("Theo @Image 2.", MAY, [("", False)], "PROMPT_MISSING_REFERENCE"),
                               ("x", "like <Video 1>", [], "PROMPT_MISSING_REFERENCE"), ("subject_definitions:\nx", MAY, [], "PROMPT_WRONG_FORMAT"), ("x" * 20_000, MAY, [], "PROMPT_TOO_LONG")):
        with pytest.raises(Loi) as e:
            goc_may.loi_dan(canh, may, True, anh)
        assert e.value.ma == ma
    bao = goc_may.loi_dan("Hai người ngồi.", "reverse angle", True, [])[1]
    assert len(bao) == 3 and "hơi ngắn" in bao[0], bao


# ---------- Quy trình ----------
def test_khung_doi_chia_het_o_latent_va_du_cho_cat_khe():
    for rong, cao, ngang in ((1376, 768, True), (864, 480, True), (480, 864, False), (1088, 1920, False)):
        lon_r, lon_c, bat_dau = goc_may.khung_doi(rong, cao, ngang)
        assert lon_r % 32 == lon_c % 32 == bat_dau % 32 == 0
        nua = (lon_r - bat_dau, lon_c) if ngang else (lon_r, lon_c - bat_dau)
        assert nua == ((rong + goc_may.DU, cao) if ngang else (rong, cao + goc_may.DU)) and bat_dau == (rong if ngang else cao) + goc_may.KHE


@pytest.mark.parametrize("anh,tieng", [(["a", "b"], "t.wav"), ([], None)])
def test_quy_trinh_khoa_clip_goc_va_chi_giu_goc_moi(anh, tieng):
    v = ViecVe(che_do="angle", loi_dan="x", rong=1376, cao=768, khung=120, hat=1, anh=anh, tong=158, goc={"video": "g.mp4", "tieng": tieng, "dau": 24, "ngang": True})
    g = dung(v, CD, TEP, [("a", 1.0)])
    for nut in g.values():
        for x in nut["inputs"].values():
            assert not (isinstance(x, list) and x[0] not in g)
    assert g["dieu_kien"]["class_type"] == ("MiniMaxH3ReferenceToVideo" if anh else "MiniMaxH3ImageToVideo")
    assert g["dieu_kien"]["inputs"]["width"] == 2848 and g["dat_goc"]["inputs"]["bat_dau"] == 1408 and ("audio" in g["dat_goc"]["inputs"]) == bool(tieng)
    assert g["lay_mau"]["inputs"]["latent_image"] == ["dat_goc", 0]
    assert g["cat_goc"]["class_type"] == "NtsH3CatGoc" and {k: g["cat_goc"]["inputs"][k] for k in ("bat_dau", "rong", "cao", "ngang")} == {"bat_dau": 1408, "rong": 1376, "cao": 768, "ngang": True}
    assert "cat_hinh" not in g and g["ghep"]["inputs"]["images"] == ["cat_goc", 0] and (g["cat_goc"]["inputs"]["dau"], g["cat_goc"]["inputs"]["so_khung"]) == (24, 120)
    assert (g["cat_tieng"]["inputs"]["start_index"], g["cat_tieng"]["inputs"]["duration"]) == (1.0, 5.0)
    assert g["cat_tieng"]["inputs"]["audio"] == (["tieng_goc", 0] if tieng else ["giai_ma_tieng", 0])
    with pytest.raises(ValueError):
        dung(v, {**CD, "cach": "selflift", "buoc_nho": 6, "ti_le_nho": 0.6}, TEP, [])


# ---------- Soát video ra ----------
def _dai(n, doi=False):
    hang = bytes(range(0, 256, 8))
    return [(hang[::-1] if doi else hang) * 18] * n


def _khac(n):
    return [bytes((37 * i * i) % 251 for i in range(32 * 18))] * n


def test_soat_thay_lat_guong_chep_goc_va_tu_cat():
    assert "lật gương" in goc_may.soat(_dai(40), _dai(40, True))[0]
    bao = goc_may.soat(_dai(100), _dai(50) + _khac(50))
    assert "52%" in bao[0] and "giây 2,08" in bao[1]
    assert goc_may.soat(_dai(40), _khac(40)) == [] and goc_may.soat([], []) == []


# ---------- Chạy trọn qua API ----------
def test_goc_may_khac_tra_dung_do_dai_va_tieng_clip_goc(moi, goc):
    c, _, may, d = moi
    v = cho(c, dat(c, prompt="Two men talk.", camera=MAY, seed=5, files=[{"id": goc["ngang"], "role": "source_clip"}, {"id": goc["nen"], "role": "background"}]).json()["id"])
    assert v["status"] == "succeeded" and v["operation"] == "angle" and (v["width"], v["height"], v["seconds"]) == (864, 480, 3.0) and v["warnings"] == [], v
    assert not v["continuable"]
    g = quy_trinh(d, v["id"])
    assert g["lora1"]["inputs"]["lora_name"].startswith("minimax_h3_ref2v_turbo_fusion") and "luu_latent" not in g and "sol_vae" not in g["vae"]["inputs"]["vae_name"]
    nguon = CongCu().do(may.vao / g["goc"]["inputs"]["file"])
    assert (nguon.rong, nguon.cao, nguon.khung, nguon.fps) == (864, 480, khung_hop_le(72), 24.0) and not nguon.co_tieng
    assert g["cat_goc"]["inputs"]["dau"] == 0, "có ảnh nền thì không cần đứng yên ở đầu"
    assert abs(CongCu().do(may.vao / g["tieng_goc"]["inputs"]["audio"]).giay - khung_hop_le(72) / 24) < 0.01
    (d / "ra.mp4").write_bytes(c.get(v["outputs"][0]).content)
    assert CongCu().do(d / "ra.mp4").khung == 72
    r = dat(c, continue_from=v["id"], quality="nhanh")
    assert r.status_code == 409 and r.json()["error"]["code"] == "CONTINUE_SOURCE_NOT_READY" and "góc máy khác" in r.json()["error"]["message"]


def test_clip_doc_cam_khong_anh_nen(moi, goc):
    c, _, may, d = moi
    v = cho(c, dat(c, prompt="A test card.", camera=MAY, quality="nhanh", files=[{"id": goc["doc"], "role": "source_clip"}]).json()["id"])
    g = quy_trinh(d, v["id"])
    assert v["status"] == "succeeded" and (v["width"], v["height"], v["seconds"]) == (480, 864, 2.0)
    assert g["lora1"]["inputs"]["lora_name"].startswith("minimax_h3_fl2v_turbo") and g["cat_goc"]["inputs"]["bat_dau"] == 896 and not g["cat_goc"]["inputs"]["ngang"] and "tieng_goc" not in g
    # Không có ảnh nền: clip gốc đứng yên 24 khung ở đầu, video ra cắt bỏ đúng phần đó.
    k = CongCu().khung_nho(may.vao / g["goc"]["inputs"]["file"], 32, 18)
    assert len(k) == khung_hop_le(48 + 24) == g["dieu_kien"]["inputs"]["length"] and k[0] == k[23] and k[24] != k[40]
    assert (g["cat_goc"]["inputs"]["dau"], g["cat_goc"]["inputs"]["so_khung"]) == (24, 48)
    assert any("background" in w for w in v["warnings"]) and any("không có tiếng" in w for w in v["warnings"])


def test_canh_bao_lat_guong_va_clip_goc_co_cho_cat(moi, goc):
    c = moi[0]
    v = cho(c, dat(c, prompt="LATGUONG", camera=MAY, files=[{"id": goc["ngang"], "role": "source_clip"}, {"id": goc["nen"], "role": "background"}]).json()["id"])
    assert v["status"] == "succeeded" and len(v["warnings"]) == 1 and "lật gương" in v["warnings"][0], v
    v = dat(c, prompt="x", camera=MAY, files=[{"id": goc["cat"], "role": "source_clip"}, {"id": goc["nen"], "role": "background"}]).json()
    assert any("cắt cảnh ở giây 1,00" in w for w in v["warnings"]), v
    cho(c, v["id"])


def test_yeu_cau_goc_may_sai_bi_chan(moi, goc):
    c = moi[0]
    clip, nen = {"id": goc["ngang"], "role": "source_clip"}, {"id": goc["nen"], "role": "background"}
    for goi, ma in (({"files": [clip]}, "CAMERA_MISSING"), ({"camera": MAY}, "FILES_CONFLICT"), ({"files": [nen]}, "FILES_CONFLICT"), ({"operation": "angle"}, "FILES_CONFLICT"),
                    ({"files": [clip, clip], "camera": MAY}, "TOO_MANY_FILES"), ({"files": [clip, nen, nen], "camera": MAY}, "TOO_MANY_FILES"),
                    ({"files": [clip, {"id": goc["doc"]}], "camera": MAY}, "FILES_CONFLICT"), ({"files": [clip, {"id": goc["tieng"]}], "camera": MAY}, "FILES_CONFLICT"),
                    ({"files": [clip, {"id": goc["nen"], "role": "first_frame"}], "camera": MAY}, "FILES_CONFLICT"), ({"files": [{**nen, "role": "source_clip"}], "camera": MAY}, "FILE_WRONG_TYPE"),
                    ({"files": [clip], "camera": MAY, "operation": "r2v"}, "OPERATION_MISMATCH"), ({"files": [clip], "camera": MAY, "quality": "chi_tiet"}, "QUALITY_UNSUPPORTED"),
                    ({"files": [clip], "camera": "a naked woman seen from behind"}, "CONTENT_BLOCKED"), ({"files": [clip], "camera": MAY, "loras": [{"name": "la.safetensors", "strength": 1}]}, "LORA_UNKNOWN")):
        r = dat(c, **goi)
        assert r.status_code >= 400 and r.json()["error"]["code"] == ma, (goi, r.text)


def test_kha_nang_co_goc_may_khac(moi):
    v = moi[0].get("/v1/capabilities").json()
    assert v["modes"]["dep"]["angle"]["ready"] and v["modes"]["nhanh"]["angle_text"]["ready"] and "angle" not in v["modes"]["chi_tiet"]
    assert v["new_angle"] == {"ready": False, "max_frames": 362}, "máy kiểm thử không có bộ nút"


def test_clip_xoay_doc_bang_dien_thoai_do_dung_co(tmp_path):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=s=640x360:r=24:d=2", str(tmp_path / "a.mp4")], check=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-display_rotation", "90", "-i", str(tmp_path / "a.mp4"), "-c", "copy", str(tmp_path / "b.mp4")], check=True)
    do = CongCu().do(tmp_path / "b.mp4")
    assert (do.rong, do.cao, do.khung) == (360, 640, 48)


# ---------- Nút ComfyUI (chỉ chạy khi có torch, tức bằng Python của ComfyUI) ----------
def test_nut_cat_bo_vien_den_giu_nguyen_khung_sach():
    torch = pytest.importorskip("torch")
    import importlib.util

    from h3api.cau_hinh import GOC
    spec = importlib.util.spec_from_file_location("nut_goc", GOC / "comfy-nut/nts-h3-noi/goc_may.py")
    nut = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nut)
    nua = torch.rand(9, 480, 928, 3) * 0.6 + 0.3
    ca = lambda n: torch.cat([torch.zeros(9, 480, 896, 3), n], 2)  # noqa: E731
    lay = lambda n, dau=0: nut.CatGoc().chay(ca(n), 896, 864, 480, True, dau, 9 - dau)[0]  # noqa: E731
    assert torch.equal(lay(nua), nua[:, :, -864:])
    khe = nua.clone()
    khe[:, :, :33] = 0
    assert torch.equal(lay(khe), nua[:, :, -864:]), "khe lấn vào phần vẽ dư thì không phải phóng hình"
    lac = nua.clone()
    lac[:3] = lac[:3] * 0.3
    assert torch.equal(lay(lac, 2)[0], nua[3, :, -864:]) and torch.equal(lay(lac, 2)[1:], nua[3:, :, -864:]), "khung lọt góc rộng thay bằng khung đúng góc đầu tiên"
    assert torch.equal(lay(lac), lac[:, :, -864:]), "không đứng yên ở đầu thì không sửa khung nào"
    bo = nua.clone()
    bo[:, :3] = bo[:, :, -4:] = 0
    y, x = torch.meshgrid(torch.arange(30), torch.arange(30), indexing="ij")
    bo[:, 3:33, -34:-4][:, (x.square() + (29 - y).square()) > 29 ** 2] = 0
    tren, duoi, trai, phai = nut.hop_sach(bo.amax(dim=(0, 3)))
    assert float(bo[:, tren:duoi, trai:phai].min()) > 0.2 and tren < 28, "góc bo tròn phải sạch hẳn"
    khe[:, :, -54:] = khe[:, :3] = khe[:, -4:] = 0
    assert nut.hop_sach(khe.amax(dim=(0, 3))) == (5, 474, 35, 872)
    assert nut.hop_sach(torch.cat([torch.zeros(480, 300), torch.ones(480, 628)], 1)) == (0, 480, 0, 928), "mảng tối rộng là của cảnh, không phải viền"
