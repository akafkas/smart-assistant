import pytest


@pytest.mark.requires("internet")
def test_api_speak_returns_playable_audio(client):
    short = client.post("/api/speak", json={"text": "hi"})
    long = client.post("/api/speak", json={"text": "hi, this is a much longer sentence to read"})
    for response in (short, long):
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("audio/mpeg")
        assert response.content[0] == 0xFF or response.content.startswith(b"ID3")
    assert len(long.content) > len(short.content) > 1000
