"""Nút ComfyUI riêng của nts-h3-api: giải mã đoạn trước và đoạn nối tiếp thành một dải liền, rồi cắt đúng phần cần trả.

Vì sao cần: API cắt mỗi video về đúng số giây đã xin (H3 vẽ 124 khung cho 5 giây, API giữ 120). PrefixStream nối tiếp từ khung
CUỐI của latent (124), nên clip nối phải bắt đầu bằng mấy khung bị cắt của clip trước. Nút này ghép latent bằng hàm của
PrefixStream (stitch_latent_chain), giải mã MỘT lần cả dải (hình và tiếng), rồi cắt từ `bat_dau` lấy `so_khung` khung.
Cần bộ nút ComfyUI-MiniMaxH3-PrefixStream đã nạp.
"""
import json
import os
import sys

import torch

FPS = 24


def _prefixstream(ten: str):
    """Mô-đun con của PrefixStream. ComfyUI đặt tên gói theo đường dẫn thư mục nên tìm theo đuôi tên."""
    for k, m in list(sys.modules.items()):
        if k.endswith("MiniMaxH3-PrefixStream." + ten):
            return m
    raise RuntimeError("Chưa nạp bộ nút ComfyUI-MiniMaxH3-PrefixStream.")


def _trong_thu_muc_ra(duong: str) -> str:
    import folder_paths

    goc = os.path.normcase(os.path.realpath(folder_paths.get_output_directory()))
    p = os.path.realpath(duong)
    try:
        trong = os.path.commonpath([goc, os.path.normcase(p)]) == goc
    except ValueError:  # khác ổ đĩa
        trong = False
    if not trong or not p.lower().endswith(".safetensors"):
        raise ValueError("Tệp latent phải là .safetensors trong thư mục ra của ComfyUI.")
    return p


class GiaiMaNoi:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "video_vae": ("VAE",),
                "audio_vae": ("VAE",),
                # JSON: [{"tep": đường dẫn latent, "chong": số khung đè lên đoạn trước}], theo thứ tự thời gian.
                "doan": ("STRING", {"default": "[]"}),
                "bat_dau": ("INT", {"default": 0, "min": 0, "max": 100000}),
                "so_khung": ("INT", {"default": 1, "min": 1, "max": 100000}),
            },
            "optional": {
                # Đoạn vừa vẽ, nối vào cuối dải.
                "latent": ("LATENT",),
                "chong_cuoi": ("INT", {"default": 0, "min": 0, "max": 400}),
            },
        }

    RETURN_TYPES = ("IMAGE", "AUDIO")
    FUNCTION = "chay"
    CATEGORY = "nts-h3"

    def chay(self, video_vae, audio_vae, doan, bat_dau, so_khung, latent=None, chong_cuoi=0):
        import nodes

        ls = _prefixstream("pipeline.latent_stitcher")
        nap = nodes.NODE_CLASS_MAPPINGS["MiniMaxLoadLatent"]()
        cua_so = []
        for i, d in enumerate(json.loads(doan)):
            l = dict(nap.load(_trong_thu_muc_ra(d["tep"]), 0)[0])
            # Ghi rõ phần đè thay vì để PrefixStream tự dò bằng cách so latent.
            l["minimax_prefix_frames"] = int(d.get("chong", 0)) if i else 0
            cua_so.append(l)
        if latent is not None:
            l = dict(latent)
            l["minimax_prefix_frames"] = int(chong_cuoi) if cua_so else 0
            cua_so.append(l)
        if not cua_so:
            raise ValueError("Không có đoạn nào để giải mã.")
        video, tieng, _ = ls.stitch_latent_chain(cua_so)
        hinh = ls.decode_video_continuous(video_vae, video)
        if hinh.shape[0] < bat_dau + so_khung:
            raise ValueError(f"Dải nối chỉ có {hinh.shape[0]} khung, cần tới khung {bat_dau + so_khung}.")
        hinh = hinh[bat_dau:bat_dau + so_khung]
        if tieng is None:
            return (hinh, None)
        am = ls.decode_audio_chunked(audio_vae, tieng)
        sr, song = am["sample_rate"], am["waveform"]
        a, b = round(bat_dau / FPS * sr), round((bat_dau + so_khung) / FPS * sr)
        song = song[..., a:b]
        if song.shape[-1] < b - a:
            song = torch.nn.functional.pad(song, (0, b - a - song.shape[-1]))
        return (hinh, {"waveform": song, "sample_rate": sr})


def _khoa_comfy():
    """API truyền mã bí mật mỗi lần bật qua biến NTS_H3_COMFY_KHOA: mọi lời gọi tới ComfyUI phải mang đúng mã ở đầu
    X-NTS-Comfy, nên chương trình khác trên máy không gọi thẳng ComfyUI để bỏ qua API được. Không có biến thì không khóa."""
    import hmac
    import os

    khoa = os.environ.get("NTS_H3_COMFY_KHOA", "")
    if not khoa:
        return
    from aiohttp import web
    import server

    @web.middleware
    async def chan(request, handler):
        if not hmac.compare_digest(request.headers.get("X-NTS-Comfy", ""), khoa):
            return web.json_response({"error": "forbidden"}, status=403)
        return await handler(request)

    server.PromptServer.instance.app.middlewares.append(chan)


_khoa_comfy()

NODE_CLASS_MAPPINGS = {"NtsH3GiaiMaNoi": GiaiMaNoi}
NODE_DISPLAY_NAME_MAPPINGS = {"NtsH3GiaiMaNoi": "nts-h3: giải mã đoạn nối"}
