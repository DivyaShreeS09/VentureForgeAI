"""Local speech recognition: a recording in, an editable transcript out."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.api.deps import current_user, read_limited
from app.core.config import settings
from app.database.session import get_db
from app.models.user import User
from app.services import rate_limit, voice

router = APIRouter(prefix="/voice", tags=["voice"])


@router.get("/status")
def voice_status(user: User = Depends(current_user)) -> dict:
    return voice.status()


@router.post("/transcribe")
async def transcribe(
    request: Request,
    language: str = "auto",
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> dict:
    """The request body is the raw recording (webm, ogg or wav)."""
    rate_limit.enforce(db, "voice", f"user:{user.id}")
    audio = await read_limited(request, settings.voice_max_bytes, "Recording too long.")
    if len(audio) < 1000:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "The recording is empty."
        )
    try:
        return await voice.transcribe(audio, language)
    except ValueError as error:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(error)) from error
    except voice.VoiceUnavailable as error:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(error)) from error
