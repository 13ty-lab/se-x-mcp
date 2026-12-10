import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp-server"))

import config
import server


def test_stem_count_boundaries() -> None:
    """Given word boundaries, when counting terms, then only full words match."""
    assert server._stem_count("mcp", "xmcp") == 0
    assert server._stem_count("mcp", "mcpfoo") == 0
    assert server._stem_count("mcp", "mcp") == 1
    assert server._stem_count("mcp", "mcp.") == 1
    assert server._stem_count("test", "testing") == 0
    assert server._stem_count("test", "test") == 1
    assert server._stem_count("test", "tests") == 0
    assert server._stem_count("mcp", "xmcp mcp") == 1
    assert server._stem_count("mcp", "mcpfoo mcp") == 1
    assert server._stem_count("test", "test mcp") == 1
    assert server._stem_count("MCP", "mcp") == 1


def test_stem_count_regex_escape() -> None:
    """Given regex metacharacters, when matching, then terms are literal."""
    special_chars = [
        ".",
        "*",
        "?",
        "[",
        "]",
        "+",
        "(",
        ")",
        "{",
        "}",
        "^",
        "$",
        "\\",
        "|",
    ]
    for special in special_chars:
        term = f"a{special}b"
        assert server._stem_count(term, f"aXb a{special}b axb") == 1, special

    assert server._stem_count("mcp.*", "mcpX mcp.* mcp") == 1
    assert server._stem_count("mcp|xmcp", "mcp xmcp mcp|xmcp") == 1
    assert server._stem_count("mcp[", "mcpX mcp[ mcp") == 1
    assert server._stem_count("mcp+", "mcpX mcp+ mcp") == 1


def test_full_word_vs_suffix_stem() -> None:
    """Given suffix-like words, when matching, then no root-prefix stemming occurs."""
    assert server._stem_count("mcp", "mcpfoo") == 0
    assert server._stem_count("mcp", "xmcp") == 0
    assert server._stem_count("test", "testing") == 0
    assert server._stem_count("test", "tests") == 0
    assert server._stem_count("mcp", "mcp") == 1
    assert server._stem_count("mcp", "mcp.") == 1
    assert server._stem_count("test mcp", "test mcp") == 1
    assert server._stem_count("test mcp", "test mcpfoo") == 0
    assert server._stem_count("test mcp", "xmcp mcp") == 0
    assert server._stem_count("test mcp", "test mcp.") == 1


def test_tokens_casefold_and_words() -> None:
    """Given mixed-case words, when tokenizing, then Unicode casefolding is used."""
    tokens = server._tokens("MCP mcpfoo xmcp testing TEST test mcp. ŻÓŁĆ Łączność")

    assert "mcp" in tokens
    assert "test" in tokens
    assert "mcpfoo" in tokens
    assert "xmcp" in tokens
    assert "testing" in tokens
    assert "żółć" in tokens
    assert "łączność" in tokens


def test_clean_markdown_and_snippet_do_not_match_substrings() -> None:
    """Given markdown and substrings, when selecting snippets, then full words win."""
    cleaned = server._clean_markdown("xmcp mcp.* mcp [mcp](mcpfoo)")
    assert cleaned == "xmcp mcp. mcp mcp"

    md = "xmcp " + ("filler " * 20) + "mcp"
    snippet = server._snippet(md, ["mcp"], max_len=30)
    assert snippet.endswith("mcp")


def _write_search_note(root: Path) -> None:
    """Create one isolated vault note for search_vault tests."""
    topic_dir = root / "mcp"
    topic_dir.mkdir(parents=True, exist_ok=True)
    (topic_dir / "2026-12-10-mcp.md").write_text(
        "---\n"
        "title: MCP notes\n"
        "query: mcp\n"
        "tags: [mcp]\n"
        "kind: source\n"
        "---\n"
        "\n"
        "# MCP\n"
        "\n"
        "About mcp and search.\n",
        encoding="utf-8",
    )


def test_search_vault_explain_shows_score_breakdown(tmp_path: Path, monkeypatch) -> None:
    """Given a saved note, when explain=True, then score components are listed."""
    _write_search_note(tmp_path)
    monkeypatch.setattr(config, "VAULT_DIR", tmp_path)

    result = server.search_vault("mcp", explain=True)

    assert "Score:" in result
    assert "title" in result


def test_search_vault_default_output_has_no_score_lines(tmp_path: Path, monkeypatch) -> None:
    """Given a saved note, when explain is omitted, then output keeps the old shape."""
    _write_search_note(tmp_path)
    monkeypatch.setattr(config, "VAULT_DIR", tmp_path)

    result = server.search_vault("mcp")

    assert "Score:" not in result
    assert "Vault results:" in result


class _FakeResponse:
    def __init__(self, results: list[dict], status: int = 200) -> None:
        self._results = results
        self.status_code = status

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError("http error")

    def json(self) -> dict:
        return {"results": self._results}


class _FakeClient:
    last_params: dict = {}

    def __init__(self, *args, **kwargs) -> None:
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args) -> None:
        return None

    def get(self, url: str, params: dict) -> _FakeResponse:
        _FakeClient.last_params = params
        results = [
            {"title": "A", "url": "https://a.example/doc?utm_source=x", "content": "one"},
            {"title": "B", "url": "https://a.example/doc", "content": "duplicate"},
            {"title": "C", "url": "https://b.example/doc", "content": "other"},
            {"title": "D", "url": "https://tracker.example/x", "content": "excluded"},
        ]
        return _FakeResponse(results)


def test_search_sources_rejects_unknown_profile(monkeypatch) -> None:
    """Given an unknown profile, when searching, then the tool reports INVALID_PROFILE."""
    monkeypatch.setattr(server.search_sources.__globals__["httpx"], "Client", _FakeClient)

    result = server.search_sources("mcp", profile="nonsense")

    assert result.startswith("INVALID_PROFILE:")


def test_search_sources_deduplicates_and_excludes_domains(monkeypatch) -> None:
    """Given duplicate and excluded URLs, when searching, then only distinct kept sources appear."""
    monkeypatch.setattr(server.search_sources.__globals__["httpx"], "Client", _FakeClient)

    result = server.search_sources(
        "mcp", profile="general", exclude_domains=["tracker.example"]
    )

    assert "tracker.example" not in result
    assert result.count("https://a.example") == 1
    assert "profile='general'" in result


def test_read_url_clean_focus_query_uses_matching_paragraph() -> None:
    """Given a long page, when focus_query is set, then the matching paragraph is returned."""
    body = "\n\n".join(["filler paragraph " * 20, "unique mcp paragraph", "tail paragraph"])
    original = server.read_url_clean.__globals__["_fetch_url"]
    server.read_url_clean.__globals__["_fetch_url"] = lambda url: (
        "https://example.com/",
        "text/html",
        "<html><body>" + body + "</body></html>",
    )
    try:
        result = server.read_url_clean("https://example.com/", focus_query="mcp", max_chars=200)
    finally:
        server.read_url_clean.__globals__["_fetch_url"] = original

    assert "mcp" in result
    assert "unique mcp paragraph" in result
