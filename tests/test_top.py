"""Tests for the se-x top terminal dashboard."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import se_x_top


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


def test_rows_are_built_for_the_table() -> None:
    """Given topic stats, when building rows, then each row matches the four headers."""
    topic = se_x_top.TopicInfo("demo", 2, "2026-12-10", ("mcp", "rss"))
    rows = se_x_top._rows([topic])
    assert len(rows[0]) == len(se_x_top.HEADERS)
    assert rows[0] == ["demo", "2", "2026-12-10", "mcp, rss"]


def test_empty_vault_shows_placeholder_row() -> None:
    """Given no topics, when building rows, then a single placeholder row is returned."""
    assert se_x_top._rows([]) == [["(none)", "", "", ""]]


def test_rearm_restarts_one_shot_timer() -> None:
    """Given a pyTermTk one-shot timer, when rearmed, then start is called again."""

    class FakeTimer:
        def __init__(self) -> None:
            self.calls: list[float] = []

        def start(self, seconds: float) -> None:
            self.calls.append(seconds)

    timer = FakeTimer()
    se_x_top._rearm(timer, 5)
    se_x_top._rearm(timer, 5)

    assert timer.calls == [5, 5]

