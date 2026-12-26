"""Các đường gọi HTTP. Mọi đường trừ /v1/health đều đòi khóa «Authorization: Bearer …»."""
from __future__ import annotations

import hashlib
import hmac
import os
import pathlib
import subprocess
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ValidationError
from starlette.exceptions import HTTPException

from . import __version__
from .bo_chay import BoChay
from .cau_hinh import CauHinh
from .comfy import MayComfy
from .dat_viec import CHONG, DO_PHAN_GIAI, GIOI_HAN, KHUNG_TOI_DA, TI_LE, KhoModel, YeuCau, lap_viec
from .loi import Loi
from .media import KHONG_CUA_SO, TRAN, CongCu, nhan_dang
from .so_viec import SoViec
from .tai_model import TaiModel, can_cho_api


JSON_TOI_DA = 512 * 1024


class Tat(BaseModel):
    force: bool = False


def loi_json(ma: str, cau: str, http: int, them: dict | None = None) -> JSONResponse:
    return JSONResponse({"error": {"code": ma, "message": cau}}, http, them)


def _card() -> dict | None:
    try:
        ra = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10, creationflags=KHONG_CUA_SO).stdout
        ten, mb = ra.strip().splitlines()[0].rsplit(",", 1)
        return {"name": ten.strip(), "memory_gb": round(int(mb) / 1024)}
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return None


class GacCong:
    """Chặn TRƯỚC khi đọc nội dung gửi lên: người không có khóa không bắt máy chủ nhận được byte nào."""

    def __init__(self, app, khoa: str):
        self.app, self.khoa = app, khoa.encode()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"] == "/v1/health":
            return await self.app(scope, receive, send)
        dau = dict(scope["headers"])
        kieu, _, khoa = dau.get(b"authorization", b"").partition(b" ")
        if kieu.lower() != b"bearer" or not hmac.compare_digest(khoa.strip(), self.khoa):
            return await loi_json("UNAUTHORIZED", "Sai hoặc thiếu khóa API.", 401)(scope, receive, send)
        # Chỉ đường gửi tệp được nhận nội dung lớn; các đường khác là JSON ngắn.
        if scope["method"] in ("POST", "PUT", "PATCH") and scope["path"] != "/v1/files":
            co = dau.get(b"content-length", b"")
            if not co.isdigit() or int(co) > JSON_TOI_DA:
                return await loi_json("REQUEST_TOO_LARGE", "Yêu cầu quá lớn hoặc không ghi độ dài.", 413)(scope, receive, send)
        await self.app(scope, receive, send)


