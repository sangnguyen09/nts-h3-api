"""Bật, theo dõi và gọi ComfyUI. ComfyUI chỉ nghe trong máy; chỉ nạp hai bộ nút đã soát mã."""
from __future__ import annotations

import json
import os
import pathlib
import signal
import secrets
import subprocess
import time
from contextlib import ExitStack, contextmanager

import httpx
from websockets.exceptions import WebSocketException
from websockets.sync.client import connect

from .cau_hinh import CauHinh
from .loi import Loi

# PrefixStream (MIT) nối tiếp video bằng latent; nts-h3-noi là nút riêng của API (thư mục comfy-nut/ trong kho này).
NUT_CHO_PHEP = ["comfyui-SelfLift", "ComfyUI-YCNodes-MiniMax-H3", "ComfyUI-MiniMaxH3-PrefixStream", "nts-h3-noi"]
THU_MUC_MODEL = ("diffusion_models", "text_encoders", "vae", "loras", "latent_upscale_models")
HET_BO_NHO = ("out of memory", "allocat", "1455")


class MayComfy:
    def __init__(self, ch: CauHinh):
        self.ch = ch
        self.url = f"http://127.0.0.1:{ch.comfy_cong}"
        self.vao, self.ra = ch.du_lieu / "tep", ch.du_lieu / "comfy" / "ra"
        self.nhat_ky = ch.du_lieu / "comfy" / "comfy.log"
        self._so_tien_trinh = ch.du_lieu / "comfy" / "comfy.pid"
        self._p: subprocess.Popen | None = None
        # Mã bí mật mỗi lần chạy API: nút nts-h3-noi chặn mọi lời gọi tới ComfyUI không mang mã này (chương trình hay trang web khác trên máy không điều khiển được ComfyUI).
        self._bi_mat = secrets.token_urlsafe(32)
        self._http = httpx.Client(base_url=self.url, timeout=60, trust_env=False, headers={"X-NTS-Comfy": self._bi_mat})
        # ComfyUI nạp model vào card ở video đầu tiên sau khi bật; bộ chạy đặt True khi một video xong.
        # Máy thuê đọc model từ ổ mạng nên video đầu chậm hơn hẳn (đo 18/12/2026: khoảng 27 phút so với 2 phút).
        self.da_nap = False

    # ---------- Tiến trình ----------
    def lenh(self) -> list[str]:
        nha = self.ch.du_lieu / "comfy"
        duong = nha / "duong-model.yaml"
        # JSON là YAML hợp lệ nên không cần thư viện YAML.
        duong.write_text(json.dumps({f"kho{n}": {"base_path": m.as_posix(), **{t: t for t in THU_MUC_MODEL}} for n, m in enumerate(self.ch.models)}), encoding="utf-8")
        return [str(self.ch.comfy_python), "main.py", "--listen", "127.0.0.1", "--port", str(self.ch.comfy_cong), "--disable-auto-launch", "--offline",
                # Không ghi quy trình và lời dẫn vào tệp MP4.
                "--disable-metadata", "--disable-all-custom-nodes", "--whitelist-custom-nodes", *NUT_CHO_PHEP,
                "--extra-model-paths-config", str(duong), "--input-directory", str(self.vao), "--output-directory", str(self.ra),
                "--temp-directory", str(nha / "tam"), "--user-directory", str(nha / "nguoi-dung"),
                "--vram-headroom", str(self.ch.chua_card_gb), *self.ch.comfy_co]

    def song(self) -> bool:
        return self._p is not None and self._p.poll() is None

    def bat(self, dung=lambda: False) -> None:
        if self.song():
            return
        for t in (self.vao, self.ra, self.ch.du_lieu / "comfy" / "tam", self.ch.du_lieu / "comfy" / "nguoi-dung"):
            t.mkdir(parents=True, exist_ok=True)
        self._dep_ban_cu()
        self.da_nap = False
        # Biến Python của tiến trình cha mà lọt xuống thì ComfyUI nạp nhầm thư viện của bản Python khác.
        moi_truong = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PYTHON", "VIRTUAL_ENV", "__PYVENV", "H3_"))}
        moi_truong["NTS_H3_COMFY_KHOA"] = self._bi_mat
        try:
            with self.nhat_ky.open("w", encoding="utf-8") as ghi:
                self._p = subprocess.Popen(self.lenh(), cwd=self.ch.comfy, env=moi_truong, stdout=ghi, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            raise Loi("ENGINE_MISSING", f"Không chạy được ComfyUI ở {self.ch.comfy}: {e.strerror}. Kiểm mục comfy và comfy_python trong cau-hinh.json.", 500) from None
        self._so_tien_trinh.write_text(str(self._p.pid))
        het = time.time() + 240
        while time.time() < het and not dung():
            if not self.song():
                raise Loi("ENGINE_FAILED", f"ComfyUI tắt ngay khi bật. Xem {self.nhat_ky}.", 500)
            try:
                self._http.get("/system_stats", timeout=3).raise_for_status()
                return
            except httpx.HTTPError:
                time.sleep(0.5)
        self.tat()
        if not dung():
            raise Loi("ENGINE_FAILED", f"ComfyUI không trả lời sau 4 phút. Xem {self.nhat_ky}.", 500)

    def _dep_ban_cu(self) -> None:
        """API lần trước bị tắt ngang thì ComfyUI của nó còn giữ card. Chỉ tắt khi chắc chắn đó là tiến trình của bản cài này."""
        try:
            r = self._http.get("/system_stats", timeout=3)
            # 403: ComfyUI có lớp khóa của nts-h3-noi nhưng mang mã bí mật của lần chạy API trước.
            cua_minh = self._so_tien_trinh.exists() and (r.status_code == 403 or str(self.ra) in r.json()["system"]["argv"])
        except (httpx.HTTPError, ValueError, KeyError):
            return
        if not cua_minh:
            raise Loi("ENGINE_PORT_BUSY", f"Cổng {self.ch.comfy_cong} đang có chương trình khác dùng. Đổi mục comfy_cong trong cau-hinh.json.", 500)
        try:
            os.kill(int(self._so_tien_trinh.read_text()), signal.SIGTERM)
        except (OSError, ValueError):
            pass
        for _ in range(40):
            try:
                self._http.get("/system_stats", timeout=1)
                time.sleep(0.5)
            except httpx.HTTPError:
                return

    def tat(self) -> None:
        if self._p and self._p.poll() is None:
            self._p.terminate()
            try:
                self._p.wait(15)
            except subprocess.TimeoutExpired:
                self._p.kill()
                self._p.wait(5)
        self._p = None
        self.da_nap = False
        self._so_tien_trinh.unlink(missing_ok=True)

    # ---------- Gọi ----------
    def gui(self, quy_trinh: dict, ma: str) -> None:
        r = self._http.post("/prompt", json={"prompt": quy_trinh, "prompt_id": ma, "client_id": ma})
        if r.status_code != 200:
            v = r.json() if "json" in r.headers.get("content-type", "") else {}
            chi_tiet = "; ".join(f"{n.get('class_type')}: {e.get('message')} {e.get('details', '')}" for n in (v.get("node_errors") or {}).values() for e in n.get("errors", []))
            raise Loi("ENGINE_REJECTED", f"ComfyUI không nhận quy trình: {(chi_tiet or (v.get('error') or {}).get('message') or r.text)[:400]}", 500)

    def ket_cuc(self, ma: str) -> dict | None:
        """None = chưa xong. Xong thì trả {"tep": đường dẫn} hoặc {"huy": True} hoặc {"loi": Loi}."""
        h = self._http.get(f"/history/{ma}").json().get(ma)
        if not h:
            return None
        loai = {m[0]: m[1] for m in h["status"].get("messages", [])}
        if h["status"].get("status_str") == "success":
            for o in h["outputs"].values():
                for f in (x for ds in o.values() if isinstance(ds, list) for x in ds if isinstance(x, dict)):
                    if f.get("type") == "output" and str(f.get("filename", "")).endswith(".mp4"):
                        return {"tep": self.ra / f.get("subfolder", "") / f["filename"]}
            return {"loi": Loi("ENGINE_NO_OUTPUT", "ComfyUI báo xong nhưng không có video.", 500)}
        if "execution_interrupted" in loai:
            return {"huy": True}
        noi = str(loai.get("execution_error", {}).get("exception_message") or "không rõ lý do").strip()
        if any(t in noi.lower() for t in HET_BO_NHO):
            return {"loi": Loi("OUT_OF_MEMORY", "Card đồ họa hoặc máy thiếu bộ nhớ. Giảm cỡ hình, giảm số giây, hoặc tắt bớt chương trình đang dùng card.", 500)}
        return {"loi": Loi("ENGINE_ERROR", f"ComfyUI báo lỗi: {noi[:400]}", 500)}

    def huy(self, ma: str) -> None:
        self._http.post("/queue", json={"delete": [ma]})
        self._http.post("/interrupt", json={"prompt_id": ma})

    def nha_bo_nho(self) -> None:
        try:
            self._http.post("/free", json={"unload_models": True, "free_memory": True})
        except httpx.HTTPError:
            pass

    @contextmanager
    def tien_do(self, ma: str):
        """Đường nghe tiến độ; không nối được thì trả None, việc vẫn chạy và vẫn biết lúc xong."""
        with ExitStack() as s:
            try:
                ws = s.enter_context(connect(f"ws://127.0.0.1:{self.ch.comfy_cong}/ws?clientId={ma}", open_timeout=5, max_size=64 * 1024 * 1024, proxy=None,
                                             additional_headers={"X-NTS-Comfy": self._bi_mat}))
            except (OSError, WebSocketException, TimeoutError):
                ws = None
            yield ws
