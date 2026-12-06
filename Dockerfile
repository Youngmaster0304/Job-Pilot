# JobPilot API image. Python 3.11 pinned; non-root; ONNX models preloaded.
FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HF_HOME=/home/app/.cache/huggingface

WORKDIR /app

# Build deps for onnxruntime/tokenizers wheels are not needed on slim wheels,
# but curl is kept for container healthchecks.
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Preload the embedding model so cold starts do not download ~90 MB at request time.
RUN mkdir -p /home/app/.cache/huggingface \
    && python -c "from fastembed import TextEmbedding; TextEmbedding(model_name='BAAI/bge-small-en-v1.5')"

COPY app ./app
COPY sql ./sql
COPY config ./config
COPY eval ./eval

RUN useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app /home/app
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD curl -fsS http://localhost:8000/health || exit 1

CMD ["uvicorn", "app.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
