"""Bộ chạy: một luồng duy nhất lấy việc cũ nhất trong sổ, làm tới khi có kết cục, rồi tới việc kế."""
from __future__ import annotations

import json
import logging
import threading
import time

import httpx
from websockets.exceptions import WebSocketException

from . import goc_may
from .cau_hinh import CauHinh
from .comfy import MayComfy
from .graph import ViecVe, dung
from .loi import Loi
from .media import CongCu
from .so_viec import SoViec
from .tai_model import TaiModel

log = logging.getLogger("h3api")


class BoChay(threading.Thread):
    def __init__(self, ch: CauHinh, so: SoViec, may: MayComfy, cong_cu: CongCu, tai: TaiModel | None = None, thoat=lambda: None):
        """`tai`: việc tải model đang chạy ngầm, chưa xong thì chưa làm video. `thoat`: tắt hẳn API khi rảnh quá `tu_thoat_phut`."""
        super().__init__(daemon=True, name="bo-chay")
        self.ch, self.so, self.may, self.cong_cu, self.tai, self.thoat = ch, so, may, cong_cu, tai, thoat
        self.ranh_tu = time.time()
        self.video = ch.du_lieu / "video"
        self.video.mkdir(parents=True, exist_ok=True)
        # Latent của từng video, để nối tiếp về sau. Phải nằm trong thư mục ra của ComfyUI: nút nts-h3-noi chỉ đọc ở đó.
        self.latent = may.ra / "latent"
        self._goi, self._dung = threading.Event(), threading.Event()
        # Tiến độ của việc đang chạy; chỉ để hiện nên không ghi vào sổ.
        self.tien_do: dict = {}

    def goi(self) -> None:
        self._goi.set()

    def nghi(self) -> None:
        self._dung.set()
        self._goi.set()
        self.join(30)
        self.may.tat()

    def dang_chay(self) -> dict | None:
        """Việc đang chạy, để /v1/health (không cần khóa) hiện: chỉ giai đoạn, phần trăm, số giây; không có mã việc hay lời dẫn.
        Giai đoạn: `starting` bật ComfyUI, `loading` nạp model và đọc lời dẫn, `sampling` vẽ, `finishing` giải mã và ghép."""
        t = self.tien_do
        if not t:
            return None
        return {"stage": t.get("giai_doan", "starting"), "progress": t.get("phan_tram", 0), "seconds": round(time.time() - t.get("tu", time.time()))}

    def con_ranh(self) -> float | None:
        """Còn bao nhiêu giây nữa thì API tự tắt hẳn; None nếu không tự tắt hoặc đang có việc."""
        if not self.ch.tu_thoat_phut or self.so.hang() or (self.tai and not self.tai.xong.is_set()):
            return None
        return max(0.0, self.ch.tu_thoat_phut * 60 - (time.time() - self.ranh_tu))

    def run(self) -> None:
        # Tải model lần đầu chưa xong thì chưa tính rảnh.
        if self.tai:
            while not self.tai.xong.wait(5) and not self._dung.is_set():
                pass
            self.ranh_tu = time.time()
        while not self._dung.is_set():
            self.don_cu()
            viec = self.so.ke()
            if not viec:
                ranh = time.time() - self.ranh_tu
                if self.ch.tu_thoat_phut and ranh > self.ch.tu_thoat_phut * 60:
                    log.info("rảnh %g phút, tắt hẳn API", self.ch.tu_thoat_phut)
                    self.may.tat()
                    self.thoat()
                    return
                if self.ch.tra_card_phut and self.may.song() and ranh > self.ch.tra_card_phut * 60:
                    log.info("rảnh %g phút, tắt ComfyUI để trả card", self.ch.tra_card_phut)
                    self.may.tat()
                # Tính lại mỗi vòng: cấu hình đổi lúc đang chạy thì áp dụng ngay.
                self._goi.wait(min([x * 60 for x in (self.ch.tra_card_phut, self.ch.tu_thoat_phut) if x] + [30]))
                self._goi.clear()
                continue
            if self.so.bat_dau(viec["id"]):
                self._mot(viec)
            self.ranh_tu = time.time()

    def _mot(self, viec: dict) -> None:
        ma = viec["id"]
        self.tien_do = {"id": ma, "phan_tram": 0, "giai_doan": "starting", "tu": time.time()}
        try:
            kq = self._lam(viec)
            self.so.ket_thuc(ma, "cancelled" if kq is None else "succeeded", ket_qua=kq)
            if kq is not None:
                self.may.da_nap = True
        except Loi as e:
            self.so.ket_thuc(ma, "failed", loi=e.dang_json())
        except (httpx.HTTPError, OSError, ValueError, KeyError) as e:
            log.exception("việc %s hỏng", ma)
            e = Loi("ENGINE_LOST", "ComfyUI dừng đột ngột khi đang làm video này. Đặt lại để làm từ đầu.") if not self.may.song() else Loi("INTERNAL", f"Lỗi trong API: {type(e).__name__}.")
            self.so.ket_thuc(ma, "failed", loi=e.dang_json())
        finally:
            self.tien_do = {}

    def _huy(self, ma: str) -> bool:
        return self._dung.is_set() or bool(self.so.lay(ma)["huy"])

    def _lam(self, viec: dict) -> dict | None:
        """Trả kết quả, hoặc None nếu bị hủy."""
        ma, y = viec["id"], viec["yeu_cau"]
        self.may.bat(lambda: self._huy(ma))
        if self._huy(ma):
            return None
        self.tien_do["giai_doan"] = "loading"
        # Latent của góc máy khác là cả khung đôi, không nối tiếp được nên không lưu.
        v = ViecVe(**y["viec"], ra=f"h3/{ma}", luu_latent=None if y["viec"].get("goc") else f"h3/{ma}-lat")
        with self.may.tien_do(ma) as ws:
            self.may.gui(dung(v, y["che_do"], y["tep_model"], [tuple(x) for x in y["loras"]]), ma)
            cuoi = self._theo(ma, y["che_do"], ws)
        if cuoi is None or cuoi.get("huy"):
            return None
        if "loi" in cuoi:
            if cuoi["loi"].ma == "OUT_OF_MEMORY":
                self.may.nha_bo_nho()
            raise cuoi["loi"]
        do = self.cong_cu.do(cuoi["tep"])
        if (do.rong, do.cao, do.khung) != (v.rong, v.cao, v.khung) or do.co_tieng != v.co_tieng:
            raise Loi("OUTPUT_MISMATCH", f"Video ra {do.rong}×{do.cao}, {do.khung} khung, khác yêu cầu {v.rong}×{v.cao}, {v.khung} khung.", 500)
        dich = self.video / f"{ma}.mp4"
        cuoi["tep"].replace(dich)
        ra = {"rong": do.rong, "cao": do.cao, "khung": do.khung, "giay": do.giay, "co_tieng": do.co_tieng, "byte": dich.stat().st_size, "noi_duoc": False}
        if v.goc:
            return {**ra, "canh_bao": self._soat_goc(ma, v.goc, dich)}
        lat = self.may.ra / "h3" / f"{ma}-lat_00001.safetensors"
        if noi_duoc := lat.is_file():
            self.latent.mkdir(parents=True, exist_ok=True)
            lat.replace(self.latent / f"{ma}.safetensors")
        else:
            log.warning("việc %s không lưu được latent, không nối tiếp được", ma)
        return {**ra, "noi_duoc": noi_duoc}

    def _soat_goc(self, ma: str, goc: dict, moi) -> list[str]:
        """So góc mới với clip gốc. Soát hỏng thì bỏ qua: video đã vẽ xong, không vì thế mà mất."""
        try:
            nho = lambda t: self.cong_cu.khung_nho(t, *goc_may.CO_NHO)  # noqa: E731
            return goc_may.soat(nho(self.may.vao / goc["video"])[goc["dau"]:], nho(moi))
        except (Loi, OSError) as e:
            log.warning("việc %s không soát được góc máy: %s", ma, e)
            return []

    def _theo(self, ma: str, cd: dict, ws) -> dict | None:
        tong = (cd.get("buoc", 0) + cd.get("buoc_hoan_thien", 0)) or len(cd.get("sigmas", "").split(",")) - 1
        xong, truoc, da_huy, hoi, het = 0, 0, False, 0.0, time.time() + self.ch.toi_da_phut * 60
        while True:
            if ws:
                try:
                    tin = ws.recv(timeout=1.0)
                    if isinstance(tin, str) and (t := json.loads(tin)).get("type") == "progress_state" and t["data"].get("prompt_id") == ma:
                        nut = t["data"].get("nodes", {})
                        if (b := nut.get("lay_mau")) and b.get("max", 0) > 1:
                            # Chạy hai chặng thì bộ đếm của nút quay về 0 giữa chừng: cộng dồn chặng trước.
                            xong += truoc if b["value"] < truoc else 0
                            truoc = b["value"]
                            self.tien_do["phan_tram"] = max(self.tien_do["phan_tram"], 5 + round(85 * min(1.0, (xong + truoc) / tong)))
                            self.tien_do["giai_doan"] = "sampling"
                        elif any(nut.get(n, {}).get("state") == "running" for n in ("giai_ma", "ghep", "luu")):
                            self.tien_do["phan_tram"] = max(self.tien_do["phan_tram"], 95)
                            self.tien_do["giai_doan"] = "finishing"
                except TimeoutError:
                    pass
                except (WebSocketException, ValueError, OSError):
                    ws = None
            else:
                time.sleep(1.0)
            if time.time() - hoi < 1.0:
                continue
            hoi = time.time()
            if cuoi := self.may.ket_cuc(ma):
                return cuoi
            if not self.may.song():
                raise Loi("ENGINE_LOST", "ComfyUI dừng đột ngột khi đang làm video này, thường do thiếu bộ nhớ. Đặt lại để làm từ đầu.")
            if time.time() > het:
                # Tắt hẳn ComfyUI để việc kẹt không chặn việc sau; việc sau sẽ tự bật lại.
                self.may.tat()
                if da_huy:
                    return None
                raise Loi("TIMEOUT", f"Làm quá {self.ch.toi_da_phut:g} phút nên đã dừng.")
            if not da_huy and self._huy(ma):
                self.may.huy(ma)
                da_huy = True
                # ComfyUI dừng ở cuối bước đang chạy; chờ có hạn để không treo hàng chờ.
                het = min(het, time.time() + 180)

    def don_cu(self) -> None:
        """Xóa việc, video và tệp gửi lên đã quá hạn giữ."""
        moc = time.time() - self.ch.giu_gio * 3600
        for ma in self.so.cu_hon(moc):
            (self.video / f"{ma}.mp4").unlink(missing_ok=True)
            (self.latent / f"{ma}.safetensors").unlink(missing_ok=True)
            self.so.xoa(ma)
        dung_toi = self.so.tep_dang_dung()
        for t in self.may.vao.glob("*.*") if self.may.vao.exists() else ():
            if t.name not in dung_toi and t.stat().st_mtime < moc:
                t.unlink(missing_ok=True)
