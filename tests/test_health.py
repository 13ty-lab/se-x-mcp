import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp-server"))

import httpx

import tools_health


class _FakeResponse:
    def __init__(self, status_code: int, payload: object | None = None) -> None:
        self.status_code = status_code
        self._payload = payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            request = httpx.Request("GET", "http://fake")
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError("bad status", request=request, response=response)

    def json(self) -> object:
        return self._payload


class _FakeClient:
    def __init__(
        self,
        healthz: _FakeResponse,
        search: _FakeResponse | None = None,
        search_error: Exception | None = None,
    ) -> None:
        self._healthz = healthz
        self._search = search
        self._search_error = search_error

    def __enter__(self) -> "_FakeClient":
        return self

    def __exit__(self, *exc: object) -> bool:
        return False

    def get(self, url: str, params: dict | None = None) -> _FakeResponse:
        if url.endswith("/healthz"):
            return self._healthz
        if self._search_error is not None:
            raise self._search_error
        assert self._search is not None
        return self._search


def _install(monkeypatch, client: _FakeClient) -> None:
    monkeypatch.setattr(tools_health.httpx, "Client", lambda **kwargs: client)


def test_search_health_ok(monkeypatch) -> None:
    """Given healthy SearXNG with engine results, when probing, then reports OK with counts."""
    results = [
        {"engines": ["google", "bing"]},
        {"engines": ["google"]},
        {"engine": "duckduckgo"},
    ]
    client = _FakeClient(
        healthz=_FakeResponse(200),
        search=_FakeResponse(200, {"results": results}),
    )
    _install(monkeypatch, client)

    out = tools_health.search_health()

    assert out.startswith("SEARCH_HEALTH_OK:")
    assert "healthz=200" in out
    assert "results=3" in out
    assert "google:2" in out
    assert "bing:1" in out
    assert "duckduckgo:1" in out


def test_search_health_healthz_500(monkeypatch) -> None:
    """Given /healthz returns 500, when probing, then reports DEGRADED with the status."""
    client = _FakeClient(
        healthz=_FakeResponse(500),
        search=_FakeResponse(200, {"results": [{"engines": ["google"]}]}),
    )
    _install(monkeypatch, client)

    out = tools_health.search_health()

    assert out.startswith("SEARCH_HEALTH_DEGRADED:")
    assert "healthz=500" in out


def test_search_health_search_connect_error(monkeypatch) -> None:
    """Given /search raises ConnectError, when probing, then reports DEGRADED."""
    client = _FakeClient(
        healthz=_FakeResponse(200),
        search_error=httpx.ConnectError("boom"),
    )
    _install(monkeypatch, client)

    out = tools_health.search_health()

    assert out.startswith("SEARCH_HEALTH_DEGRADED:")
    assert "search=ConnectError" in out

def test_search_health_unresponsive_engine_marks_degraded(monkeypatch) -> None:
    """Given unresponsive engines, when probing, then reports DEGRADED with details."""
    client = _FakeClient(
        healthz=_FakeResponse(200),
        search=_FakeResponse(
            200,
            {
                "results": [{"engines": ["google"]}],
                "unresponsive_engines": [
                    ["duckduckgo", "CAPTCHA", "0"],
                ],
            },
        ),
    )
    _install(monkeypatch, client)

    out = tools_health.search_health()

    assert out.startswith("SEARCH_HEALTH_DEGRADED:")
    assert "unresponsive=duckduckgo" in out
    assert "unresponsive_count=1" in out
    assert "CAPTCHA" in out

