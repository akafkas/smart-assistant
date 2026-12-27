"""The transcription route without Whisper: conversion, errors and cleanup."""
import tempfile
import wave

import pytest

from vector_backend.routes import transcribe


@pytest.fixture(autouse=True)
def temp_folder(tmp_path, monkeypatch):
    """Recordings must not be left behind, whatever the outcome."""
    folder = tmp_path / "temp"
    folder.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(folder))
    yield folder
    assert list(folder.iterdir()) == []


@pytest.fixture
def whisper(monkeypatch):
    """Records the audio format it is given, and returns .result or raises it."""
    class Whisper:
        """Stands in for the transcribe() function."""

        def __init__(self):
            """Answer with "hello" by default."""
            self.result = "hello"
            self.formats = []

        def __call__(self, path):
            """Record the audio format, then answer or raise."""
            with wave.open(path) as audio:
                self.formats.append((audio.getnchannels(), audio.getframerate(), audio.getnframes() > 1000))
            if isinstance(self.result, Exception):
                raise self.result
            return self.result
    fake = Whisper()
    monkeypatch.setattr(transcribe, "transcribe", fake)
    return fake


def send(client, content: bytes):
    """Helper: send audio to the transcription route."""
    return client.post("/api/transcribe", files={"audio": ("speech.webm", content, "audio/webm")})


@pytest.fixture
def recording() -> bytes:
    """A real WAV recording of the word "hello"."""
    with open("tests/assets/hello.wav", "rb") as file:
        return file.read()


@pytest.mark.requires("ffmpeg")
def test_whisper_receives_16_khz_mono(client, whisper, recording):
    response = send(client, recording)
    assert (response.status_code, response.json()) == (200, {"transcript": "hello"})
    assert whisper.formats == [(1, 16000, True)]


@pytest.mark.requires("ffmpeg")
def test_unreadable_audio(client, whisper):
    response = send(client, b"this is not audio " * 20)
    assert (response.status_code, response.json()["error"]) == (422, "ffmpeg_failed")
    assert "/" not in response.json()["detail"]        # no command line or paths
    assert whisper.formats == []


@pytest.mark.parametrize("content", [b"", b"x" * 99])
def test_too_little_audio(client, whisper, content):
    response = send(client, content)
    assert (response.status_code, response.json()["error"]) == (422, "empty_file")
    assert whisper.formats == []


@pytest.mark.requires("ffmpeg")
def test_whisper_failure(client, whisper, recording):
    whisper.result = RuntimeError("internal detail")
    response = send(client, recording)
    assert (response.status_code, response.json()["error"]) == (500, "transcription_failed")
    assert "internal detail" not in response.text


def test_missing_ffmpeg(client, whisper, recording, monkeypatch):
    monkeypatch.setenv("PATH", "")
    assert send(client, recording).status_code == 500
