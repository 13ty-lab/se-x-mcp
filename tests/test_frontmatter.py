import logging
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp-server"))

import config
import server


def _write(tmp_path: Path, name: str, text: str) -> Path:
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def _frontmatter_with_long_title(pad: int = 2000) -> tuple[str, str]:
    title = "Long Title " + "x" * pad
    fm = (
        "---\n"
        f"title: {title}\n"
        "query: some query here\n"
        "kind: source\n"
        "created_at: 2026-01-01T00:00:00Z\n"
        "fetched_at: 2026-01-02T00:00:00Z\n"
        "saved: true\n"
        "topic: general\n"
        "normalized_url: https://example.com/path\n"
        "source_url: https://example.com/orig\n"
        "tags: general\n"
        "---\n"
    )
    return title, fm


def test_long_frontmatter(tmp_path: Path) -> None:
    """Full frontmatter with 100 sources + long fields is parsed past 1500 bytes."""
    title, _ = _frontmatter_with_long_title()
    sources_lines = "\n".join(f"  - https://example.com/source-{i}" for i in range(100))
    fm = (
        "---\n"
        f"title: {title}\n"
        "query: some query here\n"
        "kind: source\n"
        "created_at: 2026-01-01T00:00:00Z\n"
        "fetched_at: 2026-01-02T00:00:00Z\n"
        "saved: true\n"
        "topic: general\n"
        "normalized_url: https://example.com/path\n"
        "source_url: https://example.com/orig\n"
        "tags: general\n"
        "sources:\n"
        f"{sources_lines}\n"
        "---\n"
    )
    md = fm + "\n# Body\n\n" + ("body " * 2000)
    path = _write(tmp_path, "long.md", md)

    assert len(fm.encode("utf-8")) > 1500
    meta = server._read_meta_prefix(path)

    assert meta.get("title") == title
    assert meta.get("query") == "some query here"
    assert meta.get("kind") == "source"
    assert str(meta.get("created_at")).startswith(
        "2026-01-01 00:00:00"
    ) or "2026-01-01" in str(meta.get("created_at"))
    assert str(meta.get("fetched_at")).startswith(
        "2026-01-02 00:00:00"
    ) or "2026-01-02" in str(meta.get("fetched_at"))
    assert meta.get("saved") is True
    assert meta.get("topic") == "general"
    assert meta.get("normalized_url") == "https://example.com/path"
    assert meta.get("source_url") == "https://example.com/orig"
    assert isinstance(meta.get("sources"), list)
    assert len(meta["sources"]) == 100
    assert meta["sources"][0] == "https://example.com/source-0"
    assert meta["sources"][-1] == "https://example.com/source-99"


def test_full_scan_to_closing(tmp_path: Path) -> None:
    """_read_meta_prefix scans the whole frontmatter to find a far closing ---."""
    title, fm = _frontmatter_with_long_title(pad=2500)
    md = fm + "# body\n"
    path = _write(tmp_path, "far.md", md)

    pause = md.index("\n---\n", 4)
    assert pause > 1500, (
        "test precondition: closing delimiter must be beyond 1500 bytes"
    )

    meta = server._read_meta_prefix(path)
    assert isinstance(meta, dict)
    assert meta.get("title") == title
    assert meta.get("query") == "some query here"


def test_malformed(tmp_path: Path) -> None:
    """No opening / no closing / malformed YAML are handled safely without silent strip."""
    # No opening delimiter
    no_open = "# just body\nno frontmatter here"
    meta, body = server._parse_frontmatter(no_open)
    assert meta == {}
    assert body == no_open

    # No closing delimiter
    no_close = "---\ntitle: test\n# body continues\n"
    meta, body = server._parse_frontmatter(no_close)
    assert meta == {}
    assert body == no_close

    # Malformed YAML must not silently strip frontmatter and pretend it is plain body
    bad_yaml = "---\nkey: [unclosed\n---\n# body\n"
    meta, body = server._parse_frontmatter(bad_yaml)
    assert meta == {}
    assert body == bad_yaml

    # _read_meta_prefix safe behavior (no crash) on malformed file
    bad_path = _write(tmp_path, "bad.md", bad_yaml)
    assert server._read_meta_prefix(bad_path) == {}


