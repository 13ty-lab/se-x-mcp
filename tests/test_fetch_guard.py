"""SSRF guard tests: private/loopback/link-local hosts must be rejected."""

import socket
import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp-server"))

import config
import fetcher
import server


def _fake_dns(monkeypatch, *addresses: str) -> None:
    """Return deterministic DNS answers without leaving the machine."""
    infos = [
        (socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 80))
        for address in addresses
    ]
    monkeypatch.setattr(fetcher.socket, "getaddrinfo", lambda *args, **kwargs: infos)


def test_private_addresses_are_blocked(monkeypatch) -> None:
    """Given a private DNS answer, when validating a URL, then it is rejected."""
    for address in ("127.0.0.1", "10.0.0.1", "192.168.1.1", "169.254.169.254"):
        _fake_dns(monkeypatch, address)
        assert fetcher._is_safe_fetch_url("http://example.com/") is False, address


def test_public_address_is_allowed(monkeypatch) -> None:
    """Given a public DNS answer, when validating a URL, then it is accepted."""
    _fake_dns(monkeypatch, "93.184.216.34")
    assert fetcher._is_safe_fetch_url("https://example.com/") is True


def test_non_http_url_is_blocked(monkeypatch) -> None:
    """Given a file URL, when validating, then it is rejected without DNS."""
    _fake_dns(monkeypatch, "93.184.216.34")
    assert fetcher._is_safe_fetch_url("file:///etc/passwd") is False


def test_read_url_clean_reports_fetch_blocked(monkeypatch) -> None:
    """Given a loopback URL, when reading it, then the tool reports FETCH_BLOCKED."""
    _fake_dns(monkeypatch, "127.0.0.1")

    result = server.read_url_clean("http://example.com/")

    assert result.startswith("FETCH_BLOCKED:")


def test_allow_private_flag_disables_guard(monkeypatch) -> None:
    """Given the explicit debug flag, when validating, then private hosts pass."""
    _fake_dns(monkeypatch, "127.0.0.1")
    monkeypatch.setattr(config, "SSRF_ALLOW_PRIVATE", True)
    assert fetcher._is_safe_fetch_url("http://127.0.0.1/") is True


def test_redirect_hook_rejects_private_target(monkeypatch) -> None:
    """Given a redirected request to a private host, when the hook runs, then it raises."""
    _fake_dns(monkeypatch, "10.0.0.1")
    request = httpx.Request("GET", "http://internal.example/")

    with pytest.raises(fetcher.FetchBlockedError):
        fetcher._reject_private(request)
