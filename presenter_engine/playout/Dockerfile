FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv/234-playout
RUN pip install --no-cache-dir "fastapi==0.135.1" "uvicorn[standard]>=0.35,<1" "pydantic>=2.10,<3"
COPY service.py ./service.py

EXPOSE 8125
CMD ["uvicorn","service:app","--host","0.0.0.0","--port","8125"]
