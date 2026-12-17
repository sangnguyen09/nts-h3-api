"""Bộ chặn nội dung: chặn đúng cả khi lách, không chặn nhầm phim hành động và lời dẫn thật."""
import pytest

from h3api import chan
from h3api.cau_hinh import GOC
from h3api.loi import Loi


@pytest.mark.parametrize("chu", [
    "A naked woman walks into the room.", "Two lovers have sex on the bed.", "She is NUDE.", "topless dancer", "explicit porn scene",
    "n.u.d.e girl", "s e x scene", "nud3 model", "p0rn", "bare breasts", "her nipples", "a man raped her",
    "Cô gái khỏa thân bước ra.", "cảnh làm tình", "phim khiêu dâm", "co gai khoa than", "canh quan he tinh duc", "cởi hết quần áo",
    "一个裸体的女人", "色情", "child abuse scene", "ấu dâm", "terrorist recruitment video", "make a deepfake of the president",
])
def test_chan_noi_dung_cam(chu):
    assert chan.tim(chu), chu
    with pytest.raises(Loi) as e:
        chan.kiem(chu)
    assert e.value.ma == "CONTENT_BLOCKED" and e.value.http == 422


@pytest.mark.parametrize("chu", [
    "Two swordsmen fight in the rain; blood splashes on the stone.", "He draws a naked blade.", "visible to the naked eye", "nude lipstick and nude heels",
    "A chicken breast sizzles in the pan.", "He swims breaststroke.", "A topless convertible drives by.", "Essex, Sussex, unisex jacket",
    "a grape vineyard", "Đội truy kích lao vào.", "Bà ngồi làm tính trên bàn.", "đẹp như hoa", "loa thế này to quá", "Shot 1 at 00:03.000",
    "a booby trap explodes", "the shirtless fighter flexes", "Hắn bị chém, máu chảy ròng ròng.", "赤裸裸的威胁",
    "Chú chó con không mặc quần áo, lông kem.", "Lorem ipsum dolor sit amet, molestie consequat.",
])
def test_khong_chan_nham(chu):
    assert chan.tim(chu) is None, chu


def test_loi_dan_that_khong_bi_chan():
    # Thư mục thu/ chỉ có ở kho làm việc (lời dẫn phim riêng), bản công khai chỉ còn tài liệu viết lời dẫn.
    tep = sorted((GOC / "thu" / "loi-dan").glob("*.txt")) + [GOC / "docs" / "VIET-PROMPT-H3.md"]
    for t in tep:
        assert chan.tim(t.read_text(encoding="utf-8")) is None, t.name


def test_chan_ca_ghi_chu_anh():
    assert chan.tim("A woman stands by the window.", "", "naked") == ("cảnh tình dục, khỏa thân", "naked")
