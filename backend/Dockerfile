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
ENV TOKENIZERS_PARALLELISM=false

# Bake MiniLM ONNX embedding weights into the image to eliminate cold-start downloads
RUN python -c "from fastembed import TextEmbedding; TextEmbedding(model_name='sentence-transformers/all-MiniLM-L6-v2', threads=1)"

COPY backend /app/backend
COPY bench /app/bench

# Pre-verify 992-passage FAISS index load using baked rag_vectors.npy (~3s at build, zero runtime OOM)
RUN python -c "from backend.api.deps import AppState; s = AppState(); s._warmup_sync(); assert len(s.retriever._passages) == 992"

EXPOSE 8000

CMD ["sh", "-c", "uvicorn backend.api.main:app --host 0.0.0.0 --port ${PORT:-8000} --timeout-keep-alive 30"]
