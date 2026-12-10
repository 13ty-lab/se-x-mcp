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
