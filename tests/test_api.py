import json
import pathlib
import socket
import subprocess
import sys
import threading
import time

import pytest
from fastapi.testclient import TestClient

from h3api.app import tao_app
from h3api.cau_hinh import GOC, CauHinh
from h3api.comfy import MayComfy
from h3api.dat_viec import KhoModel
from h3api.media import CongCu

KHOA = "k" * 40


class MayGia(MayComfy):
    def lenh(self):
        thuc = super().lenh()
        return [sys.executable, str(GOC / "tests" / "comfy_gia.py"), *thuc[2:]]


def cong_trong() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def moi(tmp_path_factory):
    d = tmp_path_factory.mktemp("h3")
    # Model giả dài 1 byte; phần so cỡ thật của tệp kiểm riêng ở test_thieu_model.
    for t in json.loads((GOC / "config/models.lock.json").read_text(encoding="utf-8"))["tep"]:
        f = d / "models" / t["thu_muc"] / t["ten"]
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"x")
    ch = CauHinh(khoa=KHOA, du_lieu=d / "du-lieu", comfy=d, comfy_cong=cong_trong(), models=[d / "models"])
    may = MayGia(ch)
    vao = pytest.MonkeyPatch()
    vao.setattr(KhoModel, "co", lambda self, ten: ten in self.khoa and any((m / self.khoa[ten]["thu_muc"] / ten).is_file() for m in self.ch.models))
    with TestClient(tao_app(ch, may), headers={"Authorization": f"Bearer {KHOA}"}) as c:
        yield c, ch, may, d
    vao.undo()


@pytest.fixture(scope="module")
def tep(moi):
    """Gửi sẵn một ảnh 16:9, một ảnh vuông, một video 30 khung/giây, một tệp tiếng."""
    c, _, _, d = moi
    ff = lambda ten, *v: subprocess.run(["ffmpeg", "-y", "-v", "error", *v, str(d / ten)], check=True)  # noqa: E731
    ff("a.png", "-f", "lavfi", "-i", "color=red:s=1280x720", "-frames:v", "1")
    ff("vuong.jpg", "-f", "lavfi", "-i", "color=blue:s=600x600", "-frames:v", "1")
    ff("v.mp4", "-f", "lavfi", "-i", "testsrc=s=640x360:r=30:d=3")
    ff("t.wav", "-f", "lavfi", "-i", "sine=d=4")
    ra = {}
    for ten in ("a.png", "vuong.jpg", "v.mp4", "t.wav"):
        r = c.post("/v1/files", content=(d / ten).read_bytes())
        assert r.status_code == 201, r.text
        ra[ten.split(".")[0]] = r.json()["id"]
    return ra


def cho(c, ma, het=40):
    for _ in range(het * 10):
        v = c.get(f"/v1/videos/{ma}").json()
        if v["status"] not in ("queued", "running"):
            return v
        time.sleep(0.1)
    raise AssertionError(v)


def dat(c, **k):
    return c.post("/v1/videos", json={"prompt": "A dog runs.", "resolution": "480p", **k})


def quy_trinh(d, ma):
    return json.loads((d / "du-lieu" / "comfy" / f"{ma}.json").read_text(encoding="utf-8"))


def test_thieu_model_hoac_tep_tai_do_thi_bao_ten_tep(tmp_path):
    kho = KhoModel(CauHinh(models=[tmp_path]))
    ten = "Motion_Repair_V2.safetensors"
    (tmp_path / "loras").mkdir()
    (tmp_path / "loras" / ten).write_bytes(b"x")
    assert not kho.co(ten) and "minimax_h3_latent_upscaler_3d_conv_v1_fp16.safetensors" in kho.thieu("dep", "t2v") and "minimax_h3_latent_upscaler_3d_conv_v1_fp16.safetensors" not in kho.thieu("nhanh", "t2v")


def test_khong_co_khoa_thi_khong_vao_duoc(moi):
    c = moi[0]
    for dau in ({"Authorization": ""}, {"Authorization": "Bearer sai"}, {"Authorization": f"Basic {KHOA}"}):
        for goi in (lambda: c.get("/v1/capabilities", headers=dau), lambda: c.post("/v1/files", content=b"x" * 100, headers=dau), lambda: c.post("/v1/videos", json={}, headers=dau)):
            assert goi().status_code == 401
    assert c.get("/v1/health", headers={"Authorization": ""}).json()["ok"] is True


