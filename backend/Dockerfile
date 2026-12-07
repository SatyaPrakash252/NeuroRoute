FROM python:3.11-slim

WORKDIR /app

# Install system curl for healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

ENV PYTHONPATH=/app
ENV FASTEMBED_CACHE_PATH=/app/fastembed_cache
ENV MALLOC_ARENA_MAX=2
ENV OMP_NUM_THREADS=1
ENV OPENBLAS_NUM_THREADS=1
ENV ORT_INTRA_OP_NUM_THREADS=1

# Bake MiniLM ONNX embedding weights into the image to eliminate cold-start downloads
RUN python -c "from fastembed import TextEmbedding; TextEmbedding(model_name='sentence-transformers/all-MiniLM-L6-v2', threads=1)"

COPY backend /app/backend
COPY bench /app/bench

# Precompute 1.5MB normalized RAG passage vectors at build time so 512MB runtime stays OOM-free
RUN python -c "from backend.api.deps import AppState; s = AppState(); s._warmup_sync()"

EXPOSE 8000

CMD ["sh", "-c", "uvicorn backend.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
