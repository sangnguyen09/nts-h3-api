"""python chay.py            chạy API (hoặc python -m h3api khi chạy từ mã nguồn)
python chay.py khoa       tạo khóa mới, ghi vào cau-hinh.json và in ra một lần
python chay.py cai ...    cài máy H3 trên máy khách (xem h3api/cai.py)"""
import logging
import sys

from .cau_hinh import TAI_CHO, doc, tao_khoa
from .may_thue import chuan_bi, doi_doc_chu, tren_may_thue


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    lenh = sys.argv[1:]
    if lenh == ["khoa"]:
        print(f"Khóa mới: {tao_khoa()}\nDán khóa này vào app. Khóa cũ hết dùng được sau khi bật lại API.")
        return
    if lenh[:1] == ["cai"]:
        # Nạp muộn: lúc cài chưa có thư viện nào ngoài thư viện chuẩn.
        from .cai import chay
        chay(lenh[1:])
        return
    if lenh:
        raise SystemExit(__doc__)
    import uvicorn

    from .app import tao_app
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # Mỗi giây hỏi ComfyUI một lần: ghi lại hết thì nhật ký phình mãi.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    ch = doc()
    if tren_may_thue():
        chuan_bi(ch)
    else:
        doi_doc_chu(ch)
    tai_cho = ch.dia_chi in TAI_CHO
    may_chu: uvicorn.Server
    app = tao_app(ch, tat=lambda: setattr(may_chu, "should_exit", True))
    may_chu = uvicorn.Server(uvicorn.Config(app, host=ch.dia_chi, port=ch.cong, log_level="info", access_log=False, server_header=False, forwarded_allow_ips="127.0.0.1" if tai_cho else "*"))
    may_chu.run()


if __name__ == "__main__":
    main()