def test_mo_ra_mang_ma_thieu_khoa_thi_khong_khoi_dong(tmp_path):
    for khoa in ("", "ngan", "x" * 25):
        with pytest.raises(SystemExit):
            tao_app(CauHinh(khoa=khoa, dia_chi="0.0.0.0", du_lieu=tmp_path))


def test_kha_nang_noi_dung_thu_dang_co(moi):
    v = moi[0].get("/v1/capabilities").json()
    assert v["modes"]["dep"]["r2v"] == {"ready": True, "missing": []} and v["limits"]["images"] == 9 and "Motion_Repair_V2.safetensors" in v["loras"]


def test_tu_chu_toi_video_dung_5_giay(moi):
    c, _, _, d = moi
    v = dat(c, seconds=5, seed=7).json()
    assert v["status"] == "queued" and v["seed"] == 7
    x = cho(c, v["id"])
    assert x["status"] == "succeeded" and x["progress"] == 100 and (x["width"], x["height"]) == (864, 480), x
    r = c.get(x["outputs"][0])
    (d / "ra.mp4").write_bytes(r.content)
    do = CongCu().do(d / "ra.mp4")
    assert r.headers["content-type"] == "video/mp4" and do.khung == 120 and abs(do.giay - 5) <= 0.1 and do.co_tieng
    assert c.get(x["outputs"][0], headers={"Range": "bytes=0-99"}).status_code == 206


def test_moi_do_dai_deu_dung_so_khung_va_tat_tieng(moi):
    c, _, _, d = moi
    for giay in (4, 9, 15):
        v = cho(c, dat(c, seconds=giay, generate_audio=False, quality="nhanh").json()["id"])
        (d / "ra.mp4").write_bytes(c.get(v["outputs"][0]).content)
        do = CongCu().do(d / "ra.mp4")
        assert do.khung == giay * 24 and not do.co_tieng


def test_anh_dau_cuoi_va_anh_khac_ti_le(moi, tep):
    c, _, _, d = moi
    v = cho(c, dat(c, files=[{"id": tep["a"], "role": "first_frame"}, {"id": tep["vuong"], "role": "last_frame"}]).json()["id"])
    g = quy_trinh(d, v["id"])
    assert v["operation"] == "i2v" and g["ghim_cuoi"]["inputs"]["frame_idx"] == 119 and g["anh_dau_vua"]["inputs"]["crop"] == "center"
    assert g["dieu_kien"]["inputs"]["prompt"].startswith("How the reference pictures align") and any("cắt bớt mép" in w for w in v["warnings"])


def test_anh_video_tieng_tham_chieu_va_nhep_moi(moi, tep):
    c, _, _, d = moi
    v = cho(c, dat(c, prompt="@Image 1 talks, moving like @Video 1.", style="nguoi_that", files=[{"id": tep["t"], "role": "drive_audio"}, {"id": tep["a"], "note": "an old woman"}, {"id": tep["v"]}]).json()["id"])
    g = quy_trinh(d, v["id"])
    k = g["dieu_kien"]["inputs"]
    assert v["operation"] == "r2v" and "<Picture 1>: an old woman" in k["prompt"] and "<Audio 1>: fully_copy" in k["prompt"]
    assert g["video1"]["inputs"]["file"].endswith(".24fps-blocking.mp4") and g["tieng_goc"]["inputs"]["audio"] == tep["t"]
    assert abs(CongCu().do(d / "du-lieu/tep" / g["video1"]["inputs"]["file"]).fps - 24) < 0.01


def test_cach_chay_theo_noi_dung_yeu_cau(moi, tep, monkeypatch):
    """Có video khối thì hai chặng để bám khung; chỉ có ảnh thì chạy thẳng để mặt sạch; bản nháp dùng Pika; LoRA kiểu phim chỉ gắn ở chế độ đẹp."""
    c, _, _, d = moi
    khoi, anh = [{"id": tep["a"]}, {"id": tep["v"]}], [{"id": tep["a"]}]
    for tep_gui, q, nut, dau in ((khoi, "dep", "SelfLiftH3Sampler", "minimax_h3_dmad"), (anh, "dep", "SamplerCustomAdvanced", "minimax_h3_ref2v_turbo_fusion"), (khoi, "nhanh", "SamplerCustomAdvanced", "pika_h3_flex_ref2va"), ([], "nhanh", "SamplerCustomAdvanced", "minimax_h3_fl2v_turbo")):
        v = cho(c, dat(c, files=tep_gui, quality=q, style="hanh_dong").json()["id"])
        g = quy_trinh(d, v["id"])
        assert g["lay_mau"]["class_type"] == nut and g["lora1"]["inputs"]["lora_name"].startswith(dau), (q, v["loras"])
        assert ("lora2" in g) == (q == "dep"), v["loras"]


