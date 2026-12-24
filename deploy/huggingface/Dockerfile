# Hugging Face Space: one container with the app, the language model and the restore/backup supervisor.
# The Space's own disk is wiped at every restart; a private Storage Bucket is mounted at /data (see start.py).
FROM node:24-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 npm ci --no-fund --no-audit
COPY frontend/ ./
RUN npm run build

# fetch the model at build time, so that a restart does not download it; leave out the graphics card libraries
FROM ollama/ollama AS model
ENV OLLAMA_MODELS=/models
RUN (ollama serve & ) && until ollama list >/dev/null 2>&1; do sleep 1; done && ollama pull qwen2.5:1.5b \
 && rm -rf /usr/lib/ollama/cuda* /usr/lib/ollama/mlx* /usr/lib/ollama/vulkan* /usr/lib/ollama/rocm*

FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 libgomp1 libstdc++6 curl && rm -rf /var/lib/apt/lists/*
RUN useradd -m -u 1000 user
WORKDIR /srv
COPY backend/requirements.txt backend/
RUN pip install --no-cache-dir -r backend/requirements.txt \
 && pip uninstall -y opencv-python opencv-python-headless \
 && pip install --no-cache-dir "$(grep '^opencv-python-headless' backend/requirements.txt)"
COPY --from=model /usr/bin/ollama /usr/bin/ollama
COPY --from=model /usr/lib/ollama /usr/lib/ollama
COPY --from=model --chown=1000 /models /models
COPY backend/ backend/
COPY deploy/huggingface/start.py start.py
COPY --from=web /web/dist frontend/dist
RUN mkdir -p data dataset && chown -R 1000 data dataset
USER user
ENV PYTHONUNBUFFERED=1 OLLAMA_MODELS=/models OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NUM_PARALLEL=1 \
    STARR_ENV=production STARR_EVAL_ALLOW_PRIVATE_HOSTS=false STARR_DATA_DIR=/srv/data STARR_DATASET_DIR=/srv/dataset \
    STARR_POLICY_DIR=/srv/dataset/policies STARR_DATABASE_URL=sqlite:////srv/data/starr.db
EXPOSE 8000
CMD ["python", "start.py"]
