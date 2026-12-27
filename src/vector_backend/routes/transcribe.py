import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import APIRouter, File, UploadFile
from fastapi.responses import JSONResponse

from vector_backend.libs.logging.logger import logger
from vector_backend.voice.stt_whispercpp import transcribe

router = APIRouter()

MIN_AUDIO_BYTES = 100


def failure(status_code: int, error: str, detail: str) -> JSONResponse:
    """Helper: build an error response with a short code and a readable detail."""
    return JSONResponse(status_code=status_code, content={"error": error, "detail": detail})


@router.post("/api/transcribe")
async def transcribe_audio(audio: UploadFile = File(...)):
    """Turn a voice recording into text with Whisper.

    Returns:
        {"transcript": text}, or an error: 422 for audio that is too short or
        unreadable, and 500 if the transcription fails.
    """
    content = await audio.read()
    logger.info("audio_received", content_type=audio.content_type, size=len(content))
    if len(content) < MIN_AUDIO_BYTES:
        return failure(422, "empty_file", "Uploaded file is empty or too small")

    # The recording is deleted when the block ends, whatever happens in it.
    with TemporaryDirectory(prefix="stt_") as folder:
        input_path, wav_path = Path(folder, "input"), Path(folder, "output.wav")
        input_path.write_bytes(content)
        try:
            # Whisper needs 16 kHz mono WAV
            process = subprocess.run(
                ["ffmpeg", "-y", "-v", "warning", "-i", str(input_path),
                 "-ac", "1", "-ar", "16000", str(wav_path)],
                capture_output=True, text=True)
            if process.returncode != 0:
                logger.error("ffmpeg_failed", code=process.returncode, error=process.stderr[-500:])
                return failure(422, "ffmpeg_failed", "The recording could not be converted")

            text = transcribe(str(wav_path))
        except Exception as e:
            logger.error("transcription_failed", error=str(e))
            return failure(500, "transcription_failed", "The recording could not be transcribed")

    logger.info("transcription_complete", characters=len(text))
    return {"transcript": text}
