"""Hai nút «góc máy khác»: DatGoc đặt một clip có sẵn vào nửa đầu của khung rộng gấp đôi, khóa nửa đó và tiếng, để H3 vẽ nửa còn
lại; CatGoc cắt lấy nửa mới và bỏ viền đen.

H3 vẽ hai nửa trong cùng một lượt nên góc mới khớp clip gốc từng khung. Mẹo chia đôi khung của siraxe (Banodoco), theo bản nút
CCpt5/ComfyUI-H3AltAngle (MIT). ComfyUI có sẵn cách vẽ theo mặt nạ cho H3, nên DatGoc chỉ dựng latent và mặt nạ.
"""
import torch

O_LATENT = 16  # một ô latent của H3 rộng 16 điểm ảnh
FPS, FPS_TIENG = 24, 40
DEN = 24 / 255  # tối hơn mức này ở mọi khung thì coi là viền đen


def hop_sach(sang: torch.Tensor, toi_da: float = 0.1) -> tuple[int, int, int, int]:
    """(trên, dưới, trái, phải) của phần hình thật. `sang`: [cao, rộng], mức sáng lớn nhất của từng điểm ảnh qua mọi khung.
    H3 hay vẽ khe đen lấn sang góc mới, có lúc vẽ thêm viền đen ở mép kia hoặc viền mỏng bo góc quanh khung."""
    cao, rong = sang.shape

    def mep(hang: torch.Tensor) -> int:
        den = torch.quantile(hang, 0.9, dim=1) < DEN
        n = int((~den).to(torch.int8).argmax()) if bool((~den).any()) else 0
        return 0 if n > toi_da * hang.shape[0] else n + 2 * (n > 0)  # thêm 2 điểm vì mép viền nhòe

    tren, duoi, trai, phai = mep(sang), cao - mep(sang.flip(0)), mep(sang.T), rong - mep(sang.T.flip(0))
    # Viền bo góc: mép đã sạch mà góc còn đen thì lấn vào thêm. Chỉ khi ít nhất hai mép có viền, để cảnh tối không bị cắt oan.
    o = 4
    co_vien = sum((tren > 0, duoi < cao, trai > 0, phai < rong)) > 1
    for lan in range(int(min(cao, rong) * 0.05) // 2 if co_vien else 0):
        goc = [(tren, trai), (tren, phai - o), (duoi - o, trai), (duoi - o, phai - o)]
        if not any(float(sang[y:y + o, x:x + o].min()) < DEN for y, x in goc):
            if lan:  # góc bo nhòe dần, lấn thêm chút cho hết hẳn
                tren, duoi, trai, phai = tren + 4, duoi - 4, trai + 4, phai - 4
            break
        tren, duoi, trai, phai = tren + 2, duoi - 2, trai + 2, phai - 2
    return tren, duoi, trai, phai


class DatGoc:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "images": ("IMAGE",),
                "vae": ("VAE",),
                # Cỡ cả khung lớn, và chỗ nửa mới bắt đầu (theo chiều ngang nếu `ngang`, không thì chiều dọc).
                "rong": ("INT", {"default": 2816, "min": 64, "max": 16384, "step": 32}),
                "cao": ("INT", {"default": 768, "min": 64, "max": 16384, "step": 32}),
                "bat_dau": ("INT", {"default": 1408, "min": 32, "max": 16384, "step": 32}),
                "ngang": ("BOOLEAN", {"default": True}),
            },
            # Có tiếng thì giữ nguyên tiếng clip gốc; không có thì H3 tự làm tiếng.
            "optional": {"audio": ("AUDIO",), "audio_vae": ("VAE",)},
        }

    RETURN_TYPES = ("LATENT",)
    FUNCTION = "chay"
    CATEGORY = "nts-h3"

    def chay(self, images, vae, rong, cao, bat_dau, ngang, audio=None, audio_vae=None):
        import comfy.nested_tensor

        n, h, w = images.shape[:3]
        if n % 17 != 5 or h > cao or w > rong or (w if ngang else h) > bat_dau:
            raise ValueError(f"Clip gốc {w}×{h}, {n} khung không vừa khung lớn {rong}×{cao}.")
        khung = torch.zeros((n, cao, rong, 3), dtype=torch.float32)
        khung[:, :h, :w] = images[..., :3]
        hinh = vae.encode(khung).float()
        del khung
        # 0 = giữ nguyên (clip gốc và khe đen), 1 = H3 vẽ.
        che = torch.ones((1, 1, hinh.shape[2], cao // O_LATENT, rong // O_LATENT), dtype=torch.float32, device=hinh.device)
        if ngang:
            che[..., :bat_dau // O_LATENT] = 0.0
        else:
            che[..., :bat_dau // O_LATENT, :] = 0.0
        dai = round(n / FPS * FPS_TIENG)
        tieng = torch.zeros((1, 32, 2, dai), dtype=hinh.dtype, device=hinh.device)
        che_tieng = torch.ones((1, 1, 2, dai), dtype=torch.float32, device=hinh.device)
        if audio is not None and audio_vae is not None:
            import comfy.audio

            song, sr = audio["waveform"][:1], audio["sample_rate"]
            sr_vae = getattr(audio_vae, "audio_sample_rate", 32000)
            if sr != sr_vae:
                song = comfy.audio.resample(song, sr, sr_vae)
            z = audio_vae.encode(song.movedim(1, -1))[..., :dai]
            tieng[..., :z.shape[-1]] = z.to(tieng)
            che_tieng[..., :z.shape[-1]] = 0.0
        ghep = comfy.nested_tensor.NestedTensor
        return ({"samples": ghep((hinh, tieng)), "noise_mask": ghep((che, che_tieng))},)


def bo_khung_lac(hinh: torch.Tensor) -> torch.Tensor:
    """H3 hay mở bằng một góc rộng rồi cắt sang góc đã xin; phần đó nằm trong đoạn đứng yên đã cắt bỏ, nhưng có lúc lọt 1–3 khung.
    Thay các khung lọt bằng khung đúng góc đầu tiên."""
    dau = hinh[:5].mean(-1)[:, None].float()
    nho = torch.nn.functional.interpolate(dau, size=(18, 32), mode="area")
    cat = [n for n in range(1, nho.shape[0]) if float((nho[n] - nho[n - 1]).abs().mean()) > 25 / 255]
    if cat:
        hinh = hinh.clone()
        hinh[:cat[-1]] = hinh[cat[-1]]
    return hinh


class CatGoc:
    @classmethod
    def INPUT_TYPES(cls):
        so = {"min": 0, "max": 16384}
        return {"required": {"images": ("IMAGE",), "bat_dau": ("INT", so), "rong": ("INT", so), "cao": ("INT", so), "ngang": ("BOOLEAN", {"default": True}),
                             # Bỏ `dau` khung đứng yên ở đầu, giữ `so_khung` khung.
                             "dau": ("INT", so), "so_khung": ("INT", so)}}

    RETURN_TYPES = ("IMAGE",)
    FUNCTION = "chay"
    CATEGORY = "nts-h3"

    def chay(self, images, bat_dau, rong, cao, ngang, dau, so_khung):
        """Lấy nửa mới của `so_khung` khung, bỏ viền đen, trả đúng `rong`×`cao`. Phần vẽ dư sát khe đủ bù thì không phải phóng hình."""
        images = images[dau:dau + so_khung]
        nua = images[:, :, bat_dau:] if ngang else images[:, bat_dau:]
        if dau:
            nua = bo_khung_lac(nua)
        tren, duoi, trai, phai = hop_sach(nua[::8].amax(dim=(0, 3)).float().cpu())
        w, h = phai - trai, duoi - tren
        ti = min(1.0, w / rong, h / cao)
        lay_w, lay_h = min(w, round(rong * ti)), min(h, round(cao * ti))
        # Phần dư luôn nằm sát khe nên giữ phía xa khe; chiều kia lấy giữa.
        x = phai - lay_w if ngang else trai + (w - lay_w) // 2
        y = tren + (h - lay_h) // 2 if ngang else duoi - lay_h
        hinh = nua[:, y:y + lay_h, x:x + lay_w]
        if (lay_w, lay_h) != (rong, cao):
            import comfy.utils

            hinh = comfy.utils.common_upscale(hinh.movedim(-1, 1), rong, cao, "lanczos", "disabled").movedim(1, -1)
        return (hinh,)
