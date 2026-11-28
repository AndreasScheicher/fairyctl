import io
import urllib.error

import pytest

from fairyctl import web


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        self.close()


def test_fetch_json_sends_params_and_user_agent(monkeypatch):
    seen = {}

    def urlopen(request, timeout):
        seen["url"] = request.full_url
        seen["agent"] = request.get_header("User-agent")
        return FakeResponse(b'{"ok": true}')

    monkeypatch.setattr(web.urllib.request, "urlopen", urlopen)
    assert web.fetch_json("https://example.org/api", {"a": 1, "b": "x y"}) == {"ok": True}
    assert seen["url"] == "https://example.org/api?a=1&b=x+y"
    assert seen["agent"] == web.USER_AGENT


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (urllib.error.HTTPError("https://example.org", 503, "busy", {}, None), "HTTP 503"),
        (urllib.error.URLError("no route"), "could not reach example.org"),
        (TimeoutError("slow"), "could not reach example.org"),
    ],
)
def test_fetch_json_errors(monkeypatch, error, message):
    def urlopen(request, timeout):
        raise error

    monkeypatch.setattr(web.urllib.request, "urlopen", urlopen)
    with pytest.raises(web.FetchError, match=message):
        web.fetch_json("https://example.org/api")


def test_fetch_json_rejects_non_json(monkeypatch):
    monkeypatch.setattr(
        web.urllib.request, "urlopen", lambda request, timeout: FakeResponse(b"<html>")
    )
    with pytest.raises(web.FetchError, match="JSON"):
        web.fetch_json("https://example.org/api")
