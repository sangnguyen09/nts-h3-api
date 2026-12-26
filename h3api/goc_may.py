"""Góc máy khác cho một clip có sẵn: khung đôi, lời dẫn, và soát lỗi hay gặp của video ra.

Clip gốc nằm nửa đầu của khung rộng gấp đôi và bị khóa; H3 vẽ nửa sau là máy quay thứ hai cùng lúc, rồi API chỉ giữ nửa đó.
Câu chữ của lời dẫn chốt sau mười lượt thử 25/12/2026. Hai điều làm hỏng: tả góc chung chung («reverse angle») thì H3 lật gương
clip gốc; không nói rõ một cú liền thì H3 chép góc gốc một lúc rồi mới cắt sang góc mới.
"""
from __future__ import annotations

import re
import statistics

from .loi import Loi
from .prompt import DAU_VIET, TOI_DA, _tach_danh_sach, doi_ten_goi

KHE = 32  # khe đen giữa hai nửa
# H3 hay vẽ khe đen lấn sang nửa mới 24–35 điểm ảnh: vẽ dư chừng này sát khe để nút NtsH3CatGoc cắt bỏ mà không phải phóng hình.
DU = 64
# Không có ảnh nền phía mới thì H3 hay mở bằng một góc rộng rồi mới cắt sang góc đã xin, chỗ cắt ở khung 17–22 (năm lượt cận mặt,
# 25/12/2026). Cho clip gốc đứng yên chừng này khung ở đầu để đoạn mở đó rơi vào chỗ sẽ cắt bỏ.
DUNG_DAU = 24
TI_LE_TOI_DA = 2.5
# Máy quay có chuyển động thì không được nói «đứng yên một chỗ».
CO_CHUYEN = re.compile(r"\b(orbit\w*|circl\w+|pan(s|ning)?|tilt(s|ing)?|track(s|ing)|doll(y|ies)\w*|zoom\w*|rotat\w+|glid\w+|crane\w*|handheld|follow(s|ing)|push(es|ing)? in|pull(s|ing)? (out|back)|(moves|moving|rises|rising|descends|descending))\b", re.I)


def khung_doi(rong: int, cao: int, ngang: bool) -> tuple[int, int, int]:
    """(rộng, cao) của khung lớn và chỗ nửa mới bắt đầu."""
    canh = rong if ngang else cao
    lon = canh * 2 + KHE + DU
    return (lon, cao, canh + KHE) if ngang else (rong, lon, canh + KHE)


def loi_dan(canh: str, may: str, ngang: bool, anh: list[tuple[str, bool]]) -> tuple[str, list[str]]:
    """Trả (lời dẫn gửi H3, các điều nên biết). `anh`: (ghi chú, có phải ảnh nền phía mới không) theo thứ tự gửi."""
    canh, may = canh.replace("\r\n", "\n").strip(), " ".join((may or "").split()).rstrip(" .")
    if not canh:
        raise Loi("PROMPT_EMPTY", "Lời dẫn đang trống. Tả một hai câu: ai trong cảnh, ở đâu, đang làm gì.")
    if not may:
        raise Loi("CAMERA_MISSING", "Góc máy khác cần mục camera: máy mới đặt ở đâu, nhìn về đâu, ai bên trái, ai bên phải.")
    if len(canh) + len(may) > TOI_DA:
        raise Loi("PROMPT_TOO_LONG", f"Lời dẫn dài {len(canh) + len(may):,} ký tự, tối đa {TOI_DA:,}.".replace(",", "."))
    vai, canh = _tach_danh_sach(doi_ten_goi(canh, len(anh)))
    may, bao = doi_ten_goi(may, len(anh)), []
    if re.search(r"^\s*(subject_definitions|integrated_multimodal_description)\s*:", canh, re.M):
        raise Loi("PROMPT_WRONG_FORMAT", "Góc máy khác không dùng khuôn 3 phần hay 6 phần. Chỉ cần tả ai trong cảnh, ở đâu, đang làm gì.")
    nhac = {(t, int(n)) for t, n in re.findall(r"<(Picture|Video|Audio) (\d+)>", f"{canh} {may}")}
    if sai := sorted(x for x in nhac if x[0] != "Picture" or not 1 <= x[1] <= len(anh)):
        raise Loi("PROMPT_MISSING_REFERENCE", f"Lời dẫn nhắc <{sai[0][0]} {sai[0][1]}> nhưng góc máy khác chỉ gửi kèm {len(anh)} ảnh.")

    dau, sau, xep, vach = ("left", "right", "side by side", "vertical") if ngang else ("top", "bottom", "one above the other", "horizontal")
    nen = next((n for n, (_, la_nen) in enumerate(anh, 1) if la_nen), 0)
    phan = [
        f"Seen in split screen from two different camera angles, two separate camera views {xep}, separated by a thin black {vach} divider bar.",
        f"The {dau} view is the source camera and stays exactly as it is.",
        f"The {sau} view is a second camera on the same scene, the same subject and the same action at the same instant, seen from {may}{f', with exactly the camera position and framing of <Picture {nen}>' if nen else ''}.",
        f"Both camera views remain synchronized in motion and timing. The two views are separate framings and never merge into one wide picture; the {sau} view is not a continuation of the {dau} picture.",
        canh if canh.endswith((".", "!", "?", ">")) else canh + ".",
    ]
    for n, (ghi, la_nen) in enumerate(anh, 1):
        ghi = (ghi or vai.get(("Picture", n), "")).rstrip(" .")
        if la_nen:
            phan.append(f"From the first frame to the last, the second view is the place shown in <Picture {n}>{f' ({ghi})' if ghi else ''}, filmed from the camera position of <Picture {n}>.")
        elif ("Picture", n) not in nhac:
            phan.append(f"<Picture {n}> shows {ghi or 'how one of the people or objects in this scene looks'}; keep that exact appearance.")
    mot_cu = "is one continuous shot" if CO_CHUYEN.search(may) else "keeps this same camera position"
    phan.append(f"It is one unbroken take: this view {mot_cu} from the first frame to the last, with no cut, and never shows the source camera's framing.")

    if len(may.split()) < 12:
        bao.append("Mục camera hơi ngắn. Nên ghi rõ máy đặt ở đâu, nhìn về đâu, ai bên trái, ai bên phải; tả chung chung thì H3 hay lật gương clip gốc.")
    if not nen:
        bao.append("Chưa có ảnh nền phía mới (vai background): phần bối cảnh clip gốc không quay tới sẽ do H3 tự nghĩ ra.")
    if DAU_VIET.search(f"{canh} {may}"):
        bao.append("Lời dẫn hoặc mục camera có tiếng Việt. H3 hiểu tiếng Anh tốt hơn.")
    return " ".join(phan), bao