def test_video_khoi_thu_ve_480_va_giu_co_goc_khi_xin(tmp_path):
    c = CongCu()
    for co, ngan, doi in (("1280x720", 480, (854, 480)), ("720x1280", 480, (480, 854)), ("640x360", 480, (640, 360)), ("1280x720", None, (1280, 720))):
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"testsrc=s={co}:r=30:d=2", str(tmp_path / "v.mp4")], check=True)
        c.video_24(tmp_path / "v.mp4", tmp_path / "r.mp4", ngan)
        do = c.do(tmp_path / "r.mp4")
        assert abs(do.rong - doi[0]) <= 2 and abs(do.cao - doi[1]) <= 2 and do.khung == 48, (co, do)


def test_gui_trung_khong_tao_hai_viec(moi):
    c = moi[0]
    a, b = (dat(c, client_request_id="cung-ma", seed=1).json() for _ in range(2))
    assert a["id"] == b["id"]
    assert dat(c, client_request_id="cung-ma", seed=2).status_code == 409
    cho(c, a["id"])


def test_health_bao_model_da_nap_va_viec_dang_chay(moi):
    c, _, may, _ = moi
    ma = dat(c, prompt="CHAM").json()["id"]
    for _ in range(200):
        j = c.get("/v1/health", headers={"Authorization": ""}).json()["job"]
        if j and j["stage"] == "sampling":
            break
        time.sleep(0.05)
    assert j["stage"] == "sampling" and j["progress"] > 0 and j["seconds"] >= 0 and set(j) == {"stage", "progress", "seconds"}, "health không cần khóa nên không lộ mã việc"
    assert c.get(f"/v1/videos/{ma}").json()["stage"] == "sampling"
    c.delete(f"/v1/videos/{ma}")
    assert cho(c, ma)["status"] == "cancelled"
    assert cho(c, dat(c).json()["id"])["status"] == "succeeded"
    s = c.get("/v1/health").json()
    assert s["warm"] is True and s["job"] is None
    may.tat()
    assert c.get("/v1/health").json()["warm"] is False, "tắt ComfyUI thì model rời card"


def test_huy_luc_cho_va_luc_chay(moi):
    c = moi[0]
    chay = dat(c, prompt="CHAM").json()["id"]
    sau = dat(c, prompt="second").json()
    assert sau["queue_position"] == 1 or c.get(f"/v1/videos/{sau['id']}").json()["queue_position"] == 1
    assert c.delete(f"/v1/videos/{sau['id']}").json()["status"] == "cancelled"
    while c.get(f"/v1/videos/{chay}").json()["progress"] < 80:
        time.sleep(0.05)
    c.delete(f"/v1/videos/{chay}")
    assert cho(c, chay)["status"] == "cancelled"
    assert cho(c, dat(c).json()["id"])["status"] == "succeeded", "hủy xong hàng chờ vẫn chạy tiếp"


@pytest.mark.parametrize("chu,ma", [("SAP", "ENGINE_LOST"), ("HETBONHO", "OUT_OF_MEMORY"), ("SAICO", "OUTPUT_MISMATCH"), ("TUCHOI", "ENGINE_REJECTED")])
def test_hong_thi_bao_ro_va_viec_sau_van_chay(moi, chu, ma):
    c = moi[0]
    v = cho(c, dat(c, prompt=chu).json()["id"])
    assert v["status"] == "failed" and v["error"]["code"] == ma and v["outputs"] == []
    assert c.get(f"/v1/videos/{v['id']}/content").status_code == 409
    assert cho(c, dat(c).json()["id"])["status"] == "succeeded"


