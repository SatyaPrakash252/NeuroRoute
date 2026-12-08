"""NeuroRoute — Lightweight MiniLM embedder for low-RAM production containers.

Prefers an INT8-quantized all-MiniLM-L6-v2 ONNX session (~23 MB model file,
single-threaded, CPU memory arena disabled) when baked into NEUROROUTE_MINILM_DIR,
and falls back cleanly to FastEmbed when running locally in dev/test environments.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

_DEFAULT_QUANTIZED_DIR = Path("/app/minilm_q8")


class QuantizedMiniLMEmbedder:
    """Pure ONNXRuntime + tokenizers MiniLM embedder (~130 MB total process RSS)."""

    def __init__(self, model_dir: Path) -> None:
        import onnxruntime as ort
        from tokenizers import Tokenizer

        model_path = model_dir / "model_quantized.onnx"
        tok_path = model_dir / "tokenizer.json"
        if not model_path.exists() or not tok_path.exists():
            raise FileNotFoundError(f"Quantized MiniLM assets missing in {model_dir}")

        self._tokenizer = Tokenizer.from_file(str(tok_path))
        self._tokenizer.enable_truncation(max_length=512)
        self._tokenizer.enable_padding()

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        opts.inter_op_num_threads = 1
        opts.enable_cpu_mem_arena = False
        opts.enable_mem_pattern = False
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC

        self._session = ort.InferenceSession(
            str(model_path),
            providers=["CPUExecutionProvider"],
            sess_options=opts,
        )

    def embed(self, texts: Iterable[str], batch_size: int = 1) -> Iterator[np.ndarray]:
        """Yield L2-normalized 384-dim float32 embeddings one text at a time to cap peak RAM."""
        del batch_size  # Encode strictly 1 item at a time so attention tensors never spike RAM
        for text in texts:
            enc = self._tokenizer.encode(text)
            input_ids = np.array([enc.ids], dtype=np.int64)
            attention_mask = np.array([enc.attention_mask], dtype=np.int64)
            token_type_ids = np.array([enc.type_ids], dtype=np.int64)
            out = self._session.run(
                ["last_hidden_state"],
                {
                    "input_ids": input_ids,
                    "attention_mask": attention_mask,
                    "token_type_ids": token_type_ids,
                },
            )[0]
            mask = attention_mask[..., None].astype(np.float32)
            pooled = (out * mask).sum(axis=1) / np.clip(mask.sum(axis=1), 1e-9, None)
            norms = np.clip(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-9, None)
            normed: np.ndarray = (pooled / norms).astype(np.float32)
            yield normed[0]


def load_text_embedder(model_name: str = "sentence-transformers/all-MiniLM-L6-v2") -> Any:
    """Load QuantizedMiniLMEmbedder if available on disk, else low-RAM FastEmbed."""
    env_dir = os.environ.get("NEUROROUTE_MINILM_DIR", "").strip()
    candidate_dirs = ([Path(env_dir)] if env_dir else []) + [_DEFAULT_QUANTIZED_DIR]
    for model_dir in candidate_dirs:
        if (model_dir / "model_quantized.onnx").exists() and (
            model_dir / "tokenizer.json"
        ).exists():
            try:
                return QuantizedMiniLMEmbedder(model_dir)
            except Exception as exc:
                logger.warning("Failed loading quantized MiniLM from %s: %s", model_dir, exc)

    try:
        from fastembed import TextEmbedding

        try:
            return TextEmbedding(
                model_name=model_name,
                threads=1,
                enable_cpu_mem_arena=False,
            )
        except TypeError:
            try:
                return TextEmbedding(model_name=model_name, threads=1)
            except TypeError:
                return TextEmbedding(model_name=model_name)
    except Exception as exc:
        logger.warning("Text embedder unavailable; falling back to lightweight features: %s", exc)
        return None
