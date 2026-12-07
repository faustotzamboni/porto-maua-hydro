import io
from urllib.error import HTTPError, URLError

import pytest

from src.ingest import http


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _opener(outcomes):
    calls = []

    def opener(request, timeout):
        calls.append(request.full_url)
        outcome = outcomes[len(calls) - 1]
        if isinstance(outcome, Exception):
            raise outcome
        return _Response(outcome)

    return opener, calls


def test_retries_transient_errors_then_succeeds():
    opener, calls = _opener([URLError("x"), HTTPError("u", 503, "x", {}, None), b"ok"])
    sleeps = []
    body = http.fetch("https://a.test/1", opener=opener, sleep=sleeps.append, min_interval=0)
    assert body == b"ok"
    assert len(calls) == 3
    assert sleeps[:2] == [2.0, 4.0]


def test_client_error_is_not_retried():
    opener, calls = _opener([HTTPError("u", 404, "x", {}, None), b"never"])
    with pytest.raises(http.FetchError):
        http.fetch("https://b.test/1", opener=opener, sleep=lambda s: None, min_interval=0)
    assert len(calls) == 1


def test_rate_limit_honours_retry_after():
    opener, _ = _opener([HTTPError("u", 429, "x", {"Retry-After": "7"}, None), b"ok"])
    sleeps = []
    http.fetch("https://c.test/1", opener=opener, sleep=sleeps.append, min_interval=0)
    assert 7.0 in sleeps


def test_gives_up_after_retries():
    opener, calls = _opener([URLError("x")] * 3)
    with pytest.raises(http.FetchError):
        http.fetch("https://d.test/1", opener=opener, sleep=lambda s: None, retries=2, min_interval=0)
    assert len(calls) == 3


def test_post_sends_body_and_content_type():
    seen = []

    def opener(request, timeout):
        seen.append((request.get_method(), request.data, request.get_header("Content-type")))
        return _Response(b"ok")

    http.fetch("https://g.test/1", opener=opener, sleep=lambda s: None, min_interval=0, data=b"a=1")
    assert seen == [("POST", b"a=1", "text/plain")]


def test_cache_skips_network(tmp_path, monkeypatch):
    target = tmp_path / "x.bin"
    target.write_bytes(b"cached")
    monkeypatch.setattr(http, "fetch", lambda *a, **k: pytest.fail("rede não devia ser chamada"))
    body, hit = http.fetch_cached("https://e.test/1", target)
    assert (body, hit) == (b"cached", True)


def test_cache_writes_exact_body(tmp_path, monkeypatch):
    target = tmp_path / "sub" / "y.bin"
    monkeypatch.setattr(http, "fetch", lambda *a, **k: b"\x00raw\xff")
    body, hit = http.fetch_cached("https://f.test/1", target)
    assert hit is False
    assert target.read_bytes() == b"\x00raw\xff"
    assert not target.with_suffix(".bin.part").exists()