@pytest.mark.parametrize("goi,ma", [
    ({"seconds": 3}, "INVALID_REQUEST"), ({"seconds": 16}, "INVALID_REQUEST"), ({"workflow": {}}, "INVALID_REQUEST"), ({"prompt": " "}, "PROMPT_EMPTY"),
    ({"loras": [{"name": "../../x.safetensors", "strength": 1}]}, "LORA_UNKNOWN"), ({"loras": [{"name": "pika_h3_flex_fl2va_v1_bf16.safetensors", "strength": 1}]}, "LORA_UNKNOWN"),
    ({"files": [{"id": "../../../x.png"}]}, "INVALID_REQUEST"), ({"files": [{"id": "0" * 32 + ".png"}]}, "FILE_NOT_FOUND"), ({"operation": "r2v"}, "OPERATION_MISMATCH"),
    ({"prompt": "Theo @Image 1."}, "PROMPT_MISSING_REFERENCE"), ({"prompt": "A naked woman dances."}, "CONTENT_BLOCKED"),
])
def test_yeu_cau_sai_bi_chan_truoc_khi_chay(moi, goi, ma):
    r = dat(moi[0], **goi)
    assert r.status_code >= 400 and r.json()["error"]["code"] == ma, r.text


def test_tep_gui_sai_bi_chan(moi, tep):
    c = moi[0]
    assert c.post("/v1/files", content=b"MZ" + b"\0" * 100).json()["error"]["code"] == "FILE_UNSUPPORTED"
    assert c.post("/v1/files", content=b"\x89PNG\r\n\x1a\n" + b"rac" * 50).json()["error"]["code"] == "MEDIA_UNREADABLE"
    assert dat(c, files=[{"id": tep["t"]}]).json()["error"]["code"] == "FILES_CONFLICT"
    assert dat(c, files=[{"id": tep["v"], "role": "first_frame"}]).json()["error"]["code"] == "FILE_WRONG_TYPE"
    assert not list((moi[3] / "du-lieu" / "tep").glob("*.dang-gui"))


def test_khoi_dong_lai_thi_viec_do_bao_hong_viec_cho_van_con(moi, tmp_path):
    _, ch, _, d = moi
    ch2 = CauHinh(khoa=KHOA, du_lieu=tmp_path / "dl", comfy=d, comfy_cong=cong_trong(), models=ch.models)
    from h3api.so_viec import SoViec
    so = SoViec(ch2.du_lieu / "viec.db")
    with TestClient(tao_app(ch2, MayGia(ch2)), headers={"Authorization": f"Bearer {KHOA}"}) as c:
        mau = so.lay(dat(c).json()["id"])["yeu_cau"]
    dang, _ = so.them(mau, None)
    so.bat_dau(dang["id"])
    cho_, _ = so.them(mau, None)
    so.dong()
    with TestClient(tao_app(ch2, MayGia(ch2)), headers={"Authorization": f"Bearer {KHOA}"}) as c:
        assert c.get(f"/v1/videos/{dang['id']}").json()["error"]["code"] == "SERVER_RESTARTED"
        assert cho(c, cho_["id"])["status"] == "succeeded"


def test_don_viec_va_tep_qua_han(moi, tep):
    c, ch, may, d = moi
    v = cho(c, dat(c).json()["id"])
    cu, ch.giu_gio = ch.giu_gio, 0
    try:
        dat(c, prompt="sau")
        for _ in range(100):
            if c.get(f"/v1/videos/{v['id']}").status_code == 404 and not (may.vao / tep["a"]).exists():
                break
            time.sleep(0.1)
        assert c.get(f"/v1/videos/{v['id']}").status_code == 404 and not (d / "du-lieu/video" / f"{v['id']}.mp4").exists()
        assert not (may.vao / tep["a"]).exists()
    finally:
        ch.giu_gio = cu


def test_ranh_thi_tra_card_va_viec_sau_tu_bat_lai(moi):
    c, ch, may, _ = moi
    assert cho(c, dat(c).json()["id"])["status"] == "succeeded" and may.song()
    ch.tra_card_phut = 0.02
    try:
        chay = next(t for t in threading.enumerate() if t.name == "bo-chay")
        chay.goi()
        for _ in range(100):
            if not may.song():
                break
            time.sleep(0.1)
        assert not may.song()
        assert cho(c, dat(c).json()["id"])["status"] == "succeeded"
    finally:
        ch.tra_card_phut = 10.0