def test_sources_list100(tmp_path: Path) -> None:
    """A 100-item sources list round-trips through the shared reader."""
    sources_lines = "\n".join(f"  - item-{i}" for i in range(100))
    md = (
        "---\n"
        "title: src100\n"
        "query: q\n"
        "kind: source\n"
        "sources:\n"
        f"{sources_lines}\n"
        "---\n\nbody\n"
    )
    path = _write(tmp_path, "sources.md", md)

    meta, _body = server._parse_frontmatter(md)
    assert meta.get("title") == "src100"
    assert isinstance(meta.get("sources"), list)
    assert len(meta["sources"]) == 100

    meta2 = server._read_meta_prefix(path)
    assert isinstance(meta2.get("sources"), list)
    assert len(meta2["sources"]) == 100


def test_closing_after_1500(tmp_path: Path) -> None:
    """A closing --- that appears after byte 1500 is still located."""
    title = "Closing Test " + "y" * 2000
    md = f"---\ntitle: {title}\nquery: q\nkind: source\n---\n\n# body\n" + ("z" * 4000)
    path = _write(tmp_path, "closing.md", md)

    assert md.index("\n---\n", 4) > 1500
    meta = server._read_meta_prefix(path)
    assert meta.get("title") == title
    assert meta.get("kind") == "source"


def test_fields_preserved(tmp_path: Path) -> None:
    """All documented fields are preserved exactly."""
    md = (
        "---\n"
        "title: My Article\n"
        "query: search terms\n"
        "kind: source\n"
        "created_at: 2026-03-15T10:30:00Z\n"
        "fetched_at: 2026-03-15T11:00:00Z\n"
        "saved: true\n"
        "topic: python\n"
        "normalized_url: https://example.com/articles/1\n"
        "source_url: https://original.source/article\n"
        "tags:\n"
        "  - python\n"
        "  - coding\n"
        "---\n"
        "# body content\n"
    )
    path = _write(tmp_path, "fields.md", md)

    for meta in (server._parse_frontmatter(md)[0], server._read_meta_prefix(path)):
        assert meta.get("title") == "My Article"
        assert meta.get("query") == "search terms"
        assert meta.get("kind") == "source"
        # created_at/fetched_at are parsed as datetime by PyYAML; check content
        c1 = str(meta.get("created_at"))
        c2 = str(meta.get("fetched_at"))
        assert "2026-03-15" in c1 and "10:30:00" in c1
        assert "2026-03-15" in c2 and "11:00:00" in c2
        assert meta.get("saved") is True
        assert meta.get("topic") == "python"
        assert meta.get("normalized_url") == "https://example.com/articles/1"
        assert meta.get("source_url") == "https://original.source/article"
        assert meta.get("tags") == ["python", "coding"]


def test_body_not_scanned(tmp_path: Path) -> None:
    """_read_meta_prefix reads only frontmatter, never body content."""
    md = (
        "---\n"
        "title: FRONT_TITLE\n"
        "kind: source\n"
        "---\n"
        "# body\n"
        "title: BODY_TITLE_SHOULD_NOT_WIN\n"
        "kind: synthesis\n" + ("payload " * 3000)
    )
    path = _write(tmp_path, "body.md", md)

    meta = server._read_meta_prefix(path)
    assert meta.get("title") == "FRONT_TITLE"
    assert meta.get("kind") == "source"
    assert "body" not in meta


