import pytest

@pytest.mark.requires("ffmpeg", "whisper")
def test_api_transcribe(client):
    with open("tests/assets/hello.wav", "rb") as f:
        r = client.post("/api/transcribe", files={"audio": ("hello.wav", f, "audio/wav")})
    assert r.status_code == 200
    assert "hello" in r.json()["transcript"].lower()
