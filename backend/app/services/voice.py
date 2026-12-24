"""Local speech-to-text. Audio is written to a temporary file, transcribed by a worker in a
separate Python environment on this machine's CPU, and deleted. Nothing is sent anywhere.

One transcription runs at a time (CPU and memory are shared with the model server), and the
person always reviews and edits the text before anything is used."""

import asyncio
import json
import sys
import tempfile
from pathlib import Path

from app.core.config import settings

ROOT = Path(__file__).resolve().parents[2]
WORKER = ROOT / "scripts" / "stt_worker.py"
MODEL_DIR = ROOT / ".local" / "voice" / "models"
# What the person may pick. "auto" lets the model guess, which is unreliable on short or
# mixed-language speech; the romanised option asks for Latin letters (Hinglish, Tanglish).
LANGUAGES = {
    "auto": "Detect automatically",
    "en": "English",
    "hi": "Hindi (Devanagari)",
    "ta": "Tamil (Tamil script)",
    "en-romanised": "Hinglish or Tanglish (Latin letters)",
}
# The public server cannot run a speech model. There the page may use the visitor's browser.
BROWSER_LANGUAGES = {
    "en-IN": "English",
    "hi-IN": "Hindi (Devanagari)",
    "ta-IN": "Tamil (Tamil script)",
    "te-IN": "Telugu",
}
_gate = asyncio.Semaphore(1)


class VoiceUnavailable(Exception):
    pass


def python_path() -> Path:
    if settings.voice_python:
        return Path(settings.voice_python)
    scripts = "Scripts/python.exe" if sys.platform == "win32" else "bin/python"
    return ROOT / ".local" / "voice" / "venv" / scripts


def status() -> dict:
    if settings.ai_provider == "hosted":
        return {
            "available": False,
            "browser": True,
            "languages": BROWSER_LANGUAGES,
            "note": "Voice typing is not available in this browser. Please type your message.",
        }
    ready = python_path().exists() and any(MODEL_DIR.glob("models--*"))
    return {
        "available": ready,
        "browser": False,
        "model": settings.voice_model,
        "languages": LANGUAGES,
        "device": "cpu",
        "note": (
            "Speech is turned into text on this computer. Always check the text before "
            "using it: recognition is least reliable for Tamil, Hindi and mixed-language "
            "speech."
            if ready
            else "Local speech recognition is not set up. Run scripts/voice_setup.py once "
            "(about 500 MB download); typing works without it."
        ),
    }


async def transcribe(audio: bytes, language: str) -> dict:
    if language not in LANGUAGES:
        raise ValueError("Unknown language.")
    if not status()["available"]:
        raise VoiceUnavailable(status()["note"])
    try:
        await asyncio.wait_for(_gate.acquire(), 30)
    except TimeoutError as exc:
        raise VoiceUnavailable(
            "Another recording is being transcribed. Try again."
        ) from exc
    try:
        with tempfile.TemporaryDirectory(prefix="vf-voice-") as folder:
            clip = Path(folder) / "clip"
            clip.write_bytes(audio)
            process = await asyncio.create_subprocess_exec(
                str(python_path()),
                str(WORKER),
                str(clip),
                settings.voice_model,
                str(MODEL_DIR),
                language,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            try:
                out, _ = await asyncio.wait_for(
                    process.communicate(), settings.voice_timeout_seconds
                )
            except TimeoutError as exc:
                process.kill()
                raise VoiceUnavailable("Transcription took too long.") from exc
    finally:
        _gate.release()
    try:
        result = json.loads(out.decode("utf8").strip().splitlines()[-1])
    except (ValueError, IndexError) as exc:
        raise VoiceUnavailable("The recording could not be read.") from exc
    if "error" in result:
        raise VoiceUnavailable(result["error"])
    return result
