from h3api.graph import FPS, ViecVe, co_hinh, dung, khung_hop_le

CD = {"cach": "thang", "bo_mau": "euler", "buoc": 8, "shift_hinh": 12.0, "shift_tieng": 3.0}
TEP = {k: k for k in ("model", "clip", "vae_hinh", "vae_tieng", "phong_to")}


def viec(**k):
    return ViecVe(**{"che_do": "t2v", "loi_dan": "x", "rong": 1344, "cao": 768, "khung": 120, "hat": 1, **k})


def test_so_khung_luon_hop_le_va_khong_thieu():
    for giay in range(4, 16):
        n = khung_hop_le(giay * FPS)
        assert n % 17 == 5 and 0 <= n - giay * FPS < 17


def test_canh_ngan_khong_nho_hon_muc_xin_va_ti_le_lech_duoi_4_phan_tram():
    for ti_le in ("16:9", "9:16", "4:3", "3:4", "1:1", "21:9"):
        a, b = map(int, ti_le.split(":"))
        for muc in (480, 768, 1080):
            w, h = co_hinh(ti_le, muc)
            assert min(w, h) >= muc and w % 32 == h % 32 == 0
            assert abs(w / h / (a / b) - 1) < 0.04, (ti_le, muc, w, h)


def test_cat_ve_dung_so_khung_va_ghim_anh_cuoi_dung_cho():
    g = dung(viec(che_do="i2v", anh_dau="a.png", anh_cuoi="b.png"), CD, TEP, [])
    assert g["dieu_kien"]["inputs"]["length"] == 124 and g["dieu_kien"]["inputs"]["last_frame"] == ["anh_cuoi_vua", 0]
    assert g["cat_hinh"]["inputs"]["length"] == 120 and g["cat_tieng"]["inputs"]["duration"] == 5
    assert g["ghim_cuoi"]["inputs"]["frame_idx"] == 119
    assert "ghim_cuoi" not in dung(viec(che_do="i2v", anh_cuoi="b.png", khung=124), CD, TEP, [])


def test_lora_gan_noi_tiep_va_tat_tieng_thi_khong_co_day_tieng():
    g = dung(viec(co_tieng=False), CD, TEP, [("a", 1.0), ("b", 0.5)])
    assert g["lora2"]["inputs"]["model"] == ["lora1", 0] and g["shift"]["inputs"]["model"] == ["lora2", 0]
    assert "audio" not in g["ghep"]["inputs"]


def test_chang_dau_giu_khoang_464p_khi_co_khoi():
    cd = {**CD, "cach": "selflift", "buoc_nho": 6, "canh_nho": 464}
    for cao, muon in ((768, 0.604), (1088, 0.426), (480, 0.75)):
        assert dung(viec(cao=cao, rong=1920), cd, TEP, [])["lay_mau"]["inputs"]["lowres_scale"] == muon


def test_moi_day_noi_toi_nut_co_that():
    g = dung(viec(che_do="r2v", anh=["1", "2"], video=["v"], tieng=["t"], tieng_goc="t"), {**CD, "cach": "selflift", "buoc_nho": 6, "ti_le_nho": 0.6, "tst": 0.2, "buoc_hoan_thien": 1}, TEP, [("a", 1.0)])
    for nut in g.values():
        for v in nut["inputs"].values():
            assert not (isinstance(v, list) and v[0] not in g)


def test_che_do_dep_luu_mp4_it_nen():
    assert "format.codec.encoding" not in dung(viec(), CD, TEP, [])["luu"]["inputs"]
    luu = dung(viec(crf=12.0), CD, TEP, [])["luu"]["inputs"]
    assert (luu["format.codec"], luu["format.codec.encoding"], luu["format.codec.encoding.crf"]) == ("h264", "re-encode", 12.0)


def test_noi_tiep_chep_duoi_latent_va_giai_ma_lien_dai():
    noi = {"tep": "/ra/latent/x.safetensors", "chong": 39, "bat_dau": 120, "cau": {"dit_feature_guard": 0.0}}
    g = dung(viec(che_do="r2v", anh=["1"], tong=158, het_hien=155, noi=noi, luu_latent="h3/x-lat"), CD, TEP, [("a", 1.0)])
    for nut in g.values():
        for v in nut["inputs"].values():
            assert not (isinstance(v, list) and v[0] not in g)
    assert g["dieu_kien"]["inputs"]["length"] == 158 and g["noi"]["inputs"]["context_latent"] == ["noi_nap", 0]
    assert g["dan"]["inputs"]["model"] == ["noi", 0] and g["lay_mau"]["inputs"]["latent_image"] == ["noi", 3]
    assert g["noi_cau"]["inputs"]["continuation_frames"] == "39" and g["noi_cau"]["inputs"]["dit_feature_guard"] == 0.0
    gm = g["giai_ma"]["inputs"]
    assert g["giai_ma"]["class_type"] == "NtsH3GiaiMaNoi" and (gm["bat_dau"], gm["so_khung"], gm["chong_cuoi"]) == (120, 120, 39)
    assert g["ghep"]["inputs"]["audio"] == ["giai_ma", 1] and "cat_hinh" not in g and g["luu_latent"]["inputs"]["latent"] == ["lay_mau", 0]


def test_noi_tiep_khong_chay_hai_chang():
    import pytest
    with pytest.raises(ValueError):
        dung(viec(noi={"tep": "x", "chong": 39, "bat_dau": 120}), {**CD, "cach": "selflift", "buoc_nho": 6, "ti_le_nho": 0.6}, TEP, [])


def test_video_thuong_van_luu_latent_de_noi_sau():
    g = dung(viec(luu_latent="h3/y-lat"), CD, TEP, [])
    assert g["luu_latent"]["class_type"] == "MiniMaxSaveLatent" and g["giai_ma"]["class_type"] == "VAEDecode"
    assert "luu_latent" not in dung(viec(), CD, TEP, [])


def test_che_do_chi_tiet_dung_lich_beta_khong_lora():
    cd = {"cach": "thang", "bo_mau": "euler", "buoc": 8, "lich_beta": [0.5, 0.7], "shift_hinh": 12.0, "shift_tieng": 3.0, "model": "PRISM.safetensors"}
    g = dung(viec(che_do="r2v", anh=["1"]), cd, {**TEP, "model": "PRISM.safetensors"}, [])
    s = g["sigmas"]["inputs"]
    assert g["sigmas"]["class_type"] == "BetaSamplingScheduler" and (s["steps"], s["alpha"], s["beta"]) == (8, 0.5, 0.7)
    assert g["model"]["inputs"]["unet_name"] == "PRISM.safetensors" and not any(n["class_type"] == "LoraLoaderModelOnly" for n in g.values())
