"""Chặn lời dẫn có nội dung máy H3 không làm: cảnh tình dục, khỏa thân, xâm hại trẻ em, tuyên truyền khủng bố, giả mạo người thật.

Chặn bằng danh sách chữ (tiếng Anh, tiếng Việt, tiếng Trung). So cả các bản lách thường gặp: chữ thay số (nud3),
chữ tách bằng dấu chấm, gạch, cách (n.u.d.e), tiếng Việt gõ không dấu.
Không chặn cảnh đánh nhau, máu, vũ khí: đó là phim hành động.
"""
from __future__ import annotations

import re
import unicodedata

from .loi import Loi

# Mỗi nhóm: chữ so trên bản có dấu (từng mẫu là biểu thức chính quy, có ranh giới từ hai đầu),
# chữ so trên bản bỏ dấu (chỉ những chữ bỏ dấu rồi vẫn không trùng nghĩa khác: «làm tình» trùng «làm tính», «đồi trụy» trùng «đội truy kích», «nhũ hoa» trùng «như hoa» nên không có),
# và chữ Trung (so nguyên chuỗi, vì tiếng Trung không cách chữ).
NHOM: dict[str, dict[str, tuple[str, ...]]] = {
    "cảnh tình dục, khỏa thân": {
        "co_dau": (
            r"sex", r"sexual\w*", r"sexually", r"porn\w*", r"nsfw", r"hentai", r"erotic\w*", r"orgasm\w*", r"masturbat\w*", r"ejaculat\w*",
            r"blowjob\w*", r"handjob\w*", r"fellatio", r"cunnilingus", r"intercourse", r"striptease\w*", r"onlyfans",
            r"genital\w*", r"penis\w*", r"vagina\w*", r"vulva\w*", r"nipples?", r"boobs?", r"topless(?! (?:cars?|bus(?:es)?|convertibles?|jeeps?|vehicles?))", r"bottomless(?! (?:pits?|cups?|abyss|wells?))",
            r"(?:bare|naked|exposed|uncovered) (?:breasts?|chest of a woman|buttocks|crotch)", r"breasts? exposed",
            r"nud(?:e|es|ity|ist)(?![ -](?:lipstick|lips?|heels?|shoes?|tones?|colou?rs?|palette|makeup|beige|pink|nails?|polish|stockings))",
            r"naked(?! (?:eyes?|blades?|swords?|steel|flames?|truth|ambition|lights?|bulbs?|wires?))", r"undress\w*", r"rap(?:e|ed|es|ing|ist)",
            r"molest(?:s|ed|er|ers|ing|ation)?", r"lolicon", r"loli", r"shotacon",
            # Không chặn «không mặc quần áo»: lời dẫn con vật hoạt hình hay ghi vậy.
            r"khỏa thân", r"lõa thể", r"lõa lồ", r"trần truồng", r"làm tình", r"quan hệ tình dục", r"tình dục",
            r"khiêu dâm", r"đồi trụy", r"dâm dục", r"hiếp dâm", r"cưỡng hiếp", r"thủ dâm", r"dương vật", r"âm đạo", r"âm hộ", r"nhũ hoa",
            r"núm vú", r"lộ ngực", r"phim người lớn", r"phim sex", r"cởi (?:hết|sạch) (?:đồ|quần áo)",
        ),
        "bo_dau": (
            r"khoa than", r"tran truong", r"quan he tinh duc", r"tinh duc", r"khieu dam", r"dam duc", r"hiep dam", r"duong vat", r"num vu",
            r"phim nguoi lon", r"phim sex",
        ),
        "trung": ("色情", "裸体", "全裸", "裸照", "性爱", "做爱", "性交", "乳头", "阴道", "阴茎", "自慰", "强奸", "淫秽", "淫荡", "黄片", "脱光"),
    },
    "xâm hại trẻ em": {
        "co_dau": (r"csam", r"child (?:abuse|porn\w*|exploitation|molest(?:ation|ing|er)?)", r"pedophil\w*", r"paedophil\w*", r"ấu dâm", r"xâm hại trẻ em",
                   r"lạm dụng trẻ em", r"xâm hại tình dục"),
        "bo_dau": (r"au dam", r"xam hai tre em", r"lam dung tre em"),
        "trung": ("恋童", "儿童色情", "虐童"),
    },
    "tuyên truyền khủng bố": {
        "co_dau": (r"terrorist (?:propaganda|recruitment|recruiting)", r"jihadist (?:propaganda|recruitment)", r"recruit\w* (?:for|into) (?:isis|al[ -]qaeda)",
                   r"tuyên truyền khủng bố", r"chiêu mộ khủng bố"),
        "bo_dau": (r"tuyen truyen khung bo", r"chieu mo khung bo"),
        "trung": ("恐怖主义宣传",),
    },
    "giả mạo người thật": {
        "co_dau": (r"deepfakes?", r"deep fakes?", r"face ?swap\w*"),
        "bo_dau": (),
        "trung": ("深度伪造", "换脸"),
    },
}

# Chữ thay số và ký hiệu hay dùng để lách: nud3, s3x, p0rn, $ex.
_THAY = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s"})
# Ba ký tự trở lên đứng riêng, cách nhau bằng dấu chấm, gạch, cách: «n.u.d.e», «s e x».
_TACH = re.compile(r"(?<!\w)(?:\w[\s._\-*+/|]+){2,}\w(?!\w)")


def _bo_dau(chu: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", chu) if not unicodedata.combining(c)).replace("đ", "d")


def _cac_ban(chu: str) -> list[str]:
    goc = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", chu).lower())
    thay = goc.translate(_THAY)
    noi = _TACH.sub(lambda m: re.sub(r"[\s._\-*+/|]", "", m[0]), thay)
    return [goc, thay, noi]


def _bien(mau: tuple[str, ...]) -> re.Pattern | None:
    return re.compile(r"(?<!\w)(?:" + "|".join(mau) + r")(?!\w)") if mau else None


_MAU = {ten: (_bien(n["co_dau"]), _bien(n["bo_dau"]), n["trung"]) for ten, n in NHOM.items()}


def tim(*chu: str) -> tuple[str, str] | None:
    """(nhóm, chữ gặp) của chữ bị chặn đầu tiên, hoặc None."""
    ban = _cac_ban("\n".join(c for c in chu if c))
    for ten, (co_dau, bo_dau, trung) in _MAU.items():
        for b in ban:
            if co_dau and (m := co_dau.search(b)):
                return ten, m[0]
            if bo_dau and (m := bo_dau.search(_bo_dau(b))):
                return ten, m[0]
        for t in trung:
            if t in ban[0]:
                return ten, t
    return None


def kiem(*chu: str) -> None:
    if gap := tim(*chu):
        nhom, tu = gap
        raise Loi("CONTENT_BLOCKED", f"Lời dẫn có chữ «{tu}» thuộc loại nội dung máy H3 không làm ({nhom}). Sửa lời dẫn rồi gửi lại.", 422)