def tao_app(ch: CauHinh, may: MayComfy | None = None, tat=lambda: None) -> FastAPI:
    """`tat`: việc phải làm để dừng cả máy chủ, do nơi chạy máy chủ đưa vào."""
    ch.kiem()
    card = _card()
    so, cong_cu, kho = SoViec(ch.du_lieu / "viec.db"), CongCu(ch.ffmpeg), KhoModel(ch, card and card["memory_gb"])
    may = may or MayComfy(ch)
    may.vao.mkdir(parents=True, exist_ok=True)
    # Máy thuê không tự tải Singularity V3: thêm 21 GB cho một chế độ ít người dùng thì ai thuê cũng phải trả tiền chờ.
    thieu = [m for m in can_cho_api(kho.che_do, kho.kieu, kho.khoa, bo={"singularity"}) if not kho.co(m["ten"])] if ch.tai_model else []
    tai_ngam = TaiModel(ch, thieu) if thieu else None
    chay = BoChay(ch, so, may, cong_cu, tai_ngam, tat)

    @asynccontextmanager
    async def vong_doi(_):
        so.don_dang_do()
        if tai_ngam:
            tai_ngam.start()
        chay.start()
        yield
        await run_in_threadpool(chay.nghi)
        so.dong()

    app = FastAPI(title="nts-h3-api", version=__version__, lifespan=vong_doi, docs_url=None, redoc_url=None, openapi_url=None)

    app.add_exception_handler(Loi, lambda _, e: loi_json(e.ma, e.cau, e.http))
    app.add_exception_handler(HTTPException, lambda _, e: loi_json("NOT_FOUND" if e.status_code == 404 else "HTTP_ERROR", "Không có đường gọi này." if e.status_code == 404 else str(e.detail), e.status_code, e.headers))

    @app.exception_handler(RequestValidationError)
    async def sai_yeu_cau(_, e: RequestValidationError):
        # Không chép giá trị người dùng gửi vào câu lỗi.
        return loi_json("INVALID_REQUEST", "Yêu cầu sai: " + "; ".join(f"{'.'.join(str(x) for x in d['loc'][1:]) or 'nội dung'}: {d['msg']}" for d in e.errors()[:5]), 422)

    app.add_middleware(GacCong, khoa=ch.khoa)

    def lay(ma: str) -> dict:
        if not (v := so.lay(ma)):
            raise Loi("JOB_NOT_FOUND", "Không có việc này, hoặc đã bị xóa vì quá hạn giữ.", 404)
        return v

    def hien(v: dict, request: Request) -> dict:
        y, kq, w = v["yeu_cau"], v["ket_qua"], v["yeu_cau"]["viec"]
        tt, pt, con, gd = v["trang_thai"], 0, None, None
        if tt == "running":
            td = chay.tien_do
            pt, gd = (td.get("phan_tram", 0), td.get("giai_doan")) if td.get("id") == v["id"] else (0, None)
            da, thuong = time.time() - v["chay_luc"], so.giay_thuong(y["dau_van"])
            con = max(1, round(thuong - da)) if thuong and thuong > da else round(da * (100 - pt) / pt) if pt >= 20 else None
        goc = ch.dia_chi_cong_khai.rstrip("/") or str(request.base_url).rstrip("/")
        return {
            "id": v["id"], "status": tt, "progress": 100 if tt == "succeeded" else pt, "stage": gd, "eta_seconds": con,
            "queue_position": so.hang(v["id"]) if tt == "queued" else None,
            "outputs": [f"{goc}/v1/videos/{v['id']}/content"] if tt == "succeeded" else [],
            "error": v["loi"], "warnings": y["nhac"] + (kq or {}).get("canh_bao", []),
            "operation": w["che_do"], "quality": y["noi_dung"]["quality"], "style": y["noi_dung"]["style"], "seed": w["hat"], "seconds": round(w["khung"] / 24, 3) if w.get("goc") else y["noi_dung"]["seconds"],
            "width": w["rong"], "height": w["cao"], "fps": 24, "loras": [{"name": t, "strength": s} for t, s in y["loras"]], "file_bytes": kq and kq["byte"],
            "continue_from": y["noi_dung"].get("continue_from"), "overlap_frames": (w.get("noi") or {}).get("chong"),
            "continuable": bool(kq and kq.get("noi_duoc")),
            "created_at": round(v["tao_luc"], 3), "started_at": v["chay_luc"], "finished_at": v["xong_luc"],
            "machine_seconds": round(v["xong_luc"] - v["chay_luc"], 1) if v["xong_luc"] and v["chay_luc"] else None,
        }

    @app.get("/v1/health")
    def song():
        """`ready`: đã đặt video được (tệp model đã có trên ổ). `warm`: ComfyUI đã nạp model vào card, video kế khỏi chờ nạp.
        `job`: giai đoạn, phần trăm, số giây của video đang làm. Máy thuê còn báo đang tải model, còn bao lâu tự tắt, ở vùng nào."""
        con = chay.con_ranh()
        return {"ok": True, "name": "nts-h3-api", "version": __version__, "engine_running": may.song(), "busy": so.hang() > 0,
                "warm": may.song() and may.da_nap, "job": chay.dang_chay(),
                "ready": not tai_ngam or (tai_ngam.xong.is_set() and not tai_ngam.loi), "models": tai_ngam and tai_ngam.trang_thai(),
                "idle_exit_seconds": None if con is None else round(con), "region": os.environ.get("RUNPOD_DC_ID")}

    @app.get("/v1/capabilities")
    def kha_nang():
        return {
            "name": "nts-h3-api", "version": __version__, "model": "MiniMax H3", "gpu": card, "decoders": {q: kho.che_do["tep"][f"vae_hinh_{q}"] for q in ("dep", "nhanh")},
            "modes": {q: {op: {"ready": not (t := kho.thieu(q, op)), "missing": t} for op in ("t2v", "i2v", "r2v", "r2v_khoi", "angle", "angle_text") if kho.nhan(q, op)} for q in kho.che_do["che_do"]},
            "styles": {k: v["ten"] for k, v in kho.kieu.items()}, "loras": [t for t, v in kho.khoa.items() if v["nhom"] == "kieu-phim" and kho.co(t)],
            "aspect_ratios": list(TI_LE), "resolutions": list(DO_PHAN_GIAI), "limits": {**GIOI_HAN, "file_bytes": TRAN}, "queue": so.hang(),
            "continuation": {"ready": all((ch.comfy / "custom_nodes" / n).is_dir() for n in ("ComfyUI-MiniMaxH3-PrefixStream", "nts-h3-noi")),
                             "overlap_frames": list(CHONG), "max_frames": KHUNG_TOI_DA},
            "new_angle": {"ready": (ch.comfy / "custom_nodes" / "nts-h3-noi" / "goc_may.py").is_file(), "max_frames": KHUNG_TOI_DA},
        }

    @app.post("/v1/files", status_code=201)
    async def gui_tep(request: Request):
        """Thân yêu cầu là chính nội dung tệp. Cùng nội dung thì trả cùng mã."""
        tam, bam, co, dau = may.vao / f"{uuid.uuid4().hex}.dang-gui", hashlib.sha256(), 0, b""
        try:
            with tam.open("wb") as f:
                async for khuc in request.stream():
                    co += len(khuc)
                    if co > max(TRAN.values()):
                        raise Loi("FILE_TOO_LARGE", f"Tệp quá lớn, tối đa {max(TRAN.values()) // 1048576} MB.", 413)
                    if len(dau) < 16:
                        dau += khuc[:16]
                    bam.update(khuc)
                    f.write(khuc)
            return await run_in_threadpool(nhan_tep, tam, bam.hexdigest(), co, dau)
        finally:
            tam.unlink(missing_ok=True)

    def nhan_tep(tam: pathlib.Path, bam: str, co: int, dau: bytes) -> dict:
        if not (loai := nhan_dang(dau)):
            raise Loi("FILE_UNSUPPORTED", "Chỉ nhận ảnh PNG, JPEG, WebP; video MP4, MOV; tiếng WAV, MP3, M4A, FLAC.", 415)
        duoi, kieu = loai
        if co > TRAN[kieu]:
            raise Loi("FILE_TOO_LARGE", f"Tệp {duoi} tối đa {TRAN[kieu] // 1048576} MB.", 413)
        do = cong_cu.do(tam)
        if (kieu != "audio" and not (do.rong and do.cao)) or (kieu == "audio" and not do.co_tieng):
            raise Loi("MEDIA_UNREADABLE", "Không đọc được tệp, tệp có thể bị hỏng.")
        if do.rong * do.cao > 50_000_000:
            raise Loi("FILE_TOO_LARGE", "Ảnh quá 50 triệu điểm ảnh.", 413)
        if kieu == "video" and not 2 <= do.giay <= GIOI_HAN["video_seconds"] + 0.5:
            raise Loi("FILES_TOO_LONG", f"Video tham chiếu phải dài từ 2 đến {GIOI_HAN['video_seconds']} giây, tệp này dài {do.giay:.1f} giây.")
        dich = may.vao / f"{bam[:32]}.{duoi}"
        tam.replace(dich)
        os.utime(dich)
        return {"id": dich.name, "type": kieu, "bytes": co, "sha256": bam, "width": do.rong or None, "height": do.cao or None, "seconds": round(do.giay, 3) if kieu != "image" else None}

    @app.post("/v1/videos", status_code=202)
    async def dat(request: Request):
        than = await request.body()
        try:
            y = YeuCau.model_validate_json(than)
        except ValidationError as e:
            raise RequestValidationError([{**d, "loc": ("body", *d["loc"])} for d in e.errors(include_url=False)]) from None
        return await run_in_threadpool(dat_dong_bo, y, request)

    def dat_dong_bo(y: YeuCau, request: Request):
        if tai_ngam and tai_ngam.loi:
            raise Loi("MODELS_DOWNLOAD_FAILED", f"Máy không tải được model: {tai_ngam.loi}. Tắt máy rồi bật lại để tải tiếp.", 503)
        if tai_ngam and not tai_ngam.xong.is_set():
            raise Loi("MODELS_DOWNLOADING", f"Máy đang tải model lần đầu, được {tai_ngam.phan_tram()}%. Chờ tải xong rồi đặt video.", 503)
        # Gửi trùng thì trả việc cũ ngay, kể cả khi tệp tham chiếu đã bị dọn.
        noi_dung = y.model_dump(exclude={"client_request_id"} | ({"camera"} if y.camera is None else set()))
        if y.client_request_id and (cu := so.theo_ma_khach(y.client_request_id, noi_dung)):
            return hien(cu, request)
        truoc = None
        if y.continue_from and (pv := so.lay(y.continue_from)):
            truoc = {"viec": pv["yeu_cau"]["viec"], "tep": str(chay.latent / f"{pv['id']}.safetensors"), "xong": pv["trang_thai"] == "succeeded"}
        phan = lap_viec(y, kho, cong_cu, may.vao, truoc)
        v, moi = so.them({"noi_dung": noi_dung, **phan}, y.client_request_id)
        if moi:
            chay.goi()
        return hien(v, request)

    @app.get("/v1/videos/{ma}")
    def xem(ma: str, request: Request):
        return hien(lay(ma), request)

    @app.get("/v1/videos/{ma}/content")
    def tai(ma: str):
        v = lay(ma)
        if v["trang_thai"] != "succeeded" or not (tep := chay.video / f"{v['id']}.mp4").is_file():
            raise Loi("NOT_READY", "Video chưa xong hoặc không còn trên máy chủ.", 409)
        return FileResponse(tep, media_type="video/mp4", filename=f"h3-{v['id'][:8]}.mp4")

    @app.post("/v1/shutdown", status_code=202)
    def dung_may(y: Tat, nen: BackgroundTasks):
        """Tắt API và ComfyUI. Việc đang chạy chỉ bị dừng khi `force`; việc đang chờ còn nguyên cho lần bật sau."""
        if (n := so.hang()) and not y.force:
            raise Loi("BUSY", f"Còn {n} video đang chạy hoặc đang chờ.", 409)
        nen.add_task(tat)
        return {"ok": True, "stopped_jobs": n}

    @app.delete("/v1/videos/{ma}")
    def huy(ma: str, request: Request):
        lay(ma)
        so.huy(ma)
        return hien(lay(ma), request)

    return app
