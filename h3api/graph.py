"""Dựng quy trình ComfyUI (dạng API) cho MiniMax H3 từ một yêu cầu đã kiểm.

Hai cách lấy mẫu, chọn bằng cấu hình chế độ (config/che-do.json):
- «thang»: chạy thẳng ở cỡ đích, chỉ dùng nút có sẵn của ComfyUI;
- «selflift»: vài bước ở cỡ nhỏ, phóng to phần nén, rồi chạy tiếp ở cỡ đích (cần nút facok/comfyui-SelfLift).

H3 chỉ làm được số khung 17k+5, nên luôn làm dư rồi cắt về đúng số khung đã xin TRƯỚC khi nén MP4.

Nối tiếp một video trước (`ViecVe.noi`, cần bộ nút ComfyUI-MiniMaxH3-PrefixStream và nts-h3-noi): chép đuôi latent của
video trước vào đầu latent mới và khóa lại bằng mặt nạ tiếng/hình, chỉ chạy được cách «thang». Mọi video đều lưu latent
(`luu_latent`) để về sau nối tiếp được.

Góc máy khác (`ViecVe.goc`, nút riêng NtsH3DatGoc và NtsH3CatGoc): vẽ trên khung rộng gấp đôi, nửa đầu là clip gốc bị khóa, rồi cắt lấy nửa sau.
Cũng chỉ chạy được cách «thang»; `rong`, `cao` là cỡ của góc mới, không phải của khung lớn.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from .goc_may import khung_doi

FPS = 24
BOI = 32


def khung_hop_le(khung: int) -> int:
    """Số khung nhỏ nhất ≥ `khung` mà H3 làm được (17k+5)."""
    khung = max(5, khung)
    return khung + (5 - khung) % 17


def co_hinh(ti_le: str, canh_ngan: int) -> tuple[int, int]:
    """Cỡ hình theo tỉ lệ, hai cạnh là bội của 32, cạnh ngắn KHÔNG nhỏ hơn `canh_ngan`."""
    a, b = (int(x) for x in ti_le.split(":"))
    ngan = -(-canh_ngan // BOI) * BOI
    dai = round(ngan * max(a, b) / min(a, b) / BOI) * BOI
    return (dai, ngan) if a >= b else (ngan, dai)


@dataclass
class ViecVe:
    """Mọi thứ cần để dựng quy trình. Tên tệp là tên trong thư mục input của ComfyUI."""

    che_do: str  # t2v | i2v | r2v | angle
    loi_dan: str
    rong: int
    cao: int
    khung: int
    hat: int
    anh_dau: str | None = None
    anh_cuoi: str | None = None
    anh: list[str] = field(default_factory=list)
    video: list[str] = field(default_factory=list)
    tieng: list[str] = field(default_factory=list)
    co_tieng: bool = True
    # Thay tiếng H3 tự làm bằng đúng tệp này (nhép môi theo giọng thu sẵn).
    tieng_goc: str | None = None
    # Độ nén MP4 (CRF, nhỏ = ít nén). None = mặc định của ComfyUI (18).
    crf: float | None = None
    ra: str = "h3/ra"
    # Số khung H3 vẽ (17k+5) và khung cuối của phần được trả trong latent đó. None = tính từ `khung` (video không nối).
    tong: int | None = None
    het_hien: int | None = None
    # Nối tiếp: {"tep": latent video trước, "chong": số khung đè, "bat_dau": khung bắt đầu phần trả trong dải nối, "cau": thông số PrefixStream}.
    noi: dict | None = None
    # Góc máy khác: {"video": clip gốc đã đủ `tong` khung và đúng cỡ, "tieng": tệp WAV của nó hoặc None, "dau": số khung đứng yên ở đầu phải cắt bỏ, "ngang": hai góc nằm cạnh nhau hay trên dưới}.
    goc: dict | None = None
    # Tiền tố tệp latent lưu lại để nối tiếp về sau; None = không lưu.
    luu_latent: str | None = None


def dung(viec: ViecVe, cd: dict, tep: dict, loras: list[tuple[str, float]]) -> dict:
    """`cd`: cấu hình chế độ chạy; `tep`: tên tệp model; `loras`: [(tên tệp, độ mạnh)] theo thứ tự gắn."""
    g: dict[str, dict] = {}

    def nut(ma: str, loai: str, **vao) -> list:
        g[ma] = {"class_type": loai, "inputs": vao}
        return [ma, 0]

    def vua_khung(ma: str, ten: str) -> list:
        # Nút H3 kéo giãn ảnh đầu cho vừa khung; cắt giữa trước để ảnh khác tỉ lệ không bị méo.
        return nut(f"{ma}_vua", "ImageScale", image=nut(ma, "LoadImage", image=ten), upscale_method="lanczos", width=viec.rong, height=viec.cao, crop="center")

    clip = nut("clip", "CLIPLoader", clip_name=tep["clip"], type="minimax", device="default")
    vae = nut("vae", "VAELoader", vae_name=tep["vae_hinh"])
    vae_tieng = nut("vae_tieng", "VAELoader", vae_name=tep["vae_tieng"])

    model = nut("model", "UNETLoader", unet_name=tep["model"], weight_dtype="default")
    for n, (ten, suc) in enumerate(loras, 1):
        model = nut(f"lora{n}", "LoraLoaderModelOnly", model=model, lora_name=ten, strength_model=suc)
    if cd.get("tst"):
        model = nut("tst", "SelfLiftH3TST", model=model, tau=cd["tst"], log_diagnostics=False)
    if cd.get("chu_y"):
        model = nut("chu_y", "ModelAttentionBackend", model=model, attention=cd["chu_y"])
    if cd.get("chu_y_thua"):
        t = cd["chu_y_thua"]
        model = nut("chu_y_thua", "BlockSparseAttention", model=model, selection="sol-attn", start_percent=t["tu"], end_percent=1.0,
                    dense_blocks="", min_tokens=12288, extra_tokens=256, sink_conditioning="exact_kv_and_rows", verbose=False, **{"selection.tau": t["tau"]})
    model = nut("shift", "MiniMaxH3SigmaShift", model=model, shift_video=cd["shift_hinh"], shift_audio=cd["shift_tieng"])

    tong = viec.tong or khung_hop_le(viec.khung)
    rong_ve, cao_ve, bat_dau = khung_doi(viec.rong, viec.cao, viec.goc["ngang"]) if viec.goc else (viec.rong, viec.cao, 0)
    chung = dict(clip=clip, vae=vae, prompt=viec.loi_dan, width=rong_ve, height=cao_ve, length=tong)
    if viec.che_do == "r2v" or (viec.goc and viec.anh):
        for n, ten in enumerate(viec.anh):
            chung[f"ref_images.ref_image_{n}"] = nut(f"anh{n + 1}", "LoadImage", image=ten)
        for n, ten in enumerate(viec.video):
            nut(f"video{n + 1}", "LoadVideo", file=ten)
            nut(f"khung_video{n + 1}", "GetVideoComponents", video=[f"video{n + 1}", 0])
            chung[f"ref_videos.ref_video_{n}"] = [f"khung_video{n + 1}", 0]
        for n, ten in enumerate(viec.tieng):
            chung[f"ref_audios.ref_audio_{n}"] = nut(f"tieng{n + 1}", "LoadAudio", audio=ten)
        nut("dieu_kien", "MiniMaxH3ReferenceToVideo", audio_vae=vae_tieng, ref_image_size="match", **chung)
    else:
        if viec.anh_dau:
            chung["first_frame"] = vua_khung("anh_dau", viec.anh_dau)
        if viec.anh_cuoi:
            chung["last_frame"] = vua_khung("anh_cuoi", viec.anh_cuoi)
        nut("dieu_kien", "MiniMaxH3ImageToVideo", **chung)
    duong, rong = ["dieu_kien", 0], ["dieu_kien", 1]
    if viec.noi:
        if cd["cach"] != "thang":
            raise ValueError("Nối tiếp chỉ chạy được cách «thang».")
        truoc = nut("noi_nap", "MiniMaxLoadLatent", latent_path=viec.noi["tep"], clip_index=0)
        cau = nut("noi_cau", "MiniMaxPrefixCacheConfig", cache_mode="Native Masked AV (Recommended)", continuation_frames=str(viec.noi["chong"]), **viec.noi.get("cau", {}))
        nut("noi", "MiniMaxPrefixCacheApplier", model=model, conditioning=duong, cache_config=cau, context_latent=truoc, target_latent=rong)
        model, duong, rong = ["noi", 0], ["noi", 1], ["noi", 3]
    if viec.goc:
        if cd["cach"] != "thang":
            raise ValueError("Góc máy khác chỉ chạy được cách «thang».")
        nut("goc", "LoadVideo", file=viec.goc["video"])
        nut("khung_goc", "GetVideoComponents", video=["goc", 0])
        kem = {"audio": nut("tieng_goc", "LoadAudio", audio=viec.goc["tieng"]), "audio_vae": vae_tieng} if viec.goc["tieng"] else {}
        rong = nut("dat_goc", "NtsH3DatGoc", images=["khung_goc", 0], vae=vae, rong=rong_ve, cao=cao_ve, bat_dau=bat_dau, ngang=viec.goc["ngang"], **kem)
    if viec.che_do != "r2v" and viec.anh_cuoi and tong != viec.khung:
        # Cổng last_frame ghim vào khung cuối TRƯỚC khi cắt; ghim thêm vào khung cuối SAU khi cắt để video dừng đúng ở ảnh mẫu.
        duong = nut("ghim_cuoi", "MiniMaxH3AddGuide", positive=duong, latent=rong, vae=vae, image=chung["last_frame"], frame_idx=viec.khung - 1)

    mau = nut("bo_mau", "KSamplerSelect", sampler_name=cd["bo_mau"])
    if cd.get("sigmas"):
        sigmas = nut("sigmas", "ManualSigmas", sigmas=cd["sigmas"])
    elif cd.get("lich_beta"):
        # Lịch beta chỉnh tham số («beta57» = α 0,5, β 0,7) mà model PRISM được tinh chỉnh theo.
        sigmas = nut("sigmas", "BetaSamplingScheduler", model=model, steps=cd["buoc"], alpha=cd["lich_beta"][0], beta=cd["lich_beta"][1])
    else:
        sigmas = nut("sigmas", "BasicScheduler", model=model, scheduler=cd.get("chia_buoc", "simple"), steps=cd["buoc"], denoise=1.0)
    if cd.get("buoc_hoan_thien"):
        sigmas = nut("sigmas_them", "H3SigmaRefiner", sigmas=sigmas, extra_steps=cd["buoc_hoan_thien"], start_at_sigma=0.7, end_at_sigma=0.0, spacing="cosine")

    if cd["cach"] == "selflift":
        # `canh_nho`: cạnh ngắn của chặng đầu tính bằng điểm ảnh; không có thì theo tỉ lệ cố định. Cỡ đích đã nhỏ thì vẫn phải có chỗ để phóng to.
        ti_le = min(0.75, max(0.25, cd["canh_nho"] / min(viec.rong, viec.cao))) if cd.get("canh_nho") else cd["ti_le_nho"]
        am = nut("am", "ConditioningZeroOut", conditioning=duong)
        latent = nut("lay_mau", "SelfLiftH3Sampler", model=model, positive=duong, negative=am, vae=vae, latent_image=rong, sampler=mau, sigmas=sigmas,
                     seed=viec.hat, cfg=1.0, transition_step=cd["buoc_nho"], lowres_scale=round(ti_le, 3), rho=0.0, w_min=0.5, w_max=1.0,
                     upscaler_model=tep["phong_to"], highres_tiling=False, upscaler_unload=True)
    else:
        latent = nut("lay_mau", "SamplerCustomAdvanced", noise=nut("nhieu", "RandomNoise", noise_seed=viec.hat),
                     guider=nut("dan", "BasicGuider", model=model, conditioning=duong), sampler=mau, sigmas=sigmas, latent_image=rong)

    if viec.luu_latent:
        nut("luu_latent", "MiniMaxSaveLatent", latent=latent, filename_prefix=viec.luu_latent, clip_index=1)
    them = {}
    if viec.noi:
        # Giải mã đoạn trước + đoạn mới một lần, cắt từ chỗ video trước dừng: không hụt khung, không có chỗ nối.
        nut("giai_ma", "NtsH3GiaiMaNoi", video_vae=vae, audio_vae=vae_tieng, doan=json.dumps([{"tep": viec.noi["tep"]}]),
            bat_dau=viec.noi["bat_dau"], so_khung=viec.khung, latent=latent, chong_cuoi=viec.noi["chong"])
        hinh = ["giai_ma", 0]
        if viec.co_tieng:
            them["audio"] = ["giai_ma", 1]
    else:
        hinh = nut("giai_ma", "VAEDecode", samples=latent, vae=vae)
        if viec.goc:
            hinh = nut("cat_goc", "NtsH3CatGoc", images=hinh, bat_dau=bat_dau, rong=viec.rong, cao=viec.cao, ngang=viec.goc["ngang"], dau=viec.goc["dau"], so_khung=viec.khung)
        elif tong != viec.khung:
            hinh = nut("cat_hinh", "ImageFromBatch", image=hinh, batch_index=0, length=viec.khung)
        if viec.co_tieng:
            tieng = ["tieng_goc", 0] if viec.goc and viec.goc["tieng"] else nut("tieng_goc", "LoadAudio", audio=viec.tieng_goc) if viec.tieng_goc else nut("giai_ma_tieng", "VAEDecodeAudio", samples=latent, vae=vae_tieng)
            them["audio"] = nut("cat_tieng", "TrimAudioDuration", audio=tieng, start_index=viec.goc["dau"] / FPS if viec.goc else 0.0, duration=viec.khung / FPS)
    nut("ghep", "CreateVideo", images=hinh, fps=float(FPS), **them)
    nen = {"format.codec.encoding": "re-encode", "format.codec.encoding.crf": float(viec.crf)} if viec.crf is not None else {}
    nut("luu", "SaveVideo", video=["ghep", 0], filename_prefix=viec.ra, format="mp4", **{"format.codec": "h264"}, **nen)
    return g
