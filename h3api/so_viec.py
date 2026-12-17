"""Sổ việc SQLite: nguồn sự thật duy nhất về mọi lượt tạo video, còn nguyên khi API khởi động lại."""
from __future__ import annotations

import json
import pathlib
import sqlite3
import statistics
import threading
import time
import uuid

from .loi import Loi

XONG = ("succeeded", "failed", "cancelled")


class SoViec:
    def __init__(self, tep: pathlib.Path):
        tep.parent.mkdir(parents=True, exist_ok=True)
        self._khoa = threading.RLock()
        self._db = sqlite3.connect(tep, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("""CREATE TABLE IF NOT EXISTS viec (
            id TEXT PRIMARY KEY, ma_khach TEXT UNIQUE, trang_thai TEXT NOT NULL, tao_luc REAL NOT NULL, chay_luc REAL, xong_luc REAL,
            huy INTEGER NOT NULL DEFAULT 0, yeu_cau TEXT NOT NULL, ket_qua TEXT, loi TEXT)""")
        self._db.commit()

    def dong(self) -> None:
        with self._khoa:
            self._db.close()

    def _mot(self, cau: str, *tham) -> dict | None:
        with self._khoa:
            r = self._db.execute(cau, tham).fetchone()
        if not r:
            return None
        v = dict(r)
        for o in ("yeu_cau", "ket_qua", "loi"):
            v[o] = json.loads(v[o]) if v[o] else None
        return v

    def _dem(self, cau: str, *tham) -> int:
        with self._khoa:
            return self._db.execute(cau, tham).fetchone()[0]

    def _ghi(self, cau: str, *tham) -> int:
        with self._khoa, self._db:
            return self._db.execute(cau, tham).rowcount

    def lay(self, ma: str) -> dict | None:
        return self._mot("SELECT * FROM viec WHERE id=?", ma)

    def theo_ma_khach(self, ma_khach: str, noi_dung: dict) -> dict | None:
        cu = self._mot("SELECT * FROM viec WHERE ma_khach=?", ma_khach)
        if cu and cu["yeu_cau"]["noi_dung"] != json.loads(json.dumps(noi_dung)):
            raise Loi("IDEMPOTENCY_CONFLICT", "Mã yêu cầu này đã dùng cho một nội dung khác.", 409)
        return cu

    def them(self, yeu_cau: dict, ma_khach: str | None) -> tuple[dict, bool]:
        """Trả (việc, có phải việc mới). Cùng mã khách thì trả việc cũ; cùng mã mà khác nội dung thì báo lỗi."""
        chu = json.dumps(yeu_cau, ensure_ascii=False)
        with self._khoa:
            if ma_khach and (cu := self.theo_ma_khach(ma_khach, yeu_cau["noi_dung"])):
                return cu, False
            ma = str(uuid.uuid4())  # ComfyUI chỉ nhận mã đúng dạng UUID có gạch nối
            self._ghi("INSERT INTO viec (id, ma_khach, trang_thai, tao_luc, yeu_cau) VALUES (?,?,'queued',?,?)", ma, ma_khach, time.time(), chu)
            return self.lay(ma), True

    def ke(self) -> dict | None:
        return self._mot("SELECT * FROM viec WHERE trang_thai='queued' ORDER BY tao_luc, rowid LIMIT 1")

    def hang(self, ma: str | None = None) -> int:
        """Số việc đang chờ hoặc chạy; có mã thì đếm số việc đứng trước việc đó."""
        if not ma:
            return self._dem("SELECT COUNT(*) FROM viec WHERE trang_thai IN ('queued','running')")
        return self._dem("SELECT COUNT(*) FROM viec WHERE trang_thai IN ('queued','running') AND (tao_luc, rowid) < (SELECT tao_luc, rowid FROM viec WHERE id=?)", ma)

    def bat_dau(self, ma: str) -> bool:
        return self._ghi("UPDATE viec SET trang_thai='running', chay_luc=? WHERE id=? AND trang_thai='queued'", time.time(), ma) == 1

    def ket_thuc(self, ma: str, trang_thai: str, ket_qua: dict | None = None, loi: dict | None = None) -> None:
        g = lambda v: json.dumps(v, ensure_ascii=False) if v else None  # noqa: E731
        self._ghi("UPDATE viec SET trang_thai=?, xong_luc=?, ket_qua=?, loi=? WHERE id=? AND trang_thai IN ('queued','running')", trang_thai, time.time(), g(ket_qua), g(loi), ma)

    def huy(self, ma: str) -> None:
        """Việc đang chờ hủy ngay; việc đang chạy đánh dấu để bộ chạy dừng."""
        with self._khoa:
            self._ghi("UPDATE viec SET huy=1 WHERE id=?", ma)
            self._ghi("UPDATE viec SET trang_thai='cancelled', xong_luc=? WHERE id=? AND trang_thai='queued'", time.time(), ma)

    def don_dang_do(self) -> int:
        """Lúc khởi động: việc đang chạy dở của lần trước không còn ai làm."""
        loi = json.dumps(Loi("SERVER_RESTARTED", "API khởi động lại khi đang làm video này. Đặt lại để làm từ đầu.").dang_json(), ensure_ascii=False)
        return self._ghi("UPDATE viec SET trang_thai='failed', xong_luc=?, loi=? WHERE trang_thai='running'", time.time(), loi)

    def giay_thuong(self, dau_van: str) -> float | None:
        """Số giây máy thường mất của các lượt giống hệt về chế độ, cỡ và độ dài."""
        with self._khoa:
            ds = [r["xong_luc"] - r["chay_luc"] for r in self._db.execute(
                "SELECT chay_luc, xong_luc FROM viec WHERE trang_thai='succeeded' AND json_extract(yeu_cau,'$.dau_van')=? ORDER BY xong_luc DESC LIMIT 5", (dau_van,))]
        return statistics.median(ds) if ds else None

    def cu_hon(self, luc: float) -> list[str]:
        with self._khoa:
            return [r["id"] for r in self._db.execute("SELECT id FROM viec WHERE xong_luc IS NOT NULL AND xong_luc < ?", (luc,))]

    def xoa(self, ma: str) -> None:
        self._ghi("DELETE FROM viec WHERE id=?", ma)

    def tep_dang_dung(self) -> set[str]:
        with self._khoa:
            ds = [json.loads(r["yeu_cau"]) for r in self._db.execute("SELECT yeu_cau FROM viec WHERE trang_thai IN ('queued','running')")]
        return {t for y in ds for t in y["tep"]}
