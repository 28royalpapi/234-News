FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv/234-ops-watchdog
RUN pip install --no-cache-dir "docker==7.1.0" "requests>=2.32,<3"
COPY service.py ./service.py
CMD ["python","service.py"]
