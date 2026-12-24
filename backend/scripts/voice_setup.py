"""One-time setup of local speech recognition (about 500 MB, including the model).

    py -3.12 scripts/voice_setup.py [model]

Creates backend/.local/voice/venv (ignored by Git), installs faster-whisper (MIT) into it and
downloads the chosen Whisper model (MIT) from Hugging Face. Never run by tests."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENV = ROOT / ".local" / "voice" / "venv"
MODELS = ROOT / ".local" / "voice" / "models"


def main() -> None:
    model = sys.argv[1] if len(sys.argv) > 1 else "small"
    if not VENV.exists():
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True)
    python = VENV / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    subprocess.run(
        [str(python), "-m", "pip", "install", "faster-whisper", "av<16"], check=True
    )
    MODELS.mkdir(parents=True, exist_ok=True)
    fetch = (
        "from faster_whisper import WhisperModel;"
        f"WhisperModel('{model}', device='cpu', compute_type='int8', download_root=r'{MODELS}')"
    )
    subprocess.run([str(python), "-c", fetch], check=True)
    print(f"Ready: model '{model}' in {MODELS}")


if __name__ == "__main__":
    main()
