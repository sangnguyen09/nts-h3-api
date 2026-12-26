"""Kiểm một yêu cầu tạo video và đổi nó thành việc ghi vào sổ. Mọi lỗi đoán trước được phải chặn ở đây, trước khi tốn giây máy."""
from __future__ import annotations

import json
import pathlib
import secrets
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from . import chan, goc_may
from .cau_hinh import CauHinh, doc_cau_hinh_goc
from .graph import FPS, co_hinh, khung_hop_le
from .loi import Loi
from .media import CongCu
from .prompt import TepKem, chuan_hoa
from .tai_model import NHOM_TUY_CHON

DO_PHAN_GIAI = {"480p": 480, "768p": 768, "1080p": 1080}
TI_LE = ("16:9", "9:16", "4:3", "3:4", "1:1", "21:9")
GIOI_HAN = {"images": 9, "videos": 3, "audios": 3, "files": 12, "video_seconds": 15, "audio_seconds": 15, "seconds": [4, 15]}
# Nối tiếp: số khung đè lên video trước (H3 chỉ nhận 17k+5) và số khung H3 vẽ tối đa một lượt (khung đã học của H3).
CHONG = (22, 39, 56)
KHUNG_TOI_DA = 362


class TepGui(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[0-9a-f]{32}\.[a-z0-9]{3,4}$")
    # source_clip, background: chỉ cho góc máy khác. Clip cần góc mới, và ảnh chụp bối cảnh nhìn từ chỗ đặt máy mới.
    role: Literal["reference", "first_frame", "last_frame", "drive_audio", "source_clip", "background"] = "reference"
    note: str = Field("", max_length=600)
    # Chỉ cho video tham chiếu: «blocking» lấy góc máy, vị trí, nhịp (thu còn 480p, nhanh); «full» giữ cỡ gốc khi cần cả chi tiết hình.
    detail: Literal["blocking", "full"] = "blocking"


class LoraGui(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(max_length=200)
    strength: float = Field(ge=-2, le=2)


class YeuCau(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str
    operation: Literal["t2v", "i2v", "r2v", "angle"] | None = None
    # Góc máy khác (có tệp source_clip): máy mới đặt ở đâu, nhìn về đâu. Độ dài và tỉ lệ khung khi đó lấy theo clip gốc.
    camera: str | None = Field(None, max_length=4000)
    aspect_ratio: Literal["16:9", "9:16", "4:3", "3:4", "1:1", "21:9"] = "16:9"
    resolution: Literal["480p", "768p", "1080p"] = "768p"
    seconds: int = Field(5, ge=4, le=15)
    # chi_tiet: model PRISM (da, chi tiết thật hơn; mặt người thật có thể lệch ảnh mẫu), chỉ ảnh tham chiếu.
    # singularity_v3: hiệu ứng có phần mạnh hơn; clip nhiều góc máy hay tự thêm góc, có lần thừa người. Chỉ ảnh tham chiếu.
    quality: Literal["nhanh", "dep", "chi_tiet", "singularity_v3"] = "dep"
    style: Literal["nguoi_that", "hoat_hinh_3d", "donghua_3d", "hanh_dong"] | None = None
    generate_audio: bool = True
    seed: int | None = Field(None, ge=0, le=2**53)
    files: list[TepGui] = Field(default_factory=list, max_length=GIOI_HAN["files"])
    # Thay LoRA của kiểu phim; chỉ nhận tên có trong models.lock.json.
    loras: list[LoraGui] | None = Field(None, max_length=2)
    client_request_id: str | None = Field(None, min_length=1, max_length=200)
    # Nối tiếp video này (mã việc đã xong): đầu video mới là đuôi latent của video trước, liền hình liền tiếng.
    continue_from: str | None = Field(None, pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
    overlap_frames: Literal[22, 39, 56] = 39


def _doc(ten: str) -> dict:
    return doc_cau_hinh_goc(ten)


SOL_TU_GB = 30
TEN_TUY_CHON = {"chi_tiet": "Chi tiết cao (PRISM)", "singularity_v3": "Singularity V3"}
# Mọi chế độ trừ Nhanh lưu MP4 ít nén: CRF 18 mặc định của ComfyUI làm mất 2–3% chi tiết (đo 17/12/2026).
CRF_DEP = 12.0


class KhoModel:
    """Biết model nào đã có trên máy, chế độ nào chạy được. `card_gb`: bộ nhớ card, None nếu không đo được."""

    def __init__(self, ch: CauHinh, card_gb: float | None = None):
        self.ch = ch
        self.khoa = {t["ten"]: t for t in _doc("models.lock.json")["tep"]}
        self.che_do, self.kieu = _doc("che-do.json"), {k: v for k, v in _doc("kieu-phim.json").items() if not k.startswith("_")}
        # Bộ giải mã theo chế độ: Đẹp cần chi tiết nên dùng bộ gốc (Sol làm mềm lỗ chân lông, sợi tóc); Nhanh dùng Sol cho nhanh,
        # trừ card dưới 30 GB vì Sol tốn thêm 2–6 GB lúc giải mã. Mục `giai_ma` = sol / goc ép cả hai chế độ.
        tep = self.che_do["tep"]
        sol, goc = tep.pop("vae_hinh"), tep.pop("vae_hinh_goc")
        nho = card_gb is not None and card_gb < SOL_TU_GB
        # Nối tiếp luôn giải mã bằng bộ gốc: Sol giải mã cả dải nối một lúc, tốn bộ nhớ card gấp nhiều lần.
        self.vae_goc = goc
        tep["vae_hinh_dep"] = tep["vae_hinh_chi_tiet"] = tep["vae_hinh_singularity_v3"] = sol if ch.giai_ma == "sol" else goc
        tep["vae_hinh_nhanh"] = goc if ch.giai_ma == "goc" or (not ch.giai_ma and nho) else sol
        if ch.bo_doc_chu:
            if self.khoa.get(ch.bo_doc_chu, {}).get("thu_muc") != "text_encoders":
                raise SystemExit(f"bo_doc_chu «{ch.bo_doc_chu}» không phải bộ đọc chữ trong config/models.lock.json.")
            self.che_do["tep"]["clip"] = ch.bo_doc_chu

    def co(self, ten: str) -> bool:
        t = self.khoa.get(ten)
        return bool(t) and any((f := m / t["thu_muc"] / ten).is_file() and f.stat().st_size == t["co"] for m in self.ch.models)

    def nhan(self, quality: str, loai: str) -> bool:
        """Chế độ này có chạy loại yêu cầu này không (chế độ tùy chọn chỉ nhận ảnh tham chiếu)."""
        return loai in self.che_do["che_do"][quality]

    def cach(self, quality: str, loai: str) -> dict:
        """Cách chạy cho một loại yêu cầu: t2v, i2v, r2v, hoặc r2v_khoi khi có video tham chiếu."""
        return self.che_do["cach"][self.che_do["che_do"][quality][loai]]

    def tep_cho(self, quality: str, cd: dict | None = None) -> dict:
        """Tệp model cho một chế độ, với `vae_hinh` là bộ giải mã của chế độ đó; cách chạy có `model` riêng thì thay model."""
        tep = {k: v for k, v in self.che_do["tep"].items() if not k.startswith("vae_hinh_")}
        tep["vae_hinh"] = self.che_do["tep"][f"vae_hinh_{quality}"]
        if cd and cd.get("model"):
            tep["model"] = cd["model"]
        return tep

    def thieu(self, quality: str, loai: str) -> list[str]:
        cd = self.cach(quality, loai)
        can = [v for k, v in self.tep_cho(quality, cd).items() if k != "phong_to" or cd["cach"] == "selflift"] + ([cd["tang_toc"][0]] if cd.get("tang_toc") else [])
        return [t for t in can if not self.co(t)]

    def cau_thieu(self, ten: str) -> str:
        """Câu báo thiếu model. Model tùy chọn không nằm trong lượt tải mặc định nên phải nói rõ cách tải."""
        nhom = self.khoa.get(ten, {}).get("nhom")
        if cong_tac := NHOM_TUY_CHON.get(nhom):
            return f"Máy chủ chưa có model tùy chọn {ten}. Chạy lại cai-dat.ps1 với {cong_tac}, hoặc cai-dat/tai_model.py <thư mục models> --nhom {nhom}, để tải."
        return f"Máy chủ chưa có model {ten}. Chạy cai-dat/tai_model.py để tải."


def _tep(f: TepGui, thu_muc_tep: pathlib.Path) -> tuple[pathlib.Path, str]:
    """(đường dẫn, loại) của một tệp đã gửi lên."""
    tep = thu_muc_tep / f.id
    if not tep.is_file():
        raise Loi("FILE_NOT_FOUND", f"Không còn tệp {f.id} trên máy chủ. Gửi lại tệp rồi đặt lại.", 404)
    return tep, {"png": "image", "jpg": "image", "webp": "image", "mp4": "video"}.get(tep.suffix[1:], "audio")


def _loi_che_do(quality: str) -> Loi:
    return Loi("QUALITY_UNSUPPORTED", f"Chế độ {TEN_TUY_CHON[quality]} chỉ nhận ảnh tham chiếu, chưa nhận chữ thuần, ảnh khung đầu/cuối, video khối hay góc máy khác. Chọn chế độ Đẹp cho các loại đó.")


def _kiem_lora(kho: KhoModel, loras: list[tuple[str, float]]) -> None:
    for ten, _ in loras:
        if kho.khoa.get(ten, {}).get("nhom") != "kieu-phim":
            raise Loi("LORA_UNKNOWN", f"Không có LoRA tên {ten} trong danh sách được dùng.")
        if not kho.co(ten):
            raise Loi("MODEL_MISSING", f"Máy chủ chưa có LoRA {ten}. Chạy cai-dat/tai_model.py để tải.", 409)


def _lap_goc(y: YeuCau, kho: KhoModel, cong_cu: CongCu, thu_muc_tep: pathlib.Path) -> dict:
    """Góc máy khác cho một clip có sẵn (operation `angle`). Độ dài, tỉ lệ khung, tiếng đều theo clip gốc."""
    if y.operation not in (None, "angle"):
        raise Loi("OPERATION_MISMATCH", f"Yêu cầu ghi {y.operation} nhưng các tệp gửi kèm là của angle.")
    if y.continue_from:
        raise Loi("FILES_CONFLICT", "Góc máy khác không dùng chung với nối tiếp video.")
    clip, anh = [], []
    for f in y.files:
        tep, loai = _tep(f, thu_muc_tep)
        if f.role == "source_clip":
            if loai != "video":
                raise Loi("FILE_WRONG_TYPE", "Clip gốc phải là video.")
            clip.append(tep)
        elif f.role in ("reference", "background") and loai == "image":
            anh.append(f)
        else:
            raise Loi("FILES_CONFLICT", "Góc máy khác chỉ nhận một clip gốc và các ảnh tham chiếu, không nhận khung đầu/cuối, video hay tệp tiếng khác.")
    if len(clip) > 1 or sum(f.role == "background" for f in anh) > 1:
        raise Loi("TOO_MANY_FILES", "Góc máy khác chỉ nhận một clip gốc và một ảnh nền phía mới.")
    if len(anh) > GIOI_HAN["images"]:
        raise Loi("TOO_MANY_FILES", f"Nhận tối đa {GIOI_HAN['images']} ảnh tham chiếu, đang có {len(anh)}.")

    loai_viec = "angle" if anh else "angle_text"
    if not kho.nhan(y.quality, loai_viec):
        raise _loi_che_do(y.quality)
    if thieu := kho.thieu(y.quality, loai_viec):
        raise Loi("MODEL_MISSING", kho.cau_thieu(thieu[0]), 409)
    cd, loras = kho.cach(y.quality, loai_viec), [(l.name, l.strength) for l in y.loras or []]
    _kiem_lora(kho, loras)

    do = cong_cu.do(clip[0])
    if max(do.rong, do.cao) > goc_may.TI_LE_TOI_DA * min(do.rong, do.cao):
        raise Loi("FILE_UNSUPPORTED", f"Clip gốc {do.rong}×{do.cao} quá dài so với bề ngang, chưa làm góc máy khác được.")
    khung = round((do.khung / do.fps if do.khung and do.fps else do.giay) * FPS)
    if khung > KHUNG_TOI_DA:
        raise Loi("FILES_TOO_LONG", f"Clip gốc dài {khung / FPS:.1f} giây, tối đa {KHUNG_TOI_DA / FPS:.0f} giây.")
    dau = 0 if any(f.role == "background" for f in anh) or khung + goc_may.DUNG_DAU > KHUNG_TOI_DA else goc_may.DUNG_DAU
    ngang, tong = do.rong >= do.cao, khung_hop_le(khung + dau)
    rong, cao = co_hinh(f"{do.rong}:{do.cao}", DO_PHAN_GIAI[y.resolution])
    loi_dan, nhac = goc_may.loi_dan(y.prompt, y.camera, ngang, [(f.note.strip(), f.role == "background") for f in anh])

    goc = f"{clip[0].stem}.goc-{rong}x{cao}-{dau}-{tong}.mp4"
    if not (thu_muc_tep / goc).is_file() or (do.co_tieng and not (thu_muc_tep / goc).with_suffix(".wav").is_file()):
        cong_cu.clip_goc(clip[0], thu_muc_tep / goc, rong, cao, dau, tong, do.co_tieng)
    tieng = goc.replace(".mp4", ".wav") if do.co_tieng else None
    if cat := goc_may.cho_cat(cong_cu.khung_nho(thu_muc_tep / goc, *goc_may.CO_NHO)[dau:]):
        gio = "; ".join(f"{n / FPS:.2f}".replace(".", ",") for n in cat[:5])
        nhac.append(f"Clip gốc có chỗ cắt cảnh ở giây {gio}. Góc máy khác chỉ hợp một cú liền: nên cắt clip ra từng cú rồi gửi riêng.")
    if y.style:
        nhac.append("Góc máy khác chưa gắn LoRA của kiểu phim (style): hình bám theo clip gốc.")
    if y.generate_audio and not tieng:
        nhac.append("Clip gốc không có tiếng nên tiếng của góc mới do H3 tự làm. Đặt generate_audio là false nếu không cần.")
    tep_model = {**kho.tep_cho(y.quality, cd), "vae_hinh": kho.vae_goc}
    return {
        "viec": {"che_do": "angle", "loi_dan": loi_dan, "rong": rong, "cao": cao, "khung": khung, "hat": y.seed if y.seed is not None else secrets.randbelow(2**32),
                 "anh": [f.id for f in anh], "co_tieng": y.generate_audio, "crf": None if y.quality == "nhanh" else CRF_DEP, "tong": tong,
                 "goc": {"video": goc, "tieng": tieng, "dau": dau, "ngang": ngang}},
        "che_do": {k: v for k, v in cd.items() if k != "tang_toc"}, "tep_model": tep_model,
        "loras": ([tuple(cd["tang_toc"])] if cd.get("tang_toc") else []) + loras, "nhac": nhac,
        "tep": sorted({f.id for f in y.files} | {goc} | ({tieng} if tieng else set())),
        "dau_van": f"angle|{rong}x{cao}|{tong}|{len(anh)}",
    }


def lap_viec(y: YeuCau, kho: KhoModel, cong_cu: CongCu, thu_muc_tep: pathlib.Path, truoc: dict | None = None) -> dict:
    """Trả phần đã kiểm của việc: `viec`, `che_do`, `tep_model`, `loras` đủ để dựng lại đúng quy trình về sau.
    `truoc`: khi nối tiếp, {"viec": phần `viec` của video trước, "tep": đường dẫn latent của nó, "xong": đã xong chưa}."""
    # Chặn nội dung cấm trước mọi việc tốn thời gian; ghi chú ảnh cũng vào lời dẫn nên soi luôn.
    chan.kiem(y.prompt, y.camera or "", *(f.note for f in y.files))
    if any(f.role == "source_clip" for f in y.files):
        return _lap_goc(y, kho, cong_cu, thu_muc_tep)
    if y.camera or y.operation == "angle" or any(f.role == "background" for f in y.files):
        raise Loi("FILES_CONFLICT", "Góc máy khác cần một clip gốc gửi kèm với vai source_clip.")
    vai: dict[str, list[tuple[TepGui, str]]] = {"image": [], "video": [], "audio": []}
    dau = cuoi = nhep = None
    giay = {"video": 0.0, "audio": 0.0}
    for f in y.files:
        tep, loai = _tep(f, thu_muc_tep)
        if f.role in ("first_frame", "last_frame"):
            if loai != "image":
                raise Loi("FILE_WRONG_TYPE", "Khung đầu và khung cuối phải là ảnh.")
            if (dau if f.role == "first_frame" else cuoi):
                raise Loi("TOO_MANY_FILES", "Chỉ nhận một ảnh khung đầu và một ảnh khung cuối.")
            dau, cuoi = (f.id, cuoi) if f.role == "first_frame" else (dau, f.id)
            continue
        if f.role == "drive_audio":
            if loai != "audio":
                raise Loi("FILE_WRONG_TYPE", "Giọng để nhép môi phải là tệp tiếng.")
            if nhep:
                raise Loi("TOO_MANY_FILES", "Chỉ nhận một giọng để nhép môi.")
            nhep = f
        if loai != "image":
            giay[loai] += cong_cu.do(tep).giay
        if f.role != "drive_audio":
            vai[loai].append((f, f.id))
    if nhep:
        vai["audio"].append((nhep, nhep.id))

    for loai, muc, goi in (("image", "images", "ảnh tham chiếu"), ("video", "videos", "video tham chiếu"), ("audio", "audios", "tệp tiếng")):
        if len(vai[loai]) > GIOI_HAN[muc]:
            raise Loi("TOO_MANY_FILES", f"Nhận tối đa {GIOI_HAN[muc]} {goi}, đang có {len(vai[loai])}.")
    for loai, goi in (("video", "Video tham chiếu"), ("audio", "Tệp tiếng")):
        if giay[loai] > GIOI_HAN[f"{loai}_seconds"] + 0.5:
            raise Loi("FILES_TOO_LONG", f"{goi} dài tổng {giay[loai]:.1f} giây, tối đa {GIOI_HAN[f'{loai}_seconds']} giây.")
    tham_chieu = any(vai.values())
    if tham_chieu and (dau or cuoi):
        raise Loi("FILES_CONFLICT", "Chưa nhận cùng lúc khung đầu/cuối và tệp tham chiếu. Chọn một trong hai.")
    if tham_chieu and not (vai["image"] or vai["video"]):
        raise Loi("FILES_CONFLICT", "Tệp tiếng phải đi kèm ít nhất một ảnh hoặc video tham chiếu.")
    op = "r2v" if tham_chieu else "i2v" if dau or cuoi else "t2v"
    if y.operation and y.operation != op:
        raise Loi("OPERATION_MISMATCH", f"Yêu cầu ghi {y.operation} nhưng các tệp gửi kèm là của {op}.")
    if nhep and not y.generate_audio:
        raise Loi("FILES_CONFLICT", "Nhép môi theo giọng thu sẵn thì phải để tiếng.")

    loai_viec = "r2v_khoi" if vai["video"] else op
    if not kho.nhan(y.quality, loai_viec):
        raise _loi_che_do(y.quality)
    if thieu := kho.thieu(y.quality, loai_viec):
        raise Loi("MODEL_MISSING", kho.cau_thieu(thieu[0]), 409)
    cd = kho.cach(y.quality, loai_viec)
    rong, cao = co_hinh(y.aspect_ratio, DO_PHAN_GIAI[y.resolution])
    khung, tong, het_hien, noi, nhac_noi = y.seconds * FPS, khung_hop_le(y.seconds * FPS), y.seconds * FPS, None, []
    if y.continue_from:
        if not truoc:
            raise Loi("CONTINUE_SOURCE_NOT_FOUND", "Không có video để nối tiếp, hoặc video đó đã bị xóa vì quá hạn giữ.", 404)
        pv = truoc["viec"]
        if pv.get("goc"):
            raise Loi("CONTINUE_SOURCE_NOT_READY", "Video góc máy khác chưa nối tiếp được. Nối tiếp clip gốc trước, rồi làm góc máy khác cho đoạn mới.", 409)
        if not truoc["xong"] or "het_hien" not in pv or not pathlib.Path(truoc["tep"]).is_file():
            raise Loi("CONTINUE_SOURCE_NOT_READY", "Video trước chưa xong, hoặc làm từ bản API cũ chưa lưu phần để nối tiếp.", 409)
        if dau or cuoi or nhep:
            raise Loi("FILES_CONFLICT", "Nối tiếp chưa nhận ảnh khung đầu, khung cuối hay giọng nhép môi; đầu video đã là đuôi video trước.")
        if (pv["rong"], pv["cao"]) != (rong, cao):
            raise Loi("CONTINUE_MISMATCH", f"Video trước cỡ {pv['rong']}×{pv['cao']}, yêu cầu này {rong}×{cao}. Chọn cùng tỉ lệ khung và độ phân giải.", 409)
        an = pv["tong"] - pv["het_hien"]  # khung H3 đã vẽ nhưng API cắt khỏi video trước
        het_hien = khung + y.overlap_frames - an
        tong = khung_hop_le(het_hien)
        if tong > KHUNG_TOI_DA:
            toi_da = (KHUNG_TOI_DA - y.overlap_frames + an) // FPS
            raise Loi("CONTINUE_TOO_LONG", f"Nối tiếp với {y.overlap_frames} khung đè thì mỗi lượt tối đa {toi_da} giây.")
        if cd["cach"] != "thang":
            cd = kho.cach("nhanh", loai_viec)
            nhac_noi.append("Nối tiếp chưa chạy được cách vẽ hai chặng (SelfLift) của chế độ Đẹp: lượt này vẽ một chặng ở cỡ đích, giải mã bằng bộ gốc, ít nén.")
            if thieu := [t for t in [cd["tang_toc"][0]] if cd.get("tang_toc") and not kho.co(t)]:
                raise Loi("MODEL_MISSING", f"Máy chủ chưa có model {thieu[0]}. Chạy cai-dat/tai_model.py để tải.", 409)
        noi = {"tep": truoc["tep"], "chong": y.overlap_frames, "bat_dau": pv["het_hien"], "cau": kho.che_do.get("noi", {}).get("cau", {})}
    loras = [(l.name, l.strength) for l in y.loras] if y.loras is not None else [tuple(x) for x in (kho.kieu[y.style]["loras"] if y.style and y.quality == "dep" else [])]
    _kiem_lora(kho, loras)

    loi_dan, nhac = chuan_hoa(y.prompt, op, tong / FPS if noi else y.seconds, TepKem([f.note.strip() for f, _ in vai["image"]], len(vai["video"]), len(vai["audio"]), nhep is not None, tuple(f.detail == "blocking" for f, _ in vai["video"])), bool(dau), bool(cuoi))
    nhac += nhac_noi
    if nhep and abs(giay["audio"] - y.seconds) > 1 and len(vai["audio"]) == 1:
        nhac.append(f"Giọng nhép môi dài {giay['audio']:.1f} giây, video {y.seconds} giây.")
    for ma, goi in ((dau, "đầu"), (cuoi, "cuối")):
        if ma and abs((d := cong_cu.do(thu_muc_tep / ma)).rong / d.cao / (rong / cao) - 1) > 0.03:
            nhac.append(f"Ảnh khung {goi} {d.rong}×{d.cao} khác tỉ lệ {y.aspect_ratio} nên bị cắt bớt mép cho vừa khung.")
    video = []
    for f, ma in vai["video"]:
        chuan = f"{pathlib.Path(ma).stem}.24fps-{f.detail}.mp4"
        if not (thu_muc_tep / chuan).is_file():
            cong_cu.video_24(thu_muc_tep / ma, thu_muc_tep / chuan, 480 if f.detail == "blocking" else None)
        video.append(chuan)
    viec = {"che_do": op, "loi_dan": loi_dan, "rong": rong, "cao": cao, "khung": khung, "hat": y.seed if y.seed is not None else secrets.randbelow(2**32),
            "anh_dau": dau, "anh_cuoi": cuoi, "anh": [m for _, m in vai["image"]], "video": video, "tieng": [m for _, m in vai["audio"]],
            "co_tieng": y.generate_audio, "tieng_goc": nhep.id if nhep else None, "crf": None if y.quality == "nhanh" else CRF_DEP,
            "tong": tong, "het_hien": het_hien, "noi": noi}
    tep_model = kho.tep_cho(y.quality, cd)
    if noi:
        tep_model["vae_hinh"] = kho.vae_goc
    return {
        "viec": viec, "che_do": {k: v for k, v in cd.items() if k != "tang_toc"}, "tep_model": tep_model,
        "loras": ([tuple(cd["tang_toc"])] if cd.get("tang_toc") else []) + loras, "nhac": nhac, "tep": sorted({f.id for f in y.files} | set(video)),
        "dau_van": f"{y.quality}|{loai_viec}|{rong}x{cao}|{y.seconds}|{len(y.files)}" + (f"|noi{y.overlap_frames}" if noi else ""),
    }
