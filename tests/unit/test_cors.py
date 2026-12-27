import pytest


@pytest.mark.parametrize("origin, allowed", [
    ("http://localhost:3000", True),                   # vector panel
    ("http://localhost:5173", True),                   # chat UI
    ("http://example.com", False),
])
def test_only_the_two_frontends_may_call_the_api(client, origin, allowed):
    response = client.options("/api/feedback/message", headers={
        "Origin": origin, "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "x-session-token,content-type"})
    assert (response.headers.get("access-control-allow-origin") == origin) is allowed
