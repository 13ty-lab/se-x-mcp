"""Deterministic search-quality regression checks (offline).

This is not a live relevance benchmark; it guards ranking/filter behavior that
affects retrieval quality without weakening verify.py gates.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp-server"))

import config
import server
import tools_search


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


class _FakeClient:
    def __init__(self, payload):
        self._payload = payload
        self.last_params = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get(self, url, params=None):
        self.last_params = params
        return _FakeResponse(self._payload)


def _write_note(vault: Path, topic: str, name: str, title: str, body: str, tags: str = ""):
    d = vault / topic
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(
        "---\n"
        f'title: "{title}"\n'
        f'tags: "{tags}"\n'
        "kind: source\n"
        "---\n\n"
        f"# {title}\n\n{body}\n",
        encoding="utf-8",
    )


def test_search_vault_ranks_title_match_before_body_match(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "VAULT_DIR", tmp_path)
    _write_note(tmp_path, "python", "a.md", "Unrelated", "requests timeout retry backoff")
    _write_note(tmp_path, "python", "b.md", "Requests timeout guide", "general notes")

    out = server.search_vault("requests timeout")

    assert out.startswith("Vault results:")
    pos_b = out.find("python/b.md")
    pos_a = out.find("python/a.md")
    assert pos_b != -1 and pos_a != -1
    assert pos_b < pos_a


def test_search_sources_dedups_and_excludes_domains_offline(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "VAULT_DIR", tmp_path)
    payload = {
        "results": [
            {"title": "A", "url": "https://Example.com/a/?utm_source=x", "content": "alpha", "engine": "g"},
            {"title": "A2", "url": "https://example.com/a", "content": "alpha duplicate", "engine": "b"},
            {"title": "Noise", "url": "https://spam.example.net/x", "content": "noise", "engine": "d"},
            {"title": "B", "url": "https://docs.example.org/b", "content": "beta", "engine": "g"},
        ]
    }
    fake = _FakeClient(payload)
    monkeypatch.setattr(tools_search.httpx, "Client", lambda **kwargs: fake)

    out = server.search_sources("alpha beta", exclude_domains=["spam.example.net"])

    assert "https://Example.com/a/?utm_source=x" in out
    assert "https://spam.example.net/x" not in out
    assert "https://docs.example.org/b" in out
    # normalized URL dedup should keep only one example.com/a entry
    assert out.lower().count("url: https://example.com/a") == 1


def test_search_sources_profile_maps_to_expected_categories(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "VAULT_DIR", tmp_path)
    fake = _FakeClient({"results": [{"title": "Doc", "url": "https://docs.example/", "content": "x"}]})
    monkeypatch.setattr(tools_search.httpx, "Client", lambda **kwargs: fake)

    server.search_sources("python http client", profile="academic")

    assert fake.last_params["categories"] == "science"
    assert fake.last_params["language"] == "all"
