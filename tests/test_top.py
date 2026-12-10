"""Tests for the se-x top terminal dashboard."""

import sys
from pathlib import Path

import anyio

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import se_x_top
from textual.widgets import DataTable


def test_gather_reads_topics_from_vault(tmp_path: Path, monkeypatch) -> None:
    """Given one saved note, when gathering, then the topic stats are returned."""
    vault = tmp_path / "vault"
    topic = vault / "mcp"
    topic.mkdir(parents=True)
    (vault / "_inbox").mkdir()
    (topic / "2026-12-10-mcp-a1b2c3d4.md").write_text(
        "---\n"
        "title: MCP notes\n"
        "fetched_at: 2026-12-10T10:00:00Z\n"
        "tags: [mcp]\n"
        "---\n"
        "\n"
        "content\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        se_x_top, "_radar", lambda: "SEARCH_HEALTH_OK: healthz=200 results=1"
    )

    topics, radar = se_x_top._gather(vault)

    assert len(topics) == 1
    assert topics[0].name == "mcp"
    assert topics[0].files == 1
    assert topics[0].top_tags == ("mcp",)
    assert radar.startswith("SEARCH_HEALTH_OK:")


def test_app_renders_topic_rows(monkeypatch) -> None:
    """Given gathered topics, when the app mounts, then the table shows them."""
    monkeypatch.setattr(
        se_x_top,
        "_gather",
        lambda root: (
            [se_x_top.TopicInfo("demo", 2, "2026-12-10", ("mcp",))],
            "SEARCH_HEALTH_OK: healthz=200 results=1",
        ),
    )

    async def scenario() -> None:
        app = se_x_top.SeXTop()
        async with app.run_test(size=(100, 40)) as pilot:
            await pilot.pause()
            table = app.query_one(DataTable)
            assert table.row_count == 1
            assert "demo" in str(table.get_row_at(0))
            assert "SEARCH_HEALTH_OK" in str(app.query_one("#radar").render())

    anyio.run(scenario)
