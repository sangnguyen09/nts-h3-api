"""ComfyUI giả cho kiểm thử: cùng đường gọi, cùng dạng trả lời, ra MP4 thật nhỏ. Từ khóa trong lời dẫn chọn tình huống:
SAP = tắt ngang · HETBONHO = lỗi bộ nhớ · CHAM = chạy tới khi bị hủy · SAICO = ra video sai cỡ · LATGUONG = góc máy khác chỉ lật gương clip gốc · TUCHOI = không nhận quy trình."""
import argparse
import asyncio
import json
import os
import pathlib
import subprocess
import sys
import uuid

import uvicorn
from fastapi import FastAPI, Request, WebSocket
from fastapi.responses import JSONResponse

p = argparse.ArgumentParser()
p.add_argument("--port", type=int)
p.add_argument("--output-directory", type=pathlib.Path)
p.add_argument("--input-directory", type=pathlib.Path)
a, _ = p.parse_known_args()
app, nghe, lich_su, huy, dang = FastAPI(), {}, {}, set(), set()


@app.get("/system_stats")
def stats():
    return {"system": {"argv": sys.argv}}


@app.websocket("/ws")
async def ws(w: WebSocket):
    await w.accept()
    nghe[w.query_params["clientId"]] = w
    try:
        while True:
            await w.receive_text()
    except Exception:
        pass


@app.post("/prompt")
async def prompt(r: Request):
    v = await r.json()
    g, ma = v["prompt"], v["prompt_id"]
    if str(uuid.UUID(ma)) != ma:
        return JSONResponse({"error": {"message": "prompt_id must be a valid UUID"}, "node_errors": {}}, 400)
    chu = g["dieu_kien"]["inputs"]["prompt"]
    if "TUCHOI" in chu:
        return JSONResponse({"error": {"message": "sai"}, "node_errors": {"1": {"class_type": "LoraLoaderModelOnly", "errors": [{"message": "Value not in list", "details": "lora_name"}]}}}, 400)
    (a.output_directory.parent / f"{ma}.json").write_text(json.dumps(g, ensure_ascii=False), encoding="utf-8")
    dang.add(ma)
    asyncio.create_task(lam(ma, g, chu))
    return {"prompt_id": ma}


async def lam(ma, g, chu):
    if "SAP" in chu:
        await asyncio.sleep(0.3)
        os._exit(1)
    hai_chang = g["lay_mau"]["class_type"] == "SelfLiftH3Sampler"
    for chang in range(2 if hai_chang else 1):
        for b in range(1, (6 if hai_chang else 8) + 1):
            if ma in nghe:
                await nghe[ma].send_text(json.dumps({"type": "progress_state", "data": {"prompt_id": ma, "nodes": {"lay_mau": {"value": b, "max": 6 if hai_chang else 8, "state": "running"}}}}))
            await asyncio.sleep(0.03)
    while "CHAM" in chu and ma not in huy:
        await asyncio.sleep(0.05)
    dang.discard(ma)
    if ma in huy:
        lich_su[ma] = {"status": {"status_str": "error", "messages": [["execution_interrupted", {}]]}, "outputs": {}}
        return
    if "HETBONHO" in chu:
        lich_su[ma] = {"status": {"status_str": "error", "messages": [["execution_error", {"exception_message": "Allocation on device 0 would exceed allowed memory. (out of memory)"}]]}, "outputs": {}}
        return
    d = g["dieu_kien"]["inputs"]
    khung = g.get("cat_hinh", {}).get("inputs", {}).get("length", d["length"])
    if "cat_goc" in g:
        khung = g["cat_goc"]["inputs"]["so_khung"]
    if g.get("giai_ma", {}).get("class_type") == "NtsH3GiaiMaNoi":
        khung = g["giai_ma"]["inputs"]["so_khung"]
    if "luu_latent" in g:
        lat = a.output_directory / (g["luu_latent"]["inputs"]["filename_prefix"] + "_00001.safetensors")
        lat.parent.mkdir(parents=True, exist_ok=True)
        lat.write_bytes(b"latent gia")
    ra = a.output_directory / (g["luu"]["inputs"]["filename_prefix"] + "_00001_.mp4")
    ra.parent.mkdir(parents=True, exist_ok=True)
    k = g.get("cat_goc", {}).get("inputs") or {"rong": d["width"], "cao": d["height"]}
    co = "320x240" if "SAICO" in chu else f"{k['rong']}x{k['cao']}"
    hinh = ["-i", str(a.input_directory / g["goc"]["inputs"]["file"])] if "LATGUONG" in chu else ["-f", "lavfi", "-i", f"color=gray:s={co}:r=24"]
    loc = ["-map", "0:v", "-vf", "hflip"] if "LATGUONG" in chu else []
    tieng = ["-f", "lavfi", "-i", f"sine=d={khung / 24}"] if "audio" in g["ghep"]["inputs"] else []
    subprocess.run(["ffmpeg", "-y", "-v", "error", *hinh, *tieng, *loc, *(["-map", "1:a"] if loc and tieng else []), "-frames:v", str(khung), "-preset", "ultrafast", str(ra)], check=True)
    lich_su[ma] = {"status": {"status_str": "success", "messages": []}, "outputs": {"luu": {"images": [{"filename": ra.name, "subfolder": "h3", "type": "output"}]}}}


@app.get("/history/{ma}")
def history(ma: str):
    return {ma: lich_su[ma]} if ma in lich_su else {}


@app.post("/interrupt")
async def interrupt(r: Request):
    if (ma := (await r.json())["prompt_id"]) in dang:
        huy.add(ma)
    return {}


@app.post("/queue")
@app.post("/free")
async def bo_qua():
    return {}


uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")
