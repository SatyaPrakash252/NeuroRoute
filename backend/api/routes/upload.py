"""NeuroRoute — Multimodal upload endpoint (image OCR & audio STT)."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, File, HTTPException, UploadFile

router = APIRouter()

ALLOWED_IMAGE_TYPES = {"image/png", "image/jpeg", "image/webp"}
ALLOWED_AUDIO_TYPES = {"audio/wav", "audio/mpeg", "audio/mp3", "audio/webm", "audio/ogg"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB


@router.post("/api/upload")
async def upload_media(file: Annotated[UploadFile, File(...)]) -> dict[str, Any]:
    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_IMAGE_TYPES and content_type not in ALLOWED_AUDIO_TYPES:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported media type: {content_type}. Allowed: PNG, JPEG, WEBP, WAV, MP3, WEBM, OGG.",
        )

    raw = await file.read()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Uploaded file exceeds 5 MB limit")

    modality = "image" if content_type in ALLOWED_IMAGE_TYPES else "audio"
    extracted_text = ""

    suffix = Path(file.filename or "upload").suffix or (".png" if modality == "image" else ".wav")
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(raw)
        tmp_path = Path(tmp.name)

    try:
        if modality == "image":
            try:
                from rapidocr_onnxruntime import RapidOCR

                ocr = RapidOCR()
                result, _ = ocr(str(tmp_path))
                if result:
                    extracted_text = "\n".join(line[1] for line in result)
            except Exception as exc:
                extracted_text = f"[OCR unavailable: {exc}]"
        else:
            extracted_text = "[Audio uploaded; pass transcript or enable Groq Whisper]"
    finally:
        tmp_path.unlink(missing_ok=True)

    return {
        "filename": Path(file.filename or "upload").name,
        "modality": modality,
        "size_bytes": len(raw),
        "extracted_text": extracted_text,
    }
