import pytest

from vector_backend.voice import tts_gtts


def is_mp3(data: bytes) -> bool:
    """Helper: whether the data starts like an MP3 file."""
    return data.startswith(b"ID3") or (data[0] == 0xFF and data[1] & 0xE0 == 0xE0)


@pytest.mark.requires("internet")
@pytest.mark.parametrize("text", ["hello test", "καλημέρα"])
def test_google_returns_mp3(text):
    data = tts_gtts.synthesize(text)
    assert is_mp3(data)
    assert len(data) > 1000


@pytest.mark.parametrize("body", [{}, {"text": ""}, {"text": " \n"}])
def test_speak_route_rejects_blank_text(client, body):
    assert client.post("/api/speak", json=body).status_code == 422


@pytest.mark.parametrize("text, voice", [
    ("hello", "en"), ("Καλημέρα σας", "el"), ("Το API είναι έτοιμο", "el"), ("123", "en")])
def test_voice_matches_the_language_of_the_text(monkeypatch, text, voice):
    requested = []

    class FakeTTS:
        def __init__(self, text, lang):
            requested.append((text, lang))

        def write_to_fp(self, file):
            file.write(b"audio")
    monkeypatch.setattr(tts_gtts, "gTTS", FakeTTS)
    assert tts_gtts.synthesize(text) == b"audio"
    assert requested == [(text, voice)]