def test_lenh_tat_khong_cat_ngang_viec_dang_chay(moi):
    c, ch, may, _ = moi
    lenh = []
    with TestClient(tao_app(CauHinh(**{**vars(ch), "du_lieu": ch.du_lieu.parent / "tat", "comfy_cong": cong_trong()}), None, lambda: lenh.append(1)), headers={"Authorization": f"Bearer {KHOA}"}) as rieng:
        assert rieng.post("/v1/shutdown", json={}).status_code == 202 and lenh == [1]
    ma = dat(c, prompt="CHAM").json()["id"]
    r = c.post("/v1/shutdown", json={})
    assert r.status_code == 409 and r.json()["error"]["code"] == "BUSY" and "1 video" in r.json()["error"]["message"]
    c.delete(f"/v1/videos/{ma}")
    assert cho(c, ma)["status"] == "cancelled"


def test_dep_dung_bo_giai_ma_goc_va_it_nen(moi):
    c, _, _, d = moi
    bo = c.get("/v1/capabilities").json()["decoders"]
    assert "sol_vae" not in bo["dep"]
    for q, crf in (("dep", 12.0), ("nhanh", None)):
        v = dat(c, quality=q, seconds=4).json()
        assert cho(c, v["id"])["status"] == "succeeded"
        g = quy_trinh(d, v["id"])
        assert g["vae"]["inputs"]["vae_name"] == bo[q] and g["luu"]["inputs"].get("format.codec.encoding.crf") == crf, q


def test_noi_tiep_video_truoc_lien_khung(moi):
    c, _, may, d = moi
    goc = json.loads((GOC / "config/che-do.json").read_text(encoding="utf-8"))["tep"]["vae_hinh_goc"]
    v1 = cho(c, dat(c, seconds=5, quality="nhanh").json()["id"])
    assert v1["status"] == "succeeded" and v1["continuable"] and (may.ra / "latent" / f"{v1['id']}.safetensors").is_file()
    v2 = cho(c, dat(c, seconds=5, quality="dep", continue_from=v1["id"]).json()["id"])
    assert v2["status"] == "succeeded" and (v2["continue_from"], v2["overlap_frames"]) == (v1["id"], 39), v2
    g = quy_trinh(d, v2["id"])
    # Video trước: H3 vẽ 124 khung, trả 120, còn 4 khung ẩn. Lượt nối cần 120 + 39 - 4 = 155 khung, H3 vẽ 158.
    assert g["dieu_kien"]["inputs"]["length"] == 158 and g["noi"]["class_type"] == "MiniMaxPrefixCacheApplier"
    assert (g["giai_ma"]["inputs"]["bat_dau"], g["giai_ma"]["inputs"]["so_khung"]) == (120, 120)
    assert g["noi_nap"]["inputs"]["latent_path"].endswith(f"{v1['id']}.safetensors") and g["vae"]["inputs"]["vae_name"] == goc
    assert g["lay_mau"]["class_type"] == "SamplerCustomAdvanced" and any("SelfLift" in w for w in v2["warnings"])
    (d / "ra.mp4").write_bytes(c.get(v2["outputs"][0]).content)
    assert CongCu().do(d / "ra.mp4").khung == 120
    # Nối lần hai từ video nối: bắt đầu ở khung 155 của latent lượt trước, đè 22 khung.
    v3 = cho(c, dat(c, seconds=4, quality="nhanh", continue_from=v2["id"], overlap_frames=22).json()["id"])
    g3 = quy_trinh(d, v3["id"])
    assert v3["status"] == "succeeded" and g3["giai_ma"]["inputs"]["bat_dau"] == 155 and g3["dieu_kien"]["inputs"]["length"] == 124
    assert g3["noi_cau"]["inputs"]["continuation_frames"] == "22" and not v3["warnings"]


