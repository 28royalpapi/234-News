FROM pytorch/pytorch:2.4.1-cuda12.4-cudnn9-runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/root/.cache/huggingface

RUN apt-get update && apt-get install -y --no-install-recommends \
    git ffmpeg libsndfile1 libglib2.0-0 libsm6 libxext6 \
    && rm -rf /var/lib/apt/lists/*

ARG YARNGPT_COMMIT=8bb0eb27d307f4b5903149e24ecc1bd3caa4af2d
WORKDIR /opt/yarngpt
RUN git clone https://github.com/saheedniyi02/yarngpt.git . \
    && git checkout ${YARNGPT_COMMIT}

RUN python -m pip install --upgrade pip \
    && pip install --no-cache-dir \
       "transformers==4.47.1" \
       "outetts==0.2.3" \
       uroman inflect soundfile fastapi "uvicorn[standard]" \
       huggingface_hub numpy IPython

WORKDIR /srv/yarngpt-service
COPY service.py ./service.py
COPY pronunciation.py ./pronunciation.py
EXPOSE 8110
CMD ["uvicorn","service:app","--host","0.0.0.0","--port","8110"]
