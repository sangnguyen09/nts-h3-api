# syntax=docker/dockerfile:1.7
# Gói máy H3 cho máy thuê RunPod.
# Không chứa model (máy tự tải vào ổ chung khi bật), không chứa khóa. Mã nts-h3-api để nguyên mã nguồn (phát hành công khai, miễn phí).
# Dựng ở thư mục gốc dự án:  docker build -f cloud/Dockerfile -t nts-h3-api:<bản> .

ARG PY=3.12

# ---------- Chặng 1: lấy mã nguồn ComfyUI và YCNodes (git chỉ có ở chặng này, không vào gói) ----------
FROM python:${PY}-slim-bookworm AS lay
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
# ComfyUI (GPL-3.0) đúng bản đã thử. Giữ nguyên mã nguồn và tệp LICENSE trong gói.
ARG COMFY=82994d9cb928d3d88cbf1c0e02d87a715aca6398
RUN git clone --quiet --filter=blob:none https://github.com/comfyanonymous/ComfyUI.git /opt/ComfyUI \
 && git -C /opt/ComfyUI -c advice.detachedHead=false checkout --quiet $COMFY && rm -rf /opt/ComfyUI/.git
# Bộ nút PrefixStream (MIT): nối tiếp video bằng latent. Giữ LICENSE; bỏ ảnh minh họa, kiểm thử, quy trình mẫu.
ARG PREFIX=a14a063589a0fe906be7bd9d8720f9d4c485fe74
RUN git clone --quiet https://github.com/knoic/ComfyUI-MiniMaxH3-PrefixStream.git /opt/ComfyUI/custom_nodes/ComfyUI-MiniMaxH3-PrefixStream \
 && cd /opt/ComfyUI/custom_nodes/ComfyUI-MiniMaxH3-PrefixStream && git -c advice.detachedHead=false checkout --quiet $PREFIX \
 && rm -rf .git .github assets tests examples tools
# Bộ nút YCNodes (MIT), giữ LICENSE. Bộ nút SelfLift không ghi giấy phép nên KHÔNG đóng kèm: máy tự tải từ nguồn gốc khi bật (h3api/may_thue.py).
ARG YC=efbe83f69ffa97a251a575ce42edc7bf8005da0c
RUN git clone --quiet https://github.com/yichengup/ComfyUI-YCNodes-MiniMax-H3.git /opt/ComfyUI/custom_nodes/ComfyUI-YCNodes-MiniMax-H3 \
 && git -C /opt/ComfyUI/custom_nodes/ComfyUI-YCNodes-MiniMax-H3 -c advice.detachedHead=false checkout --quiet $YC \
 && rm -rf /opt/ComfyUI/custom_nodes/ComfyUI-YCNodes-MiniMax-H3/.git
# App chỉ gọi ComfyUI qua API, không mở giao diện web: bỏ gói giao diện, mẫu quy trình và tài liệu (khoảng 800 MB),
# đưa ComfyUI một thư mục giao diện trống (--front-end-root, trong H3_COMFY_CO bên dưới).
RUN grep -v -E '^comfyui-(frontend-package|workflow-templates|embedded-docs)' /opt/ComfyUI/requirements.txt > /opt/ComfyUI/requirements-may-thue.txt \
 && mkdir -p /opt/ComfyUI/giao-dien-trong && echo '<!doctype html><title>nts-h3-api</title>' > /opt/ComfyUI/giao-dien-trong/index.html

# ---------- Chặng 2: ffmpeg đóng sẵn một tệp (GPL, github.com/wader/static-ffmpeg) ----------
# Bản ffmpeg của Debian kéo theo thư viện đồ họa mesa, llvm: nặng 449 MB. Bản này 306 MB.
FROM mwader/static-ffmpeg:9.1-1@sha256:52d9dd0ea1d6521e6205634f27bb187860b1c5a4bb8f7f1279aded27184ae138 AS ffmpeg

# ---------- Chặng 3: gói chạy ----------
FROM python:${PY}-slim-bookworm
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
# curl: tải model và SelfLift. gcc: Triton (bộ tăng tốc chú ý) dịch nhân CUDA lúc chạy.
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates gcc libc6-dev \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ffmpeg /ffmpeg /ffprobe /usr/local/bin/

COPY cloud/rang-buoc.txt cloud/thu-vien-api.txt /tmp/
# PyTorch dựng cho CUDA 13.0: máy thuê phải có driver từ CUDA 13.0 (app xin minCudaVersion 13.0).
RUN pip install torch==2.14.1+cu130 torchvision==0.29.1+cu130 torchaudio==2.11.0+cu130 --index-url https://download.pytorch.org/whl/cu130

COPY --from=lay /opt/ComfyUI /opt/ComfyUI
RUN pip install -r /opt/ComfyUI/requirements-may-thue.txt -r /tmp/thu-vien-api.txt -c /tmp/rang-buoc.txt

COPY h3api /opt/nts-h3/h3api
COPY config /opt/nts-h3/config
COPY chay.py /opt/nts-h3/
COPY comfy-nut/nts-h3-noi /opt/ComfyUI/custom_nodes/nts-h3-noi
COPY cloud/BEN-THU-BA.md /opt/nts-h3/
# Giấy phép MiniMax H3 mục III.1 và III.4: gói phát cho người khác phải kèm bản giấy phép và tệp NOTICE.
COPY giay-phep/MiniMax-H3-LICENSE.txt giay-phep/NOTICE.txt /opt/nts-h3/GIAY-PHEP/

# Mặc định cho máy thuê. Khóa API (H3_KHOA) do app tạo mới cho từng máy và đưa vào lúc thuê.
ENV H3_DIA_CHI=0.0.0.0 H3_CONG=8600 H3_COMFY=/opt/ComfyUI H3_COMFY_PYTHON=/usr/local/bin/python \
    H3_DU_LIEU=/tmp/nts-h3 H3_MODELS=/mnt/h3/models H3_TAI_MODEL=1 H3_CHUA_CARD_GB=0.5 H3_TU_THOAT_PHUT=10 \
    H3_COMFY_CO=--front-end-root:/opt/ComfyUI/giao-dien-trong
WORKDIR /opt/nts-h3
EXPOSE 8600
# Nhãn đặt cuối để không làm mất bộ nhớ đệm của các lớp phía trên. source nối gói trên ghcr.io với kho mã nguồn.
LABEL org.opencontainers.image.source="https://github.com/sangnguyen09/nts-h3-api" \
      org.opencontainers.image.description="API tạo video MiniMax H3 tự chạy (ComfyUI) cho máy thuê RunPod" \
      org.opencontainers.image.licenses="GPL-3.0-only"
# API là tiến trình chính: tự thoát khi rảnh thì RunPod xóa máy (restarts NEVER + terminateOnExit).
ENTRYPOINT ["python", "chay.py"]
