"""Đưa lời dẫn về đúng khuôn MiniMax H3 và bắt lỗi trước khi tốn giây máy.

Khuôn theo bộ quy tắc gốc: github.com/MiniMax-AI/MiniMax-H3, .claude/skills/h3-prompt-writing (bản 199b7d0e).
- t2v, i2v: ba phần integrated_multimodal_description, overall_soundscape, non_diegetic_music; có ảnh đầu/cuối thì thêm câu ghép ảnh ở dòng đầu.
- r2v: sáu phần subject_definitions … non_diegetic_music.
Lời dẫn đã viết đúng khuôn thì giữ nguyên từng chữ, chỉ đổi cách gọi tệp. Lời dẫn thường thì bọc vào khuôn.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .loi import Loi

PHAN_R2V = ("subject_definitions", "summary", "retention_analysis", "detailed_description", "overall_soundscape", "non_diegetic_music")
PHAN_GOC = ("integrated_multimodal_description", "overall_soundscape", "non_diegetic_music")
TOI_DA = 20_000
AM_NEN = "Natural ambient sound and physical action sounds that match the scene."
DAU_VIET = re.compile(r"[ăâđêôơưàáạảãằắặẳẵầấậẩẫèéẹẻẽềếệểễìíịỉĩòóọỏõồốộổỗờớợởỡùúụủũừứựửữỳýỵỷỹ]", re.I)
THE = {"Picture": ("@Image", "ảnh"), "Video": ("@Video", "video"), "Audio": ("@Audio", "tệp tiếng")}


@dataclass
class TepKem:
    """Số tệp gửi kèm theo loại, và ghi chú của từng ảnh (có thể trống)."""

    anh: list[str]
    video: int = 0
    tieng: int = 0
    # Tệp tiếng cuối cùng là giọng thu sẵn để nhép môi theo.
    nhep_moi: bool = False
    # Từng video tham chiếu có phải video khối không: khối màu trơn chỉ giữ chỗ, không được hiện ra trong phim.
    khoi: tuple[bool, ...] = ()


def doi_ten_goi(chu: str, so_anh: int) -> str:
    """«@Image 1», «@Image1», «Ảnh 1» → <Picture 1>; tương tự video và tiếng. «ảnh 3 chiều» chỉ đổi khi có thật ảnh số đó."""
    for the, (goi, _) in THE.items():
        chu = re.sub(rf"(?<!\w){goi} ?(\d{{1,2}})(?!\d)", rf"<{the} \1>", chu, flags=re.I)
    chu = re.sub(r"(?<!\w)Ảnh (\d{1,2})(?!\d)", r"<Picture \1>", chu)
    return re.sub(r"(?<!\w)ảnh (\d{1,2})(?!\d)", lambda m: f"<Picture {m[1]}>" if 1 <= int(m[1]) <= so_anh else m[0], chu)


def co_phan(chu: str, ten: str) -> bool:
    return re.search(rf"^\s*{ten}\s*:", chu, re.M) is not None


def cau_ghep_anh(dau: bool, cuoi: bool, giay: float, shot_cuoi: int) -> str:
    """Câu cố định của MiniMax, sai một chữ là model kém bám ảnh."""
    if dau and cuoi:
        return ("How the reference pictures align with the target video — Picture 1 (from Shot 1) aligns with the 0.00-second mark of the target video; "
                f"Picture 2 (from Shot {shot_cuoi}) aligns with the {giay:.2f}-second mark of the target video.")
    if cuoi:
        return f"How the reference pictures align with the target video — <Picture 1> (from [Shot {shot_cuoi}]) aligns with the {giay:.2f}-second mark of the target video."
    return "For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced."


def _co_shot(chu: str) -> str:
    return chu if re.search(r"\[Shot 1\]", chu) else f"[Shot 1] {chu}"


def _kem(vai: dict, the: str, n: int) -> str:
    return f": {v}" if (v := vai.get((the, n))) else ""


def _tach_danh_sach(chu: str) -> tuple[dict[tuple[str, int], str], str]:
    """App chèn danh sách tệp ở đầu lời dẫn: «REFERENCE MEDIA:» rồi «<Picture 1> — Mặt Lộc», hoặc «<Picture 1>: Mặt Lộc.», có khi cả hai.
    Trả (vai trò từng tệp, phần còn lại); để lẫn trong [Shot 1] thì model hiểu nhầm là cảnh."""
    vai, dong = {}, chu.split("\n")
    while dong:
        d = dong[0].strip()
        if m := re.fullmatch(r"<(Picture|Video|Audio) (\d+)>\s*[:—–]\s*(.+?)\.?", d):
            vai[m[1], int(m[2])] = m[3]
        elif d and d != "REFERENCE MEDIA:" and not re.fullmatch(r"(Start|End) Frame — .+", d):
            break
        dong.pop(0)
    con = "\n".join(dong).strip()
    return (vai, con) if con else ({}, chu)


def _boc_r2v(chu: str, tep: TepKem) -> str:
    vai, chu = _tach_danh_sach(chu)
    dinh, giu = [], []
    for n, ghi in enumerate(tep.anh, 1):
        ghi = ghi or vai.get(("Picture", n), "")
        dinh.append(f"<Subject {n}> is the main visible content of <Picture {n}>{f': {ghi}' if ghi else ''}. Take its appearance, shape, materials and colours, leaving out any sheet layout, plain backdrop and repeated views.")
        giu.append(f"<Subject {n}>: fully_preserved - the same appearance, shape, materials and colours as in <Picture {n}>.")
    for n in range(1, tep.video + 1):
        if n <= len(tep.khoi) and tep.khoi[n - 1]:
            dinh.append(f"<Video {n}> is a rough grey-box previsualization{_kem(vai, 'Video', n)}. Take only its camera position, lens, framing, figure positions and gesture timing. Its plain flat-coloured shapes are placeholders: every one of them becomes the real, fully detailed person, vehicle, building or object that belongs at that spot in the scene, with real materials, texture, wear and natural light.")
            giu.append(f"<Video {n}> (camera, blocking and timing structure): partially_preserved - the same camera, positions, sizes in frame and timing; all surfaces, materials and colours are newly rendered as a real place.")
            continue
        dinh.append(f"<Video {n}> is the reference for the camera movement, blocking and timing of the target video{_kem(vai, "Video", n)}.")
        giu.append(f"<Video {n}> (camera, blocking and timing structure): fully_preserved - the target video follows its framing, positions and rhythm.")
    for n in range(1, tep.tieng + 1):
        if tep.nhep_moi and n == tep.tieng:
            dinh.append(f"<Audio {n}> is the recording of the speech of the speaker (S1), governing the vocal performance, phrasing and timing{_kem(vai, "Audio", n)}.")
            giu.append(f"<Audio {n}>: fully_copy - the complete recording at its original speed and timing.")
        else:
            dinh.append(f"<Audio {n}> is the voice-timbre reference for the speaker (S{n}){_kem(vai, "Audio", n)}.")
            giu.append(f"<Audio {n}>: reference - only its vocal timbre and accent guide the delivery.")
    nen = f"Use <Audio {tep.tieng}> as the complete copied track, preserving the original vocal timing, breaths and phrasing." if tep.nhep_moi else AM_NEN
    loai = "[reference generation" + (" + audio reuse]" if tep.nhep_moi else " + audio reference]" if tep.tieng else "]")
    return "\n\n".join([
        "subject_definitions:\n" + "\n".join(dinh), f"summary:\n{loai} The target video follows the detailed description below and uses every reference in its defined role.",
        "retention_analysis:\n" + "\n".join(giu), f"detailed_description:\n{_co_shot(chu)}", f"overall_soundscape:\n{nen}", "non_diegetic_music:\nN/A",
    ])


def chuan_hoa(chu: str, che_do: str, giay: float, tep: TepKem, anh_dau: bool = False, anh_cuoi: bool = False) -> tuple[str, list[str]]:
    """Trả (lời dẫn gửi cho model, các điều nên biết). Lỗi chắc chắn làm hỏng video thì chặn luôn."""
    chu = chu.replace("\r\n", "\n").strip()
    if not chu:
        raise Loi("PROMPT_EMPTY", "Lời dẫn đang trống.")
    if len(chu) > TOI_DA:
        raise Loi("PROMPT_TOO_LONG", f"Lời dẫn dài {len(chu):,} ký tự, tối đa {TOI_DA:,}.".replace(",", "."))
    so = {"Picture": len(tep.anh) if che_do == "r2v" else anh_dau + anh_cuoi, "Video": tep.video, "Audio": tep.tieng}
    chu, bao = doi_ten_goi(chu, so["Picture"]), []
    # Lời dẫn đã đủ khuôn thì tự khai báo tệp; danh sách app chèn trước nó là thừa.
    than = _tach_danh_sach(chu)[1]
    if che_do != "r2v" or co_phan(than, "subject_definitions"):
        chu = than
    for the, (_, goi) in THE.items():
        nhac = {int(n) for n in re.findall(rf"<{the} (\d+)>", chu)}
        if sai := sorted(n for n in nhac if not 1 <= n <= so[the]):
            raise Loi("PROMPT_MISSING_REFERENCE", f"Lời dẫn nhắc <{the} {sai[0]}> nhưng chỉ gửi kèm {so[the]} {goi}.")
        if che_do == "r2v" and co_phan(chu, "subject_definitions") and (thieu := sorted(set(range(1, so[the] + 1)) - nhac)):
            bao.append(f"Có gửi {goi} số {thieu[0]} nhưng lời dẫn không nhắc tới, model dễ bỏ qua hoặc dùng sai.")

    if che_do == "r2v":
        if co_phan(chu, "subject_definitions"):
            if thieu := [p for p in PHAN_R2V if not co_phan(chu, p)]:
                bao.append(f"Lời dẫn thiếu phần {', '.join(thieu)}.")
        else:
            if co_phan(chu, PHAN_GOC[0]):
                chu = re.sub(rf"^\s*{PHAN_GOC[0]}\s*:\s*", "", chu, flags=re.M).split("overall_soundscape:")[0].strip()
            chu = _boc_r2v(chu, tep)
            bao.append("Lời dẫn thường đã được bọc vào khuôn 6 phần. Tự viết đủ 6 phần thì model bám ảnh tham chiếu tốt hơn.")
    else:
        if co_phan(chu, "subject_definitions"):
            raise Loi("PROMPT_WRONG_FORMAT", "Lời dẫn viết theo khuôn ảnh tham chiếu (6 phần) nhưng yêu cầu không có ảnh tham chiếu nào.")
        if not co_phan(chu, PHAN_GOC[0]):
            chu = f"{PHAN_GOC[0]}: {_co_shot(chu)}"
        if not co_phan(chu, "overall_soundscape"):
            chu += f"\n\noverall_soundscape: {AM_NEN}"
        if not co_phan(chu, "non_diegetic_music"):
            chu += "\n\nnon_diegetic_music: N/A"
        if (anh_dau or anh_cuoi) and not re.match(r"\s*(For the target video, at|How the reference pictures align)", chu):
            shot = max([int(n) for n in re.findall(r"\[Shot (\d+)\]", chu)] or [1])
            chu = cau_ghep_anh(anh_dau, anh_cuoi, giay, shot) + "\n\n" + chu

    moc = [int(a) * 60 + float(b) for a, b in re.findall(r"\b(\d{2}):(\d{2}\.\d{3})\b", chu)]
    if moc and max(moc) > giay + 0.05:
        bao.append(f"Lời dẫn có mốc {max(moc):.1f} giây, dài hơn video {giay:g} giây; phần đó sẽ không kịp diễn ra.")
    if DAU_VIET.search(re.sub(r"<d>.*?</d>|\"[^\"]*\"", "", chu, flags=re.S)):
        bao.append("Lời dẫn có tiếng Việt ngoài phần thoại <d>…</d>. H3 hiểu tiếng Anh tốt hơn; chỉ thoại và chữ trên hình nên giữ tiếng Việt.")
    return chu, bao
