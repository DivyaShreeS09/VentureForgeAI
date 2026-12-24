"""Local speech recognition over HTTP: no model is run in tests; the worker is replaced."""

from app.services import voice


def test_status_and_unavailable_state_are_honest(client, monkeypatch):
    monkeypatch.setattr(voice, "python_path", lambda: voice.ROOT / "nowhere" / "python")
    body = client.get("/api/v1/voice/status").json()
    assert body["available"] is False and "scripts/voice_setup.py" in body["note"]
    assert "en-romanised" in body["languages"]
    gone = client.post("/api/v1/voice/transcribe", content=b"x" * 2000)
    assert gone.status_code == 503


def test_transcription_needs_sign_in_and_sane_input(
    client, anonymous_client, monkeypatch
):
    assert (
        anonymous_client.post(
            "/api/v1/voice/transcribe", content=b"x" * 2000
        ).status_code
        == 401
    )

    async def fake(audio, language):
        return {"text": "hello", "language": language, "duration": 1.0}

    monkeypatch.setattr(voice, "transcribe", fake)
    ok = client.post("/api/v1/voice/transcribe?language=en", content=b"x" * 2000)
    assert ok.json()["text"] == "hello"
    assert client.post("/api/v1/voice/transcribe", content=b"x").status_code == 422
    monkeypatch.setattr("app.core.config.settings.voice_max_bytes", 100_000)
    big = client.post("/api/v1/voice/transcribe", content=b"x" * 200_000)
    assert big.status_code == 413


def test_unknown_language_is_refused(client, monkeypatch):
    monkeypatch.setattr(voice, "status", lambda: {"available": True})
    refused = client.post("/api/v1/voice/transcribe?language=fr", content=b"x" * 2000)
    assert refused.status_code == 422


def test_the_public_site_gives_no_setup_instructions(client, monkeypatch):
    monkeypatch.setattr("app.core.config.settings.ai_provider", "hosted")
    body = client.get("/api/v1/voice/status").json()
    assert body["browser"] is True and body["available"] is False
    assert "script" not in body["note"] and "install" not in body["note"].lower()
    refused = client.post("/api/v1/voice/transcribe?language=en", content=b"x" * 2000)
    assert refused.status_code == 503 and "script" not in refused.text
