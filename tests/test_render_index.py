import sys
from pathlib import Path
from urllib.parse import unquote

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp-server"))

import config
import server


def test_baseline_render_index_and_topic_md_files(tmp_path: Path) -> None:
    topic = tmp_path / "topic"
    topic.mkdir()
    (topic / "a.md").write_text("---\ntitle: A\n---\n\nbody\n", encoding="utf-8")
    (topic / "b.md").write_text("---\ntitle: B\n---\n\nbody\n", encoding="utf-8")
    (topic / "_index.md").write_text("old\n", encoding="utf-8")
    (topic / "_hidden.md").write_text("---\ntitle: H\n---\n", encoding="utf-8")

    server._render_index(topic)

    index = (topic / "_index.md").read_text(encoding="utf-8")
    assert "[A](a.md)" in index
    assert "[B](b.md)" in index
    assert index.index("a.md") < index.index("b.md")

    files = server._topic_md_files(topic)
    assert [p.name for p in files] == ["a.md", "b.md"]


def test_is_vault_document(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    accepted = (
        Path("x.md"),
        Path("synthesis.md"),
        Path("vault/topic/x.md"),
        Path("vault/topic/synthesis.md"),
        Path("vault/_inbox/x.md"),
    )
    for path in accepted:
        assert server.is_vault_document(path) is True, path

    rejected = (
        Path("_index.md"),
        Path("INDEX.md"),
        Path("README.md"),
        Path("_foo.md"),
        Path(".foo.md"),
        Path(".md"),
        Path("x.md.tmp"),
        Path("x.md.temp"),
        Path("x.md.swp"),
        Path("x.md.bak"),
        Path("x.md.orig"),
        Path("x.md.rej"),
        Path("x.md~"),
        Path("x.tmp.md"),
        Path("x.temp.md"),
        Path("x.tmp"),
        Path("x.temp"),
        Path("x.swp"),
        Path("x.bak"),
        Path("x.orig"),
        Path("x.rej"),
        Path("x~"),
        Path("_index.md.bak"),
        Path("x.txt"),
        Path("x.MD"),
        Path("x.Md"),
        Path("a/b.md"),
        Path("vault/topic/a/b.md"),
        Path("vault/x.md"),
        Path("vault/../x.md"),
        Path("vault/topic/../x.md"),
        Path("vault\\topic\\x.md"),
        Path("vault/topic\\x.md"),
        Path("x\x00.md"),
        Path("."),
        Path(".."),
        Path(""),
    )
    for path in rejected:
        assert server.is_vault_document(path) is False, path

    monkeypatch.chdir(tmp_path)
    (tmp_path / "source.md").write_text(
        "---\nkind: source\n---\n\nbody\n", encoding="utf-8"
    )
    (tmp_path / "synth.md").write_text(
        "---\nkind: synthesis\n---\n\nbody\n", encoding="utf-8"
    )
    (tmp_path / "plain.md").write_text("body\n", encoding="utf-8")
    (tmp_path / "crlf.md").write_bytes(b"---\r\nkind: source\r\n---\r\n\r\nbody\r\n")

    assert server.is_vault_document(Path("source.md"), include_synthesis=False) is True
    assert server.is_vault_document(Path("synth.md")) is True
    assert server.is_vault_document(Path("synth.md"), include_synthesis=False) is False
    assert server.is_vault_document(Path("plain.md"), include_synthesis=False) is True
    assert (
        server.is_vault_document(Path("missing.md"), include_synthesis=False) is False
    )
    assert server.is_vault_document(Path("crlf.md"), include_synthesis=False) is True


def test_is_vault_document_include_synthesis_neutral_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given: a neutral CWD, a real topic document with kind=synthesis, and a source.
    topic = tmp_path / "vault" / "topic"
    topic.mkdir(parents=True)
    (topic / "synth.md").write_text(
        "---\nkind: synthesis\n---\n\nbody\n", encoding="utf-8"
    )
    (topic / "source.md").write_text(
        "---\nkind: source\n---\n\nbody\n", encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config, "VAULT_DIR", tmp_path / "vault")

    # When: classify both accepted path shapes with include_synthesis=False/True.
    # Then: synthesis is rejected in both shapes when excluded, source stays accepted,
    # and synthesis stays accepted when included.
    assert server.is_vault_document(Path("synth.md"), include_synthesis=False) is False
    assert (
        server.is_vault_document(Path("vault/topic/synth.md"), include_synthesis=False)
        is False
    )
    assert server.is_vault_document(Path("source.md"), include_synthesis=False) is True
    assert (
        server.is_vault_document(Path("vault/topic/source.md"), include_synthesis=False)
        is True
    )
    assert server.is_vault_document(Path("synth.md")) is True
    assert server.is_vault_document(Path("vault/topic/synth.md")) is True


def test_is_vault_document_one_part_source_when_vault_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given: neutral CWD outside the repo and VAULT_DIR pointing at a temp vault root.
    vault = tmp_path / "vault"
    topic = vault / "topic"
    topic.mkdir(parents=True)
    (topic / "source.md").write_text(
        "---\nkind: source\n---\n\nbody\n", encoding="utf-8"
    )
    (topic / "synth.md").write_text(
        "---\nkind: synthesis\n---\n\nbody\n", encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config, "VAULT_DIR", vault)

    # When: classify the one-part source filename with synthesis excluded.
    result = server.is_vault_document(Path("source.md"), include_synthesis=False)

    # Then: it is accepted as a topic-relative source document.
    assert result is True


def test_is_vault_document_topic_shapes_neutral_cwd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given: a CWD that is a sibling of VAULT_DIR, and a topic with both kinds.
    neutral = tmp_path / "neutral"
    neutral.mkdir()
    vault = tmp_path / "vault"
    topic = vault / "topic"
    topic.mkdir(parents=True)
    (topic / "source.md").write_text(
        "---\nkind: source\n---\n\nbody\n", encoding="utf-8"
    )
    (topic / "synth.md").write_text(
        "---\nkind: synthesis\n---\n\nbody\n", encoding="utf-8"
    )
    monkeypatch.chdir(neutral)
    monkeypatch.setattr(config, "VAULT_DIR", vault)

    # When/Then: kind resolution uses the actual file for both accepted shapes.
    assert server.is_vault_document(Path("source.md"), include_synthesis=False) is True
    assert server.is_vault_document(Path("source.md"), include_synthesis=True) is True
    assert (
        server.is_vault_document(Path("vault/topic/source.md"), include_synthesis=False)
        is True
    )
    assert (
        server.is_vault_document(Path("vault/topic/source.md"), include_synthesis=True)
        is True
    )
    assert server.is_vault_document(Path("synth.md"), include_synthesis=False) is False
    assert server.is_vault_document(Path("synth.md"), include_synthesis=True) is True
    assert (
        server.is_vault_document(Path("vault/topic/synth.md"), include_synthesis=False)
        is False
    )
    assert (
        server.is_vault_document(Path("vault/topic/synth.md"), include_synthesis=True)
        is True
    )


def test_is_vault_document_one_part_source_not_shadowed_by_root_synthesis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Given: a topic source plus a same-named synthesis file at VAULT_DIR root.
    neutral = tmp_path / "neutral"
    neutral.mkdir()
    vault = tmp_path / "vault"
    topic = vault / "topic"
    topic.mkdir(parents=True)
    (vault / "source.md").write_text(
        "---\nkind: synthesis\n---\n\nbody\n", encoding="utf-8"
    )
    (topic / "source.md").write_text(
        "---\nkind: source\n---\n\nbody\n", encoding="utf-8"
    )
    (topic / "synth.md").write_text(
        "---\nkind: synthesis\n---\n\nbody\n", encoding="utf-8"
    )
    monkeypatch.chdir(neutral)
    monkeypatch.setattr(config, "VAULT_DIR", vault)

    # When/Then: the topic-relative source is still resolved; only an all-synthesis
    # match set is filtered, and synthesis stays included when requested.
    assert server.is_vault_document(Path("source.md"), include_synthesis=False) is True
    assert (
        server.is_vault_document(Path("vault/topic/source.md"), include_synthesis=False)
        is True
    )
    assert server.is_vault_document(Path("synth.md"), include_synthesis=False) is False
    assert server.is_vault_document(Path("source.md"), include_synthesis=True) is True


def test_topic_md_files_shared_scanner(tmp_path: Path) -> None:
    topic = tmp_path / "topic"
    topic.mkdir()

    # valid source + synthesis must be accepted
    (topic / "alpha.md").write_text(
        "---\ntitle: Alpha\nkind: source\n---\n\nbody\n", encoding="utf-8"
    )
    (topic / "synthesis.md").write_text(
        "---\ntitle: Synthesis\nkind: synthesis\n---\n\nbody\n", encoding="utf-8"
    )

    # reserved / temp / backup / hidden variants must be rejected by is_vault_document
    reserved_names = [
        "_index.md",
        "INDEX.md",
        "README.md",
        "_x.md",
        ".x.md",
        "x.tmp.md",
        "x.temp.md",
        "x.md.tmp",
        "x.md.bak",
        "x.md~",
        "x.md.orig",
        "x.md.rej",
        "x.md.swp",
    ]
    for name in reserved_names:
        (topic / name).write_text("---\ntitle: bad\n---\n\nbody\n", encoding="utf-8")

    # non-.md names from acceptance (glob won't see them, but must not leak)
    for name in ["_x", ".x", ".tmp"]:
        (topic / name).write_text("junk\n", encoding="utf-8")

    files = server._topic_md_files(topic)
    names = [p.name for p in files]

    assert names == ["alpha.md", "synthesis.md"]
    for forbidden in reserved_names:
        assert forbidden not in names, forbidden


def _unescaped_markdown_metachars(text: str) -> list[str]:
    """Return structural characters not preceded by a Markdown backslash escape."""
    found: list[str] = []
    i = 0
    while i < len(text):
        if text[i] == "\\" and i + 1 < len(text):
            i += 2
            continue
        if text[i] in "|[]()<>&\n\r\t":
            found.append(text[i])
        i += 1
    return found


def _split_unescaped_pipes(row: str) -> list[str]:
    """Split a Markdown table row on pipe characters that are not escaped."""
    cells: list[str] = []
    current: list[str] = []
    i = 0
    while i < len(row):
        if row[i] == "\\" and i + 1 < len(row):
            current.append(row[i])
            current.append(row[i + 1])
            i += 2
            continue
        if row[i] == "|":
            cells.append("".join(current))
            current = []
            i += 1
            continue
        current.append(row[i])
        i += 1
    cells.append("".join(current))
    return cells


def test_md_cell_escape() -> None:
    # Given: text combining every metacharacter the table cell contract must neutralise.
    raw = "a|b [c] (d) <script> & e\nf\rg\th żółć ł ą"

    # When: rendered into one Markdown table cell.
    cell = server._md_cell(raw)

    # Then: no structural character survives unescaped and the cell stays one line.
    assert _unescaped_markdown_metachars(cell) == []
    assert "\n" not in cell and "\r" not in cell and "\t" not in cell
    assert "<script>" not in cell

    # Then: Unicode is preserved rather than escaped or stripped.
    assert "żółć" in cell and "ł" in cell and "ą" in cell

    # Then: ordinary text and whitespace collapsing are unchanged.
    assert server._md_cell("hello world") == "hello world"
    assert server._md_cell("a\tb") == "a b"


def test_md_link_title_escape() -> None:
    # Given: link-label metacharacters plus Unicode.
    cases = {
        "a]b": "a]b",
        "[x]": "[x]",
        "(x)": "(x)",
        "<tag>": "<tag>",
        "&": "&",
        "|": "|",
        "line1\nline2": "line1 line2",
        "]": "]",
        "[": "[",
        "(": "(",
        ")": ")",
        "żółć ł ą": "żółć ł ą",
    }
    for raw, readable in cases.items():
        # When: rendered into a generated link label.
        title = server._md_link_title(raw)

        # Then: nothing can terminate the label or break the surrounding table.
        assert _unescaped_markdown_metachars(title) == [], raw
        assert "\n" not in title and "\r" not in title

        # Then: readable content is preserved; escaping only adds backslashes.
        assert title.replace("\\", "") == readable, raw


def test_render_index_escape(tmp_path: Path) -> None:
    # Given: one source document with hostile title, metadata, and filename.
    topic = tmp_path / "escape-topic"
    topic.mkdir()
    filename = "żółć report #1?x=1&y=%25 [a](b)<c>| ł ą.md"
    title = "a]b | [c] (d) <script> & e\nnext line żółć ł ą"
    source_url = "https://example.com/x?q=[a](b)|<tag>&y=żółć#frag"
    frontmatter = yaml.safe_dump(
        {
            "title": title,
            "kind": "source",
            "created_at": "2026-01-02T03:04:05Z",
            "source_url": source_url,
        },
        allow_unicode=True,
        sort_keys=False,
    )
    (topic / filename).write_text(f"---\n{frontmatter}---\n\nbody\n", encoding="utf-8")
    (topic / "_index.md").write_text("stale\n", encoding="utf-8")

    # When: the production renderer rebuilds the index.
    server._render_index(topic)

    # Then: the legacy header and separator are untouched.
    index = (topic / "_index.md").read_text(encoding="utf-8")
    lines = index.splitlines()
    assert lines[0] == "| data | tytuł | znaki | URL |"
    assert lines[1] == "|---|---|---:|---|"

    # Then: exactly one document row and one local link survive.
    data_rows = [line for line in lines[2:] if line.strip()]
    assert len(data_rows) == 1
    assert index.count("](") == 1

    # Then: the row splits into exactly four unescaped-pipe cells.
    cells = _split_unescaped_pipes(data_rows[0])
    assert len(cells) == 6  # leading/trailing empties + four data cells
    date_cell, link_cell, size_cell, source_cell = (c.strip() for c in cells[1:-1])
    assert date_cell == "2026-01-02T03:04:05Z"
    assert size_cell.isdigit()

    # Then: metadata cells cannot inject table, Markdown, or HTML structure.
    assert _unescaped_markdown_metachars(date_cell) == []
    assert _unescaped_markdown_metachars(source_cell) == []
    assert "<tag>" not in source_cell and "<script>" not in data_rows[0]

    # Then: the local link target is percent-encoded and resolves to the original file.
    marker = link_cell.rfind("](")
    assert marker != -1
    label = link_cell[: marker + 1]
    target = link_cell[marker + 2 :]
    assert target.endswith(")")
    target = target[:-1]
    assert " " not in target and "#" not in target and "?" not in target
    assert unquote(target) == filename
    assert (topic / unquote(target)).resolve() == (topic / filename).resolve()
    assert (topic / unquote(target)).is_file()

    # Then: the label keeps readable Unicode while escaping label breakers.
    assert _unescaped_markdown_metachars(label[1:-1]) == []
    assert "żółć" in label and "ł" in label and "ą" in label


def test_list_and_overview_reserved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    vault = tmp_path / "vault"
    topic = vault / "demo"
    topic.mkdir(parents=True)

    (topic / "source.md").write_text(
        "---\ntitle: Source\nkind: source\nfetched_at: '2026-01-01T00:00:00Z'\ntags: [a]\n---\n\nbody\n",
        encoding="utf-8",
    )
    (topic / "synthesis.md").write_text(
        "---\ntitle: Synth\nkind: synthesis\ncreated_at: '2026-01-02T00:00:00Z'\ntags: [b]\n---\n\nbody\n",
        encoding="utf-8",
    )

    reserved_names = [
        "_index.md",
        "INDEX.md",
        "README.md",
        "_x.md",
        ".x.md",
        "x.tmp.md",
        "x.md.tmp",
        "x.md.bak",
        "x.md~",
        "x.md.orig",
        "x.md.rej",
        "x.md.swp",
    ]
    for name in reserved_names:
        (topic / name).write_text(
            "---\ntitle: BAD\nkind: source\nfetched_at: '2099-01-01T00:00:00Z'\ntags: [bad]\n---\n\nbody\n",
            encoding="utf-8",
        )

    monkeypatch.setattr(config, "VAULT_DIR", vault)

    topics_out = server.list_topics()
    assert "demo | 2 |" in topics_out
    assert "BAD" not in topics_out
    assert "bad" not in topics_out.lower().split("demo")[1].split("\n")[0]

    overview_out = server.topic_overview("demo")
    assert "source.md" in overview_out
    assert "synthesis.md" in overview_out
    for name in reserved_names:
        assert name not in overview_out, name
    assert "BAD" not in overview_out