def test_malformed_diagnostic(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """Malformed YAML emits a diagnostic warning and safe result (not silent)."""
    bad_yaml = "---\nkey: [unclosed\n---\n# body\n"
    with caplog.at_level(logging.WARNING):
        meta, body = server._parse_frontmatter(bad_yaml)

    assert meta == {}
    assert body == bad_yaml  # not silently stripped
    assert any(
        "frontmatter" in rec.message.lower() or "yaml" in rec.message.lower()
        for rec in caplog.records
    ), "malformed YAML should emit a diagnostic"


def test_crlf_preserved(tmp_path: Path) -> None:
    """Existing CRLF handling is preserved (no crash, no body leakage)."""
    crlf = b"---\r\nkind: synthesis\r\n---\r\n\r\nbody\r\n"
    path = tmp_path / "crlf.md"
    path.write_bytes(crlf)

    # Text-mode read (universal newlines) parses frontmatter correctly.
    text = path.read_text(encoding="utf-8")
    meta, body = server._parse_frontmatter(text)
    assert meta.get("kind") == "synthesis"
    assert "body" in body

    # Binary prefix reader must not crash or leak body.
    meta_prefix = server._read_meta_prefix(path)
    assert isinstance(meta_prefix, dict)
    assert meta_prefix.get("kind") == "synthesis"


@pytest.mark.parametrize("nl", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
def test_crlf_cr_lf(nl: str) -> None:
    """Given LF/CRLF/CR frontmatter, when scanning, then frontmatter and body are sliced correctly."""
    body = "crlf-probe" + nl + "a\r\nb\rc\nd"
    md = (
        "---"
        + nl
        + "kind: source"
        + nl
        + "title: CRLF CR LF Probe"
        + nl
        + "---"
        + nl
        + body
    )

    fm, parsed_body, has_frontmatter = server._split_frontmatter_text(md)

    assert has_frontmatter is True
    assert "kind: source" in fm
    assert "title: CRLF CR LF Probe" in fm
    assert parsed_body == body


@pytest.mark.parametrize("nl", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
def test_frontmatter_delimiters_support_lf_crlf_cr(nl: str) -> None:
    """Given opening/closing delimiters with LF/CRLF/CR, when scanning, then content is split."""
    md = "---" + nl + "kind: source" + nl + "---" + nl + "body"

    fm, body, has_frontmatter = server._split_frontmatter_text(md)

    assert has_frontmatter is True
    assert fm == "kind: source"
    assert body == "body"


@pytest.mark.parametrize("nl", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
def test_parse_frontmatter_supports_lf_crlf_cr(nl: str) -> None:
    """Given raw frontmatter with LF/CRLF/CR, when parsing, then metadata and body are preserved."""
    md = (
        "---"
        + nl
        + "kind: source"
        + nl
        + "title: CRLF CR LF Probe"
        + nl
        + "---"
        + nl
        + "crlf-probe"
        + nl
        + "second line"
    )

    meta, body = server._parse_frontmatter(md)

    assert meta["kind"] == "source"
    assert meta["title"] == "CRLF CR LF Probe"
    assert body == "crlf-probe" + nl + "second line"


@pytest.mark.parametrize("nl", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
def test_read_meta_prefix_supports_lf_crlf_cr(tmp_path: Path, nl: str) -> None:
    """Given raw LF/CRLF/CR frontmatter, when reading metadata, then all fields are returned."""
    path = tmp_path / "probe.md"
    path.write_bytes(
        (
            "---"
            + nl
            + "kind: source"
            + nl
            + "title: CRLF CR LF Probe"
            + nl
            + "---"
            + nl
            + "body should not leak"
        ).encode("utf-8")
    )

    meta = server._read_meta_prefix(path)

    assert meta["kind"] == "source"
    assert meta["title"] == "CRLF CR LF Probe"
    assert "body should not leak" not in str(meta)


@pytest.mark.parametrize("nl", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
def test_long_sources_not_capped_with_lf_crlf_cr(tmp_path: Path, nl: str) -> None:
    """Given a long sources list with LF/CRLF/CR, when reading, then no entries are dropped."""
    sources = [f"https://example.com/{i}" for i in range(200)]
    sources_line = "sources: [" + ", ".join(sources) + "]"
    md = nl.join(["---", "kind: source", sources_line, "---", "body"])
    path = tmp_path / "sources.md"
    path.write_bytes(md.encode("utf-8"))

    parsed_meta, _ = server._parse_frontmatter(md)
    prefix_meta = server._read_meta_prefix(path)

    assert parsed_meta["sources"] == sources
    assert prefix_meta["sources"] == sources


@pytest.mark.parametrize("nl", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
def test_read_frontmatter_title_supports_lf_crlf_cr(tmp_path: Path, nl: str) -> None:
    """Given raw LF/CRLF/CR frontmatter, when reading title, then title is returned."""
    path = tmp_path / "title.md"
    path.write_bytes(
        ("---" + nl + "title: CRLF CR LF Probe" + nl + "---" + nl + "body").encode(
            "utf-8"
        )
    )

    assert server._read_frontmatter_title(path) == "CRLF CR LF Probe"


@pytest.mark.parametrize("nl", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
def test_render_index_supports_lf_crlf_cr(tmp_path: Path, nl: str) -> None:
    """Given raw LF/CRLF/CR notes, when rendering index, then metadata renders."""
    topic_dir = tmp_path / "general"
    topic_dir.mkdir()
    (topic_dir / "probe.md").write_bytes(
        (
            "---"
            + nl
            + "kind: source"
            + nl
            + "title: CRLF CR LF Probe"
            + nl
            + "source_url: https://example.com/probe"
            + nl
            + "---"
            + nl
            + "crlf-probe"
        ).encode("utf-8")
    )

    server._render_index(topic_dir)

    index = (topic_dir / "_index.md").read_text(encoding="utf-8")
    assert "CRLF CR LF Probe" in index
    assert "https://example.com/probe" in index


@pytest.mark.parametrize("nl", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
def test_list_topics_supports_lf_crlf_cr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nl: str
) -> None:
    """Given raw LF/CRLF/CR notes, when listing topics, then saved metadata and tags are shown."""
    vault = tmp_path / "vault"
    topic_dir = vault / "general"
    topic_dir.mkdir(parents=True)
    (topic_dir / "probe.md").write_bytes(
        (
            "---"
            + nl
            + "kind: source"
            + nl
            + "title: CRLF CR LF Probe"
            + nl
            + 'fetched_at: "2026-01-01T00:00:00Z"'
            + nl
            + "tags: [crlf-tag]"
            + nl
            + "---"
            + nl
            + "body"
        ).encode("utf-8")
    )
    monkeypatch.setattr(config, "VAULT_DIR", vault)

    output = server.list_topics()

    assert "- general | 1 | 2026-01-01T00:00:00Z | crlf-tag" in output


@pytest.mark.parametrize("nl", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
def test_search_vault_supports_lf_crlf_cr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, nl: str
) -> None:
    """Given raw LF/CRLF/CR notes, when searching vault, then body and metadata match."""
    vault = tmp_path / "vault"
    topic_dir = vault / "general"
    topic_dir.mkdir(parents=True)
    (topic_dir / "probe.md").write_bytes(
        (
            "---"
            + nl
            + "kind: source"
            + nl
            + "title: CRLF CR LF Probe"
            + nl
            + "source_url: https://example.com/probe"
            + nl
            + "---"
            + nl
            + "crlf-probe body"
        ).encode("utf-8")
    )
    monkeypatch.setattr(config, "VAULT_DIR", vault)

    output = server.search_vault("crlf-probe", topic_slug="general", limit=10)

    assert "Vault results" in output
    assert "CRLF CR LF Probe" in output
    assert "crlf-probe body" in output


@pytest.mark.parametrize("nl", ["\n", "\r\n", "\r"], ids=["lf", "crlf", "cr"])
def test_malformed_closing_spaces_rejected(tmp_path: Path, nl: str) -> None:
    """Given `---   ` closing delimiter, when scanning, then frontmatter is not accepted."""
    malformed_close = "---" + nl + "kind: source" + nl + "---   " + nl + "body"
    malformed_open = "---   " + nl + "kind: source" + nl + "---" + nl + "body"

    _close_fm, _close_body, close_has = server._split_frontmatter_text(malformed_close)
    _open_fm, _open_body, open_has = server._split_frontmatter_text(malformed_open)

    assert close_has is False
    assert server._parse_frontmatter(malformed_close) == ({}, malformed_close)
    assert open_has is False
    assert server._parse_frontmatter(malformed_open) == ({}, malformed_open)

    probe = tmp_path / "malformed-close.md"
    probe.write_bytes(malformed_close.encode("utf-8"))
    assert server._read_meta_prefix(probe) == {}


def test_shared_frontmatter_reader(tmp_path: Path) -> None:
    """Given one CRLF document, when reading frontmatter, then all readers share metadata."""
    raw = (
        "---\r\n"
        "title: Shared Reader\r\n"
        "kind: source\r\n"
        "source_url: https://example.com/shared\r\n"
        "query: shared query\r\n"
        "---\r\n"
        "body\r\n"
    )
    path = tmp_path / "shared.md"
    path.write_bytes(raw.encode("utf-8"))

    parsed_meta, parsed_body = server._parse_frontmatter(raw)
    read_meta, read_raw = server._read_frontmatter(path)

    assert read_meta == parsed_meta
    assert read_raw == raw
    assert parsed_body == "body\r\n"
    assert server._read_meta_prefix(path) == parsed_meta
    assert server._read_frontmatter_title(path) == "Shared Reader"

    topic_dir = tmp_path / "general"
    topic_dir.mkdir()
    doc_path = topic_dir / "shared.md"
    doc_path.write_bytes(raw.encode("utf-8"))
    server._render_index(topic_dir)
    index = (topic_dir / "_index.md").read_text(encoding="utf-8")
    assert "Shared Reader" in index
    assert "https://example.com/shared" in index


def test_oserror_diagnostic(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    """Given an unreadable note, when reading metadata, then OSError is diagnosed."""
    missing = tmp_path / "missing.md"

    with caplog.at_level(logging.WARNING):
        assert server._read_meta_prefix(missing) == {}

    diagnostic = caplog.text
    assert "OSError" in diagnostic
    assert str(missing) in diagnostic
    assert "reason" in diagnostic


def test_oserror(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Given open raises OSError, when reading title, then fallback is diagnosed."""
    path = tmp_path / "unreadable.md"

    def _raise_oserror(*args: object, **kwargs: object) -> object:
        raise OSError("injected read failure")

    monkeypatch.setattr(Path, "open", _raise_oserror)

    with caplog.at_level(logging.WARNING):
        assert server._read_frontmatter_title(path) == path.name

    diagnostic = caplog.text
    assert "OSError" in diagnostic
    assert str(path) in diagnostic
    assert "injected read failure" in diagnostic
    assert "reason" in diagnostic


def test_mtime_oserror_diagnostic(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """Given stat raises OSError, when reading mtime, then fallback is diagnosed."""
    missing = tmp_path / "missing.md"

    with caplog.at_level(logging.WARNING):
        assert server._mtime_iso(missing) == ""

    diagnostic = caplog.text
    assert "OSError" in diagnostic
    assert str(missing) in diagnostic
    assert "reason" in diagnostic
    assert "message" in diagnostic


def test_new_note_carries_schema_version(tmp_path: Path, monkeypatch) -> None:
    """Given a synthesis save, when reading its frontmatter, then schema v1 is present."""
    vault = tmp_path / "vault"
    monkeypatch.setattr(config, "VAULT_DIR", vault)

    result = server.save_research_note("demo", "plan", "content", mode="create")
    output = (vault / "demo" / "plan.md").read_text(encoding="utf-8")

    assert result.startswith("NOTE_SAVED:")
    meta, _body = server._parse_frontmatter(output)
    assert meta["schema"] == "se-x/v1"

