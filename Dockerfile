FROM node:24-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 libgomp1 curl && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY backend/requirements.txt backend/
# the OCR package pulls in desktop OpenCV, which needs X11 libraries; keep only the headless build
RUN pip install --no-cache-dir -r backend/requirements.txt \
 && pip uninstall -y opencv-python opencv-python-headless \
 && pip install --no-cache-dir "$(grep '^opencv-python-headless' backend/requirements.txt)"
COPY backend/ backend/
COPY scripts/import_dataset.py scripts/
COPY --from=web /web/dist frontend/dist
RUN useradd -r -u 10001 starr && mkdir -p data dataset && chown starr data
USER starr
WORKDIR /srv/backend
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s CMD curl -fsS http://127.0.0.1:8000/api/health || exit 1
# One process: the queue workers run inside it. Scale with STARR_WORKER_THREADS or more containers on PostgreSQL.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