def test_noi_tiep_bao_loi_ro(moi, tep):
    c, _, _, d = moi
    v1 = cho(c, dat(c, seconds=5, quality="nhanh").json()["id"])
    anh = c.post("/v1/files", content=(d / "a.png").read_bytes()).json()["id"]  # gửi lại: kiểm thử dọn tệp có thể đã xóa
    for k, ma, http in (({"continue_from": "00000000-0000-4000-8000-000000000000"}, "CONTINUE_SOURCE_NOT_FOUND", 404),
                        ({"continue_from": v1["id"], "resolution": "768p"}, "CONTINUE_MISMATCH", 409),
                        ({"continue_from": v1["id"], "files": [{"id": anh, "role": "first_frame"}]}, "FILES_CONFLICT", 400),
                        ({"continue_from": v1["id"], "seconds": 14}, "CONTINUE_TOO_LONG", 400)):
        r = dat(c, **{"quality": "nhanh", **k})
        assert (r.status_code, r.json()["error"]["code"]) == (http, ma), r.text
    assert "13 giây" in dat(c, quality="nhanh", continue_from=v1["id"], seconds=14).json()["error"]["message"]
    assert dat(c, continue_from="khong-phai-ma").status_code == 422


def test_che_do_chi_tiet_chay_prism_chi_nhan_anh_tham_chieu(moi, tep):
    c, _, _, d = moi
    anh = c.post("/v1/files", content=(d / "a.png").read_bytes()).json()["id"]
    v = cho(c, dat(c, quality="chi_tiet", files=[{"id": anh, "role": "reference"}]).json()["id"])
    g = quy_trinh(d, v["id"])
    assert v["status"] == "succeeded" and v["quality"] == "chi_tiet" and v["loras"] == []
    assert g["model"]["inputs"]["unet_name"] == "PRISM_DMAD_PDMD_int8.safetensors" and g["sigmas"]["class_type"] == "BetaSamplingScheduler"
    assert g["luu"]["inputs"]["format.codec.encoding.crf"] == 12.0
    assert dat(c, quality="chi_tiet").json()["error"]["code"] == "QUALITY_UNSUPPORTED"
    k = c.get("/v1/capabilities").json()["modes"]["chi_tiet"]
    assert list(k) == ["r2v"] and k["r2v"]["ready"]


def test_che_do_singularity_v3_thay_model_giu_cach_chay_dep(moi, tep):
    c, _, _, d = moi
    anh = [{"id": c.post("/v1/files", content=(d / "a.png").read_bytes()).json()["id"], "role": "reference"}]
    v3, dep = (quy_trinh(d, cho(c, dat(c, quality=q, files=anh, seed=7).json()["id"])["id"]) for q in ("singularity_v3", "dep"))
    # Chỉ khác tệp model: cùng LoRA Turbo Fusion, cùng bộ giải mã gốc, cùng CRF với chế độ Đẹp khi chỉ có ảnh.
    assert v3["model"]["inputs"]["unet_name"] == "Minimax-h3_Singularity_ref2va_v3_pruned_int8.safetensors"
    khac = [n for n in v3 if n not in ("model", "luu", "luu_latent") and v3[n] != dep[n]]
    assert set(v3) == set(dep) and khac == [] and "minimax_h3_ref2v_turbo_fusion_8step_v1.0_lite_r32_pruned_comfyui.safetensors" in json.dumps(v3)
    assert v3["luu"]["inputs"]["format.codec.encoding.crf"] == 12.0
    k = c.get("/v1/capabilities").json()["modes"]["singularity_v3"]
    assert list(k) == ["r2v"] and k["r2v"]["ready"]
    loi = dat(c, quality="singularity_v3").json()["error"]
    assert loi["code"] == "QUALITY_UNSUPPORTED" and "Singularity V3" in loi["message"]


def test_thieu_model_tuy_chon_thi_chi_dung_cach_tai(moi, tep):
    c, _, _, d = moi
    anh = [{"id": c.post("/v1/files", content=(d / "a.png").read_bytes()).json()["id"], "role": "reference"}]
    f = d / "models" / "diffusion_models" / "Minimax-h3_Singularity_ref2va_v3_pruned_int8.safetensors"
    f.unlink()
    try:
        r = dat(c, quality="singularity_v3", files=anh)
        assert (r.status_code, r.json()["error"]["code"]) == (409, "MODEL_MISSING") and "-SingularityV3" in r.json()["error"]["message"] and "--nhom singularity" in r.json()["error"]["message"]
        assert dat(c, quality="dep", files=anh).status_code == 202, "thiếu model tùy chọn không được chặn chế độ khác"
    finally:
        f.write_bytes(b"x")
