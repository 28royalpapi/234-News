FROM pytorch/pytorch:2.8.0-cuda12.8-cudnn9-runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    GRADIO_ANALYTICS_ENABLED=False \
    BASICSR_EXT=False

RUN apt-get update && apt-get install -y --no-install-recommends \
    git curl wget ffmpeg perl libgl1 libglib2.0-0 libsm6 libxext6 \
    && rm -rf /var/lib/apt/lists/*

ARG SADTALKER_COMMIT=ede53c597821f74383b1e5d4d217b1a18d36197d
WORKDIR /opt/SadTalker
RUN git clone https://github.com/OpenTalker/SadTalker.git . \
    && git checkout \${SADTALKER_COMMIT}

RUN python -m pip install --no-cache-dir uv \
    && bash scripts/setup-py311.sh

ENV PATH="/opt/SadTalker/.venv-py311/bin:\${PATH}"
WORKDIR /srv/sadtalker-service
COPY service.py ./service.py
EXPOSE 8120
CMD ["uvicorn","service:app","--host","0.0.0.0","--port","8120"]
