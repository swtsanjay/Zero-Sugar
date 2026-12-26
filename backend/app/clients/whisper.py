import os
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile

BACKEND_DIR = Path(__file__).resolve().parents[2]


class WhisperUnavailable(Exception):
    pass


class TranscriptionError(Exception):
    pass


def whisper_model_path(language: str) -> Path:
    configured = os.getenv("WHISPER_HINDI_MODEL_PATH") if language == "hi" else None
    configured = configured or os.getenv("WHISPER_MODEL_PATH")
    if configured:
        return BACKEND_DIR / Path(configured).expanduser()

    models = BACKEND_DIR / ".voice-models"
    turbo = models / "ggml-large-v3-turbo-q5_0.bin"
    if turbo.is_file():
        return turbo
    small = models / "ggml-small-q5_1.bin"
    if small.is_file():
        return small
    return models / "ggml-base.bin"


def transcribe_audio(audio: bytes, audio_format: str, language: str = "auto") -> str:
    whisper = shutil.which(os.getenv("WHISPER_BIN", "whisper-cli"))
    ffmpeg = shutil.which("ffmpeg")
    model = whisper_model_path(language)
    if not whisper or not ffmpeg or not model.is_file():
        raise WhisperUnavailable("Local transcription requires whisper-cli, FFmpeg, and a Whisper model.")

    with TemporaryDirectory(prefix="zero-sugar-voice-") as directory:
        wav = Path(directory) / "speech.wav"
        output = Path(directory) / "transcript"
        try:
            with TemporaryFile() as recording:
                recording.write(audio)
                recording.seek(0)
                subprocess.run(
                    [ffmpeg, "-nostdin", "-v", "error", "-protocol_whitelist", "fd",
                     "-f", audio_format, "-i", "fd:", "-t", "30", "-vn", "-ac", "1",
                     "-ar", "16000", "-c:a", "pcm_s16le", str(wav)],
                    stdin=recording, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    check=True, timeout=15,
                )
        except subprocess.CalledProcessError as error:
            raise TranscriptionError("This recording could not be decoded. Try recording again.") from error

        command = [whisper, "-m", str(model), "-f", str(wav), "-l", language, "-otxt", "-of", str(output)]
        if language == "hi":
            command.extend(["--prompt", "हिंदी में लिखें।"])
        try:
            subprocess.run(
                command,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True, timeout=60,
            )
            return output.with_suffix(".txt").read_text(encoding="utf-8").strip()
        except (OSError, subprocess.CalledProcessError) as error:
            raise TranscriptionError("Whisper could not transcribe this recording.") from error
