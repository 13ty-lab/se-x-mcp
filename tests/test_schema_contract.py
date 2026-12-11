"""Schema se-x/v1 contract regressions (legacy-readable, writer emits schema)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp-server"))

import config
import fetcher
import server


def test_legacy_note_without_schema_is_searchable(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "VAULT_DIR", tmp_path)
    topic = tmp_path / "legacy"
    topic.mkdir(parents=True)
    (topic / "old.md").write_text(
        "---\n"
        'title: "Legacy note"\n'
        'kind: "source"\n'
        'source_url: "https://example.com/old"\n'
        "---\n\n"
        "# Legacy\n\nBody mentions zebrafish.\n",
        encoding="utf-8",
    )

    out = server.search_vault("zebrafish", topic_slug="legacy")

    assert out.startswith("Vault results:")
    assert "legacy/old.md" in out


def test_save_source_writes_schema_v1(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "VAULT_DIR", tmp_path)
    monkeypatch.setattr(fetcher, "_is_safe_fetch_url", lambda url: True)

    class _Resp:
        text = "<html><head><title>T</title></head><body><article><p>Hello world content.</p></article></body></html>"
        url = "https://example.com/page"
        headers = {"content-type": "text/html; charset=utf-8"}
        encoding = "utf-8"
        content = text.encode("utf-8")
        status_code = 200

        def raise_for_status(self):
            return None

        def iter_bytes(self, chunk_size=65536):
            yield self.content

    class _Stream:
        def __enter__(self):
            return _Resp()

        def __exit__(self, *exc):
            return False

    class _Client:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def stream(self, method, url):
            return _Stream()

    monkeypatch.setattr(fetcher.httpx, "Client", lambda **kwargs: _Client())

    out = server.save_source_to_md("https://example.com/page", topic_slug="schema-test", query="q")
    assert out.startswith("SAVED:")
    saved = next((tmp_path / "schema-test").glob("*.md"))
    text = saved.read_text(encoding="utf-8")
    assert "schema: se-x/v1" in text
