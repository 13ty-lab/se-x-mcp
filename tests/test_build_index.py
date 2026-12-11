"""Tests for tools/build_index.py."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import build_index


def test_collect_rows_skips_underscore_dirs_and_no_frontmatter() -> None:
    fixture_root = Path(__file__).resolve().parent / "fixtures" / "vault"
    rows = build_index.collect_rows(fixture_root)

    relpaths = [r["relpath"] for r in rows]
    assert "demo/2026-12-01-demo-a1b2c3d4.md" in relpaths
    assert "demo/2026-12-02-demo-b2c3d4e5.md" in relpaths
    assert "demo/no_frontmatter.md" not in relpaths
    assert "_inbox/skip-me.md" not in relpaths
    assert len(rows) == 2


def test_collect_rows_fields_and_tag_dedupe_sort() -> None:
    fixture_root = Path(__file__).resolve().parent / "fixtures" / "vault"
    rows = build_index.collect_rows(fixture_root)

    by_rel = {r["relpath"]: r for r in rows}
    row_a = by_rel["demo/2026-12-01-demo-a1b2c3d4.md"]
    assert row_a["topic"] == "demo"
    assert row_a["title"] == "Demo A"
    assert row_a["source"] == "https://example.com/a"
    assert row_a["tags"] == "terminal, tui"

    row_b = by_rel["demo/2026-12-02-demo-b2c3d4e5.md"]
    assert row_b["topic"] == "demo"
    assert row_b["title"] == "Demo B"
    assert row_b["source"] == "https://example.com/b"
    assert row_b["tags"] == "cli, terminal, tui"


def test_collect_snapshot_returns_sha_and_mtime_for_demo_files() -> None:
    fixture_root = Path(__file__).resolve().parent / "fixtures" / "vault"
    rows = build_index.collect_snapshot(fixture_root)

    relpaths = [r["relpath"] for r in rows]
    assert "demo/2026-12-01-demo-a1b2c3d4.md" in relpaths
    assert "demo/2026-12-02-demo-b2c3d4e5.md" in relpaths
    assert "_inbox/skip-me.md" not in relpaths
    assert "demo/no_frontmatter.md" in relpaths

    for row in rows:
        assert "relpath" in row
        assert "sha256" in row
        assert "mtime" in row
        assert isinstance(row["sha256"], str)
        assert len(row["sha256"]) == 64
        assert isinstance(row["mtime"], str)
        assert row["mtime"].endswith("Z")