# ---------- Soát video ra ----------
# So trên khung thu còn 32×18 điểm xám. Mười video thử: chép hay lật gương clip gốc có độ giống từ 0,50; góc mới thật dưới 0,21.
# Chỗ cắt cảnh nhảy 39–50 mức xám, cử động nhanh nhất 18.
CO_NHO = (32, 18)
NGUONG_GIONG, NGUONG_CAT = 0.4, 25.0


def _giong(a: bytes, b: bytes) -> float:
    ta, tb = sum(a) / len(a), sum(b) / len(b)
    x, y = [i - ta for i in a], [i - tb for i in b]
    mau = (sum(i * i for i in x) * sum(i * i for i in y)) ** 0.5
    return sum(i * j for i, j in zip(x, y)) / mau if mau else 0.0


def cho_cat(khung: list[bytes]) -> list[int]:
    """Số thứ tự các khung mở đầu một cảnh mới; hai chỗ cắt sát nhau tính một."""
    ra: list[int] = []
    for n, (a, b) in enumerate(zip(khung, khung[1:]), 1):
        if sum(abs(i - j) for i, j in zip(a, b)) / len(a) > NGUONG_CAT and (not ra or n - ra[-1] > 6):
            ra.append(n)
    return ra


def soat(goc: list[bytes], moi: list[bytes], fps: int = 24) -> list[str]:
    """Các lỗi thấy được khi so góc mới với clip gốc; danh sách trống là không thấy lỗi nào trong hai loại này."""
    rong = CO_NHO[0]
    cap = list(zip(goc, moi))[::4]
    thang = [_giong(a, b) for a, b in cap]
    guong = [_giong(b"".join(a[i:i + rong][::-1] for i in range(0, len(a), rong)), b) for a, b in cap]
    bao, gio = [], lambda n: f"{n / fps:.2f}".replace(".", ",")
    if cap and statistics.median(guong) > NGUONG_GIONG:
        bao.append("Video ra có vẻ chỉ là clip gốc lật gương, không phải góc máy mới. Tả rõ hơn chỗ đặt máy và hướng nhìn, thêm ảnh nền phía mới, hoặc đổi seed.")
    elif cap and (chep := sum(x > NGUONG_GIONG for x in thang) / len(thang)) > 0.15:
        bao.append(f"Khoảng {round(chep * 100)}% video ra vẫn là góc của clip gốc. Tả rõ hơn chỗ đặt máy, thêm ảnh nền phía mới, hoặc đổi seed.")
    if cat := cho_cat(moi):
        bao.append(f"H3 tự cắt cảnh ở giây {'; '.join(gio(n) for n in cat[:5])}. Khi dựng chỉ lấy phần đúng góc, hoặc đổi seed làm lại.")
    return bao
