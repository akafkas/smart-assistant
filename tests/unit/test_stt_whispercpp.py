import pytest
from vector_backend.voice.stt_whispercpp import transcribe

@pytest.mark.requires("whisper")
def test_transcribe_hello():
    text = transcribe("tests/assets/hello.wav")
    assert "hello" in text.lower()
