"""Tải model theo config/models.lock.json vào <thư mục models>, tải tiếp được khi đứt, kiểm sha256 từng tệp.

Dùng: python cai-dat/tai_model.py <thư mục models> [--nhom nen,tang-toc] [--co-san <thư mục models khác>]
  --nhom     chỉ tải các nhóm này (mặc định: nen, tang-toc, kieu-phim; nhóm «goc», «doc-chu-cu», «chi-tiet» (model PRISM 20,3 GB cho chế độ chi tiết cao) và «singularity» (Singularity V3, 21 GB) chỉ tải khi ghi rõ)
  --co-san   thư mục models đã có; tệp nằm sẵn ở đó, đúng cỡ, thì không tải lại
Mã thật ở h3api/tai_model.py.
"""
import argparse
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from h3api.tai_model import LoiTai, doc_khoa, tai  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("models", type=pathlib.Path)
    p.add_argument("--nhom", default="nen,tang-toc,kieu-phim")
    p.add_argument("--co-san", type=pathlib.Path)
    a = p.parse_args()
    nhom = set(a.nhom.split(","))
    for muc in doc_khoa():
        if muc["nhom"] not in nhom:
            continue
        noi = [a.models / muc["thu_muc"] / muc["ten"]] + ([a.co_san / muc["thu_muc"] / muc["ten"]] if a.co_san else [])
        if any(t.is_file() and t.stat().st_size == muc["co"] for t in noi):
            print(f"có sẵn   {muc['ten']}")
            continue
        noi[0].parent.mkdir(parents=True, exist_ok=True)
        dau = time.time()
        try:
            tai(muc, noi[0])
        except LoiTai as e:
            raise SystemExit(f"HỎNG: {e}") from None
        print(f"đã tải   {muc['ten']}  {muc['co'] / 1e9:.2f} GB  {time.time() - dau:.0f} giây")
    print("XONG")


if __name__ == "__main__":
    main()
