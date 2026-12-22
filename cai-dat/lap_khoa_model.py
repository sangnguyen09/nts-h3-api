"""Lập config/models.lock.json từ danh sách dưới đây: hỏi Hugging Face phiên bản, cỡ và mã kiểm sha256 của từng tệp.

Chỉ chạy khi muốn thêm model hay lên phiên bản mới; máy khách chỉ đọc tệp khóa, không chạy lệnh này.
Dùng: python cai-dat/lap_khoa_model.py [thư mục models đã có, để khỏi tải lại]
"""
import hashlib
import json
import pathlib
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from doi_lora_diffsynth import doi  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
GOC = pathlib.Path(__file__).resolve().parent.parent
COMFY = "Comfy-Org/MiniMax-H3"
JOKER = "JOKER141"
# (nhóm, kho, đường dẫn trong kho, thư mục con trong models/)
TEP = [
    ("nen", COMFY, "text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors", "text_encoders"),
    ("nen", COMFY, "vae/minimax_h3_video_vae_int8_convrot.safetensors", "vae"),
    ("nen", COMFY, "vae/minimax_h3_audio_vae_fp32.safetensors", "vae"),
    ("nen", "smhfacct/Minimax-H3-fl2va-ref2va-hybrid-models", "minimax_h3_hybrid_fl2va_ref2va_b25-49-int8.safetensors", "diffusion_models"),
    ("nen", "LBH-123-AI/Minimax_h3_latent_Upscaler", "minimax_h3_latent_upscaler_3d_conv_v1/minimax_h3_latent_upscaler_3d_conv_v1_fp16.safetensors", "latent_upscale_models"),
    # Chế độ chi tiết cao: model trộn PRISM (Singularity V2 + 10Eros-Max), chỉ tải khi ghi rõ nhóm chi-tiet.
    ("chi-tiet", "OliviaRossi/Minimax-h3_Singularity-x-10Eros-Max_PRISM", "PRISM_DMAD_PDMD_int8.safetensors", "diffusion_models"),
    # Chế độ Singularity V3 bản gọn, chỉ tải khi ghi rõ nhóm singularity; máy thuê không tự tải.
    ("singularity", "DataifyResearch/Minimax-h3_Singularity_V3", "Minimax-h3_Singularity_ref2va_v3_pruned_int8.safetensors", "diffusion_models"),
    ("goc", COMFY, "diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors", "diffusion_models"),
    ("goc", COMFY, "diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors", "diffusion_models"),
    ("tang-toc", "lightx2v/Minimax-H3-Turbo-Fusion", "pruned/minimax_h3_ref2v_turbo_fusion_8step_v1.0_lite_r32_pruned_comfyui.safetensors", "loras"),
    ("tang-toc", "Kijai/MiniMax-H3_comfy", "loras/minimax_h3_fl2v_turbo_8step_v1.2_768p_pruned_avg_rank_24_bf16.safetensors", "loras"),
    ("tang-toc", "dseditor/minimax-h3-studio-assets", "loras/minimax_h3_dmad_full_dareties_v4_step600_comfy_fro.safetensors", "loras"),
    ("tang-toc", COMFY, "loras/pika_h3_flex_fl2va_v1_bf16.safetensors", "loras"),
    ("tang-toc", COMFY, "loras/pika_h3_flex_ref2va_v1_bf16.safetensors", "loras"),
    ("kieu-phim", "vpakarinen/natural-face-speech-h3-lora", "natural_face_speech_h3_lora_v2_500.safetensors", "loras"),
    ("kieu-phim", "vpakarinen/better-human-motion-h3-lora", "better_motion_h3_lora_v1_500.safetensors", "loras"),
    ("kieu-phim", f"{JOKER}/MiniMax-H3-General-Motion-Continuity-Repair", "Motion_Repair_V2.safetensors", "loras"),
    ("kieu-phim", f"{JOKER}/H3-Fight-Flow-Fight-Interaction-LoRA", "H3_Fight_Flow_V2.safetensors", "loras"),
    ("kieu-phim", f"{JOKER}/H3-superhuman-combat-lora", "SuperHunman.safetensors", "loras"),
    ("kieu-phim", f"{JOKER}/MiniMax-H3-Weapon-Combat-LoRA", "Bunny_weapon_combatV1.safetensors", "loras"),
]
# LoRA huấn luyện bằng DiffSynth trên ModelScope: (kho, tệp, tên sau khi đổi khóa). Mã kiểm của tệp đã đổi lấy từ bản trên máy người lập khóa.
MODELSCOPE = [("zhouwenbin1994/RealisticCG_style_movies", "RealisticCG_style_movies_c2-st1300.safetensors", "h3_realisticcg_st1300_comfy.safetensors")]


def hoi(kho: str) -> dict:
    ra = subprocess.run(["curl", "-sfL", "--retry", "3", f"https://huggingface.co/api/models/{kho}?blobs=true"], capture_output=True, check=True)
    return json.loads(ra.stdout)


def main() -> None:
    kho, tep = {}, []
    for nhom, ten_kho, duong, thu_muc in TEP:
        the = kho.setdefault(ten_kho, None) or hoi(ten_kho)
        kho[ten_kho] = the
        muc = next((f for f in the["siblings"] if f["rfilename"] == duong), None)
        if not muc or not muc.get("lfs"):
            raise SystemExit(f"Không thấy {duong} trong {ten_kho}")
        tep.append({
            "ten": pathlib.PurePosixPath(duong).name, "nhom": nhom, "thu_muc": thu_muc, "kho": ten_kho, "duong": duong,
            "phien_ban": the["sha"], "co": muc["size"], "sha256": muc["lfs"]["sha256"],
            "giay_phep": (the.get("cardData") or {}).get("license"),
        })
    for ten_kho, duong, ten in MODELSCOPE:
        ds = json.loads(subprocess.run(["curl", "-sfL", "--retry", "3", f"https://modelscope.cn/api/v1/models/{ten_kho}/repo/files?Recursive=true"], capture_output=True, check=True).stdout)["Data"]["Files"]
        muc = next(f for f in ds if f["Path"] == duong)
        with tempfile.TemporaryDirectory() as tam:
            goc, doi_xong = pathlib.Path(tam) / duong, pathlib.Path(tam) / ten
            url = f"https://modelscope.cn/models/{ten_kho}/resolve/{muc['Revision']}/{duong}"
            san = pathlib.Path(sys.argv[1]) / "loras" / duong if len(sys.argv) > 1 else goc
            if san.is_file():
                goc = san
            else:
                subprocess.run(["curl", "-sSfL", "--retry", "5", "-o", str(goc), url], check=True)
            doi(str(goc), str(doi_xong))
            with doi_xong.open("rb") as f:
                ma = hashlib.file_digest(f, "sha256").hexdigest()
            tep.append({"ten": ten, "nhom": "kieu-phim", "thu_muc": "loras", "kho": f"modelscope:{ten_kho}", "duong": duong, "phien_ban": muc["Revision"], "co": doi_xong.stat().st_size, "sha256": ma,
                        "giay_phep": "apache-2.0", "url": url, "doi": "diffsynth", "goc_co": muc["Size"], "goc_sha256": muc["Sha256"]})
    ra = GOC / "config" / "models.lock.json"
    ra.write_text(json.dumps({"tep": tep}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(tep)} tệp, tổng {sum(t['co'] for t in tep) / 1e9:.1f} GB → {ra}")


if __name__ == "__main__":
    main()
