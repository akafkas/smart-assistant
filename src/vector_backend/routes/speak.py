from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel

from vector_backend.libs.db.models import NonBlankText
from vector_backend.voice.tts_gtts import synthesize

router = APIRouter()


class SpeakRequest(BaseModel):
    """Request body with the text to read aloud."""

    text: NonBlankText


@router.post("/api/speak")
async def speak(req: SpeakRequest):
    """Return the text as spoken MP3 audio, in English or Greek."""
    return Response(content=synthesize(req.text), media_type="audio/mpeg")
