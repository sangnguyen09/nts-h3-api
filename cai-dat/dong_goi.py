"""Đóng gói bộ cài máy H3 cho khách (Windows): một tệp zip mã nguồn, lấy đúng các byte đã commit (git archive).

Dùng (ở thư mục gốc dự án, sau khi commit):  uv run python cai-dat/dong_goi.py --ra <thư mục ra> [--ref HEAD]
Ra: <thư mục ra>/nts-h3-may-<bản>.zip. Khách giải nén rồi chạy cai-dat.ps1 (xem HUONG-DAN.md trong gói).
Gói chỉ có phần máy H3 cần để chạy: không có kiểm thử, kịch bản thử, tài liệu nội bộ, model hay khóa nào.
"""
from __future__ import annotations

import argparse
import io
import pathlib
import subprocess
import sys
import tarfile
import zipfile

GOC = pathlib.Path(__file__).resolve().parent.parent
# Phần đưa vào gói. Thêm thư mục mới mà máy H3 cần lúc chạy thì thêm vào đây.
# LICENSE: GPL-3.0 bắt bản phát hành gửi kèm bản giấy phép.
PHAN = ["h3api", "config", "comfy-nut", "cloud/thu-vien-api.txt", "cloud/rang-buoc.txt", "chay.py", "cai-dat.ps1", "giay-phep", "LICENSE"]
# Đổi tên khi vào gói: hướng dẫn cho khách nằm ngay ở gốc.
DOI_TEN = {"docs/CAI-DAT-KHACH.md": "HUONG-DAN.md"}

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
sys.stderr.reconfigure(encoding="utf-8")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--ra", type=pathlib.Path, required=True)
    p.add_argument("--ref", default="HEAD", help="commit hoặc tag để đóng gói (mặc định HEAD)")
    a = p.parse_args()
    if subprocess.run(["git", "status", "--porcelain", "--", *PHAN, *DOI_TEN], cwd=GOC, capture_output=True, text=True).stdout.strip() and a.ref == "HEAD":
        print("Lưu ý: có thay đổi chưa commit trong phần đóng gói; gói lấy bản đã commit, không lấy các thay đổi đó.")
    sys.path.insert(0, str(GOC))
    from h3api import __version__
    ten = f"nts-h3-may-{__version__}"
    # core.autocrlf=false: lấy đúng byte trong git, không đổi xuống dòng theo máy Windows.
    tho = subprocess.run(["git", "-c", "core.autocrlf=false", "archive", "--format=tar", a.ref, *PHAN, *DOI_TEN], cwd=GOC, capture_output=True, check=True).stdout
    a.ra.mkdir(parents=True, exist_ok=True)
    ra = a.ra / f"{ten}.zip"
    so = 0
    with tarfile.open(fileobj=io.BytesIO(tho)) as t, zipfile.ZipFile(ra, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for m in t.getmembers():
            if not m.isfile() or "__pycache__" in m.name:
                continue
            z.writestr(f"{ten}/{DOI_TEN.get(m.name, m.name)}", t.extractfile(m).read())
            so += 1
    with zipfile.ZipFile(ra) as z:
        ten_tep = set(z.namelist())
    thieu = [f"{ten}/{x}" for x in ("chay.py", "cai-dat.ps1", "HUONG-DAN.md", "LICENSE", "h3api/__main__.py", "giay-phep/NOTICE.txt") if f"{ten}/{x}" not in ten_tep]
    if thieu:
        raise SystemExit(f"Gói thiếu: {thieu}")
    lot = [x for x in ten_tep if x.endswith((".pem", ".key")) or x.endswith("cau-hinh.json")]
    if lot:
        raise SystemExit(f"Gói lọt tệp không được giao: {lot}")
    print(f"XONG: {ra} ({so} tệp, {ra.stat().st_size / 1e6:.2f} MB, từ {a.ref})")


if __name__ == "__main__":
    main()
