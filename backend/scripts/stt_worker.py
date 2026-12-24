"""Speech-to-text worker. Runs only inside the isolated voice environment
(backend/.local/voice/venv), never in the application's own environment.

    stt_worker.py <audio file> <model> <model dir> <language|auto> [--download]

Prints one JSON object on stdout. Models are loaded from the local directory only, unless
--download is given (done once by `voice_setup`, never during normal use or tests)."""

import json
import sys
import time


def main() -> int:
    audio, model_name, model_dir, language = sys.argv[1:5]
    from faster_whisper import WhisperModel

    started = time.time()
    try:
        model = WhisperModel(
            model_name,
            device="cpu",
            compute_type="int8",
            download_root=model_dir,
            local_files_only="--download" not in sys.argv,
        )
    except Exception as error:  # a missing model is reported, not a crash
        print(json.dumps({"error": f"model unavailable: {type(error).__name__}"}))
        return 2
    loaded = time.time() - started
    prompt = None
    if language == "en-romanised":
        # Hinglish/Tanglish are spoken in Roman letters; ask for Latin script.
        language, prompt = (
            "en",
            "Hinglish and Tanglish: Main kal market jaa raha hoon, ok?",
        )
    segments, info = model.transcribe(
        audio,
        language=None if language == "auto" else language,
        beam_size=1,
        vad_filter=True,
        initial_prompt=prompt,
    )
    text = " ".join(s.text.strip() for s in segments).strip()
    print(
        json.dumps(
            {
                "text": text,
                "language": info.language,
                "language_probability": round(info.language_probability, 2),
                "duration": round(info.duration, 2),
                "load_seconds": round(loaded, 2),
                "total_seconds": round(time.time() - started, 2),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
