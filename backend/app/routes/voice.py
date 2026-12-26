import asyncio
import subprocess
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from app.clients.whisper import TranscriptionError, WhisperUnavailable, transcribe_audio
from app.dependencies.auth import verify_token

router = APIRouter(prefix="/voice", tags=["Voice"], dependencies=[Depends(verify_token)])
MAX_AUDIO_BYTES = 4 * 1024 * 1024
AUDIO_FORMATS = {"audio/webm": "matroska", "audio/ogg": "ogg", "audio/mp4": "mov", "audio/wav": "wav"}
transcription_slot = asyncio.Semaphore(1)


@router.post("/transcribe")
async def transcribe(request: Request, language: Literal["auto", "en", "hi"] = "auto"):
    mime_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    audio_format = AUDIO_FORMATS.get(mime_type)
    if audio_format is None:
        raise HTTPException(415, "Unsupported recording format.")

    audio = bytearray()
    async for chunk in request.stream():
        if len(audio) + len(chunk) > MAX_AUDIO_BYTES:
            raise HTTPException(413, "Recording is too large. Try a shorter one.")
        audio.extend(chunk)
    if not audio:
        raise HTTPException(400, "No audio was recorded.")

    if transcription_slot.locked():
        raise HTTPException(429, "Whisper is busy. Try again in a moment.")
    try:
        async with transcription_slot:
            text = await run_in_threadpool(transcribe_audio, bytes(audio), audio_format, language)
    except WhisperUnavailable as error:
        raise HTTPException(503, str(error)) from error
    except TranscriptionError as error:
        raise HTTPException(422, str(error)) from error
    except subprocess.TimeoutExpired as error:
        raise HTTPException(504, "Transcription timed out. Try a shorter recording.") from error

    return {"text": text}
