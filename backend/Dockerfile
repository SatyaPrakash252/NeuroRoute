FROM python:3.11-slim

WORKDIR /app

# Install system curl and CA certificates for healthcheck and HTTPS model fetch
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates && rm -rf /var/lib/apt/lists/*

COPY backend/requirements-prod.txt /app/backend/requirements-prod.txt
RUN pip install --no-cache-dir -r /app/backend/requirements-prod.txt

ENV PYTHONPATH=/app
ENV NEUROROUTE_MINILM_DIR=/app/minilm_q8
ENV NEUROROUTE_RUNTIME_MODE=int8_onnx_v2
ENV MALLOC_ARENA_MAX=2
ENV OMP_NUM_THREADS=1
ENV OPENBLAS_NUM_THREADS=1
ENV MKL_NUM_THREADS=1
ENV NUMEXPR_NUM_THREADS=1
ENV ORT_INTRA_OP_NUM_THREADS=1
ENV TOKENIZERS_PARALLELISM=false

# Bake 23MB INT8 quantized all-MiniLM-L6-v2 ONNX model + tokenizer into image (~130MB total runtime RSS)
RUN mkdir -p /app/minilm_q8 \
    && curl -fsSL https://huggingface.co/Xenova/all-MiniLM-L6-v2/resolve/main/onnx/model_quantized.onnx -o /app/minilm_q8/model_quantized.onnx \
    && curl -fsSL https://huggingface.co/Xenova/all-MiniLM-L6-v2/resolve/main/tokenizer.json -o /app/minilm_q8/tokenizer.json

COPY backend /app/backend
COPY bench /app/bench

# Pre-verify INT8 embedder & 992-passage NumPy RAG index load cleanly at build time
RUN python -c "from backend.api.deps import AppState; from backend.core.embedder import QuantizedMiniLMEmbedder; s = AppState(); s._warmup_sync(); assert len(s.retriever._passages) == 992; assert isinstance(s.estimator._get_embedder(), QuantizedMiniLMEmbedder)"

EXPOSE 8000

CMD ["sh", "-c", "uvicorn backend.api.main:app --host 0.0.0.0 --port ${PORT:-8000} --timeout-keep-alive 30"]
