import pytest

from h3api.loi import Loi
from h3api.prompt import PHAN_R2V, TepKem, chuan_hoa, co_phan, doi_ten_goi

KHONG = TepKem([])


def test_doi_cach_goi_tep_nhung_giu_anh_3_chieu():
    assert doi_ten_goi("Ảnh 1 là Tí, @Image2 là sân, theo @Video 1 và @Audio1.", 2) == "<Picture 1> là Tí, <Picture 2> là sân, theo <Video 1> và <Audio 1>."
    assert doi_ten_goi("tranh ảnh 3 chiều, giống ảnh 2", 2) == "tranh ảnh 3 chiều, giống <Picture 2>"
    assert doi_ten_goi("email@Image 1", 1) == "email@Image 1"


def test_loi_dan_thuong_duoc_boc_dung_khuon():
    chu, _ = chuan_hoa("A dog runs on a beach.", "t2v", 5, KHONG)
    assert chu.startswith("integrated_multimodal_description: [Shot 1] A dog runs") and co_phan(chu, "overall_soundscape") and chu.endswith("non_diegetic_music: N/A")


def test_cau_ghep_anh_dung_tung_chu_cua_minimax():
    hai, _ = chuan_hoa("She smiles.", "i2v", 8, KHONG, anh_dau=True, anh_cuoi=True)
    assert hai.split("\n\n")[0] == ("How the reference pictures align with the target video — Picture 1 (from Shot 1) aligns with the 0.00-second mark of the target video; "
                                    "Picture 2 (from Shot 1) aligns with the 8.00-second mark of the target video.")
    cuoi, _ = chuan_hoa("[Shot 1] A. [Shot 2] At 00:03.000, the camera cuts to B.", "i2v", 6, KHONG, anh_cuoi=True)
    assert cuoi.startswith("How the reference pictures align with the target video — <Picture 1> (from [Shot 2]) aligns with the 6.00-second mark")
    dau, _ = chuan_hoa("She smiles.", "i2v", 5, KHONG, anh_dau=True)
    assert dau.startswith("For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.\n\n")
    assert chuan_hoa(dau, "i2v", 5, KHONG, anh_dau=True)[0] == dau, "đã đúng khuôn thì giữ nguyên từng chữ"


def test_anh_tham_chieu_du_sau_phan_dung_thu_tu_va_nhep_moi():
    chu, bao = chuan_hoa("Ảnh 1 nói chuyện.", "r2v", 5, TepKem(["an old woman", ""], video=1, tieng=2, nhep_moi=True))
    vi_tri = [chu.index(p + ":") for p in PHAN_R2V]
    assert vi_tri == sorted(vi_tri) and "<Picture 1>: an old woman" in chu
    assert "<Audio 1>: reference" in chu and "<Audio 2>: fully_copy" in chu and "audio reuse" in chu
    assert any("bọc" in b for b in bao)


def test_chan_loi_chac_chan_hong():
    for goi in (dict(chu=" ", che_do="t2v"), dict(chu="x" * 20_001, che_do="t2v"), dict(chu="Theo Ảnh 3.", che_do="r2v"), dict(chu="Theo <Video 1>.", che_do="t2v"),
                dict(chu="subject_definitions:\nx", che_do="t2v")):
        with pytest.raises(Loi):
            chuan_hoa(goi["chu"], goi["che_do"], 5, TepKem([""]) if goi["che_do"] == "r2v" else KHONG)


def test_nhac_nhe_moc_gio_va_tieng_viet():
    _, bao = chuan_hoa('At 00:07.000 she says: <d>[Vietnamese] Cất cho kỹ nghen con.</d> A sign reads "Bến xe".', "t2v", 5, KHONG)
    assert len(bao) == 1 and "7.0 giây" in bao[0]
    assert any("tiếng Việt" in b for b in chuan_hoa("Bà cụ mỉm cười.", "t2v", 5, KHONG)[1])


def test_bao_khi_gui_anh_ma_khong_nhac():
    du = "\n".join(f"{p}: <Picture 1>" for p in PHAN_R2V)
    assert any("ảnh số 2" in b for b in chuan_hoa(du, "r2v", 5, TepKem(["", ""]))[1])


def test_video_khoi_thi_noi_ro_khoi_mau_chi_giu_cho():
    khoi = chuan_hoa("She waves.", "r2v", 5, TepKem([""], video=2, khoi=(True, False)))[0]
    assert "<Video 1> is a rough grey-box previsualization" in khoi and "<Video 1> (camera, blocking and timing structure): partially_preserved" in khoi
    assert "<Video 2> is the reference for the camera movement" in khoi and "<Video 2> (camera, blocking and timing structure): fully_preserved" in khoi


def test_danh_sach_tep_app_chen_dau_loi_dan_vao_dung_phan_khai_bao():
    chu, _ = chuan_hoa("@Video 1: Khối: đường đi và góc máy.\n@Image 1: Mặt Lộc.\n@Audio 1: Giọng Lộc.\n\n<Picture 1> walks away.", "r2v", 5, TepKem([""], video=1, tieng=1))
    khai, canh = chu.split("summary:")[0], chu.split("detailed_description:\n")[1]
    assert "<Picture 1>: Mặt Lộc." in khai and "target video: Khối: đường đi và góc máy." in khai and "(S1): Giọng Lộc." in khai
    assert canh.startswith("[Shot 1] <Picture 1> walks away.")
    # Đúng thứ app NTSVideoMaker gửi: phần đầu do bộ gửi chèn, danh sách thứ hai do màn soạn chèn.
    app, _ = chuan_hoa("REFERENCE MEDIA:\n@Video 1 — Khối: đường đi\n@Image 1 — Mặt Lộc\n\n@Video 1: Khối: đường đi.\n@Image 1: Mặt Lộc.\n\nShot 1: Lộc đi.", "r2v", 5, TepKem([""], video=1))
    assert app.split("detailed_description:\n")[1].startswith("[Shot 1] Shot 1: Lộc đi.") and "<Picture 1>: Mặt Lộc." in app and "REFERENCE MEDIA" not in app
    du = "\n".join(f"{p}: <Picture 1>" for p in PHAN_R2V)
    assert chuan_hoa("REFERENCE MEDIA:\n@Image 1 — Mặt Lộc\n\n" + du, "r2v", 5, TepKem([""]))[0] == du, "đã viết đủ khuôn thì giữ nguyên từng chữ"
    assert "Frame —" not in chuan_hoa("REFERENCE MEDIA:\nStart Frame — Khung đầu\n\nShe smiles.", "i2v", 5, KHONG, anh_dau=True)[0]
    assert "[Shot 1] <Picture 1>: Mặt Lộc." in chuan_hoa("@Image 1: Mặt Lộc.", "r2v", 5, TepKem([""]))[0], "chỉ có danh sách thì không được bỏ mất lời dẫn"
