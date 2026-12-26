"""Nhận biết, đo và chuẩn bị tệp bằng ffprobe/ffmpeg. Không tin tên tệp hay kiểu do người gửi khai."""
from __future__ import annotations

import json
import pathlib
import subprocess
from dataclasses import dataclass

from .loi import Loi

# Cỡ tệp tối đa theo loại.
TRAN = {"image": 40 * 1024 * 1024, "video": 200 * 1024 * 1024, "audio": 40 * 1024 * 1024}
KHONG_CUA_SO = getattr(subprocess, "CREATE_NO_WINDOW", 0)


@dataclass
class SoDo:
    giay: float = 0.0
    rong: int = 0
    cao: int = 0
    fps: float = 0.0
    khung: int = 0
    co_tieng: bool = False


def nhan_dang(dau: bytes) -> tuple[str, str] | None:
    if dau.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png", "image"
    if dau.startswith(b"\xff\xd8\xff"):
        return "jpg", "image"
    if dau[:4] == b"RIFF":
        return {b"WEBP": ("webp", "image"), b"WAVE": ("wav", "audio")}.get(dau[8:12])
    if dau[4:8] == b"ftyp":
        if dau[8:12] in (b"heic", b"heix", b"mif1", b"avif"):
            return None
        return ("m4a", "audio") if dau[8:11] == b"M4A" else ("mp4", "video")
    if dau.startswith(b"ID3") or (len(dau) > 1 and dau[0] == 0xFF and dau[1] & 0xE6 == 0xE2):
        return "mp3", "audio"
    return ("flac", "audio") if dau.startswith(b"fLaC") else None


class CongCu:
    def __init__(self, thu_muc: str = ""):
        goc = pathlib.Path(thu_muc) if thu_muc else None
        self.ffmpeg = str(goc / "ffmpeg") if goc else "ffmpeg"
        self.ffprobe = str(goc / "ffprobe") if goc else "ffprobe"

    def _chay(self, lenh: list[str], cho: float) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(lenh, capture_output=True, timeout=cho, stdin=subprocess.DEVNULL, creationflags=KHONG_CUA_SO)
        except FileNotFoundError:
            raise Loi("FFMPEG_MISSING", "Máy chủ thiếu ffmpeg. Cài ffmpeg hoặc khai mục ffmpeg trong cau-hinh.json.", 500) from None
        except subprocess.TimeoutExpired:
            raise Loi("MEDIA_TIMEOUT", "Đọc tệp quá lâu, tệp có thể bị hỏng.") from None

    def do(self, tep: pathlib.Path) -> SoDo:
        ra = self._chay([self.ffprobe, "-v", "error", "-protocol_whitelist", "file", "-show_entries", "stream=codec_type,width,height,avg_frame_rate,nb_frames:stream_side_data=rotation:format=duration", "-of", "json", str(tep)], 30)
        try:
            v = json.loads(ra.stdout)
            luong = v["streams"]
        except (ValueError, KeyError):
            raise Loi("MEDIA_UNREADABLE", "Không đọc được tệp, tệp có thể bị hỏng.") from None
        hinh = next((s for s in luong if s["codec_type"] == "video"), {})
        tu, mau = (hinh.get("avg_frame_rate") or "0/1").split("/")
        rong, cao = int(hinh.get("width") or 0), int(hinh.get("height") or 0)
        # Video quay dọc bằng điện thoại ghi hình nằm ngang kèm góc xoay; ffmpeg tự xoay lúc đọc nên cỡ thật là cỡ đã xoay.
        if any(round(float(d.get("rotation") or 0)) % 180 for d in hinh.get("side_data_list", [])):
            rong, cao = cao, rong
        return SoDo(float(v.get("format", {}).get("duration") or 0), rong, cao,
                    float(tu) / float(mau) if float(mau) else 0.0, int(hinh.get("nb_frames") or 0), any(s["codec_type"] == "audio" for s in luong))

    def video_24(self, vao: pathlib.Path, ra: pathlib.Path, canh_ngan: int | None) -> None:
        """Video tham chiếu phải đúng 24 khung/giây thì H3 mới hiểu đúng nhịp; bỏ tiếng vì tiếng gửi thành tệp riêng.
        `canh_ngan`: thu nhỏ tới cạnh ngắn này (không phóng to). H3 đọc lại cả video ở mỗi bước nên cỡ nhỏ chạy nhanh hơn nhiều."""
        vua = "fps=24" if not canh_ngan else f"fps=24,scale='if(gt(iw,ih),-2,min(iw,{canh_ngan}))':'if(gt(iw,ih),min(ih,{canh_ngan}),-2)'"
        tam = ra.with_suffix(".tam.mp4")
        kq = self._chay([self.ffmpeg, "-y", "-v", "error", "-protocol_whitelist", "file", "-i", str(vao), "-an", "-vf", vua, "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-pix_fmt", "yuv420p", str(tam)], 300)
        if kq.returncode or not tam.exists():
            raise Loi("MEDIA_UNREADABLE", "Không chuyển được video tham chiếu sang 24 khung/giây.")
        tam.replace(ra)

    def clip_goc(self, vao: pathlib.Path, ra: pathlib.Path, rong: int, cao: int, dau: int, tong: int, co_tieng: bool) -> None:
        """Clip gốc của góc máy khác: 24 khung/giây, cắt giữa cho vừa cỡ, đứng yên `dau` khung ở đầu và đủ `tong` khung H3 vẽ được ở cuối.
        Tiếng ghi riêng ra tệp WAV cùng tên, bù im lặng cho đủ độ dài."""
        hinh = f"fps=24,scale={rong}:{cao}:force_original_aspect_ratio=increase:flags=lanczos,crop={rong}:{cao},setsar=1,tpad=start={dau}:start_mode=clone:stop=-1:stop_mode=clone"
        lenh = [([*"-an -vf".split(), hinh, "-frames:v", str(tong), *"-c:v libx264 -crf 8 -preset fast -pix_fmt yuv420p".split()], ra)]
        if co_tieng:
            lenh.append(([*"-vn -af".split(), f"aresample=48000:first_pts=0,adelay={round(dau / 24 * 1000)}:all=1,apad", "-t", f"{tong / 24:.6f}", *"-ac 2 -c:a pcm_s16le".split()], ra.with_suffix(".wav")))
        for muc, dich in lenh:
            tam = dich.with_name(f"{dich.stem}.tam{dich.suffix}")
            kq = self._chay([self.ffmpeg, "-y", "-v", "error", "-protocol_whitelist", "file", "-i", str(vao), *muc, str(tam)], 300)
            if kq.returncode or not tam.exists():
                raise Loi("MEDIA_UNREADABLE", "Không đọc được clip gốc, tệp có thể bị hỏng.")
            tam.replace(dich)

    def khung_nho(self, tep: pathlib.Path, rong: int, cao: int) -> list[bytes]:
        """Mọi khung hình thu nhỏ thành ảnh xám `rong`×`cao`, để so nhanh hai video."""
        ra = self._chay([self.ffmpeg, "-v", "error", "-protocol_whitelist", "file", "-i", str(tep), "-vf", f"scale={rong}:{cao}:flags=area,format=gray", "-f", "rawvideo", "-"], 120).stdout
        return [ra[i:i + rong * cao] for i in range(0, len(ra) - rong * cao + 1, rong * cao)]
