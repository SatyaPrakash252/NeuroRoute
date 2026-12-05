"""NeuroRoute — Multimodal upload endpoint (image OCR & audio STT)."""

from __future__ import annotations

import logging
import re
import secrets
import tempfile
from pathlib import Path
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, File, HTTPException, UploadFile

from backend.core.config import get_settings
from backend.core.pii import get_pii_shield, redact_for_log

router = APIRouter()
logger = logging.getLogger(__name__)

_MIME_TO_EXT: dict[str, str] = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "audio/wav": ".wav",
    "audio/mpeg": ".mp3",
    "audio/mp3": ".mp3",
    "audio/webm": ".webm",
    "audio/ogg": ".ogg",
}
ALLOWED_IMAGE_TYPES = {"image/png", "image/jpeg", "image/webp"}
ALLOWED_AUDIO_TYPES = {"audio/wav", "audio/mpeg", "audio/mp3", "audio/webm", "audio/ogg"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
_UPLOAD_SANDBOX_DIR = Path(tempfile.gettempdir()) / "neuroroute_uploads"


def _sanitize_filename(raw_name: str | None) -> str:
    base = Path(raw_name or "upload").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)[:100]
    return cleaned or "upload"


def _matches_magic_bytes(content_type: str, raw: bytes) -> bool:
    """Verify file magic bytes match the declared media type."""
    if content_type == "image/png":
        return raw.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/jpeg":
        return raw.startswith(b"\xff\xd8\xff")
    if content_type == "image/webp":
        return len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP"
    if content_type == "audio/wav":
        return len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WAVE"
    if content_type in ("audio/mpeg", "audio/mp3"):
        return raw.startswith(b"ID3") or (
            len(raw) >= 2 and raw[0] == 0xFF and (raw[1] & 0xE0) == 0xE0
        )
    if content_type == "audio/ogg":
        return raw.startswith(b"OggS")
    if content_type == "audio/webm":
        return raw.startswith(b"\x1a\x45\xdf\xa3")
    return False


async def _transcribe_audio(tmp_path: Path, filename: str, content_type: str) -> str:
    """Transcribe short audio via Groq Whisper Large V3 with graceful fallback."""
    settings = get_settings()
    if not settings.groq_api_key:
        return "[Audio uploaded; set GROQ_API_KEY to enable Whisper Large V3 transcription]"

    url = "https://api.groq.com/openai/v1/audio/transcriptions"
    headers = {"Authorization": f"Bearer {settings.groq_api_key}"}
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            with open(tmp_path, "rb") as audio_file:
                resp = await client.post(
                    url,
                    headers=headers,
                    files={"file": (filename, audio_file, content_type)},
                    data={"model": "whisper-large-v3"},
                )
        if resp.status_code != 200:
            return f"[STT failed ({resp.status_code}); pass transcript manually]"
        text = str(resp.json().get("text", "")).strip()
        return text or "[Empty audio transcript]"
    except Exception as exc:
        logger.warning("STT upstream error (%s): %s", type(exc).__name__, redact_for_log(str(exc)))
        return "[STT service unavailable; pass transcript manually]"


@router.post("/api/upload")
async def upload_media(file: Annotated[UploadFile, File(...)]) -> dict[str, Any]:
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    if content_type not in _MIME_TO_EXT:
        raise HTTPException(
            status_code=415,
            detail="Unsupported media type. Allowed: PNG, JPEG, WEBP, WAV, MP3, WEBM, OGG.",
        )

    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds 5 MB limit")

    if not _matches_magic_bytes(content_type, raw):
        raise HTTPException(
            status_code=415,
            detail=f"File signature does not match declared content type: {content_type}",
        )

    modality = "image" if content_type in ALLOWED_IMAGE_TYPES else "audio"
    extracted_text = ""

    safe_name = _sanitize_filename(file.filename)
    # Derive disk suffix exclusively from validated MIME allow-list, never from client filename
    ext = _MIME_TO_EXT[content_type]
    _UPLOAD_SANDBOX_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = _UPLOAD_SANDBOX_DIR / f"{secrets.token_hex(16)}{ext}"
    tmp_path.write_bytes(raw)

    try:
        if modality == "image":
            try:
                from rapidocr_onnxruntime import RapidOCR

                ocr = RapidOCR()
                result, _ = ocr(str(tmp_path))
                if result:
                    extracted_text = "\n".join(line[1] for line in result)
            except Exception as exc:
                logger.warning("OCR error (%s): %s", type(exc).__name__, redact_for_log(str(exc)))
                extracted_text = "[OCR engine unavailable; pass query text directly]"
        else:
            extracted_text = await _transcribe_audio(tmp_path, safe_name, content_type)
    finally:
        tmp_path.unlink(missing_ok=True)

    safe_extracted = get_pii_shield().redact(extracted_text).redacted_text if extracted_text else ""

    return {
        "filename": safe_name,
        "modality": modality,
        "size_bytes": len(raw),
        "extracted_text": safe_extracted,
    }
