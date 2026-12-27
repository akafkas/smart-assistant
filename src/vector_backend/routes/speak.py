from fastapi import APIRouter
from fastapi.responses import Response
from pydantic import BaseModel

from vector_backend.libs.db.models import NonBlankText
from vector_backend.voice.tts_gtts import synthesize

router = APIRouter()


class SpeakRequest(BaseModel):
    text: NonBlankText


@router.post("/api/speak")
async def speak(req: SpeakRequest):
    return Response(content=synthesize(req.text), media_type="audio/mpeg")
