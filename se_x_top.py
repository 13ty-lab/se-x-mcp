"""Se-X top — terminal dashboard for the Se-X MCP research vault."""

import sys
from dataclasses import dataclass
from pathlib import Path

import anyio
import httpx
from textual.app import App, ComposeResult
from textual.widgets import DataTable, Footer, Header, Static

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "mcp-server"))

import config
from frontmatter import _meta_saved, _read_meta_prefix
from text_utils import _tag_list
from tools_health import search_health
from vault_store import _topic_md_files


@dataclass(frozen=True, slots=True)
class TopicInfo:
    name: str
    files: int
    last_saved: str
    top_tags: tuple[str, ...]


def _radar() -> str:
    try:
        with httpx.Client(timeout=2.0) as client:
            core = client.get(f"{config.SEARXNG_URL}/healthz")
            mcp = client.get(f"http://127.0.0.1:{config.MCP_PORT}/health")
    except httpx.HTTPError as exc:
        return f"SEARCH_HEALTH_DEGRADED: {type(exc).__name__}"
    if core.status_code != 200 or mcp.status_code != 200:
        return f"SEARCH_HEALTH_DEGRADED: core={core.status_code} mcp={mcp.status_code}"
    return search_health()


def _gather(root: Path) -> tuple[list[TopicInfo], str]:
    topics: list[TopicInfo] = []
    if root.is_dir():
        for topic_dir in sorted(root.iterdir()):
            if not topic_dir.is_dir() or topic_dir.name.startswith("."):
                continue
            if topic_dir.name in {"_inbox", "syntheses"}:
                continue
            files = _topic_md_files(topic_dir)
            saved: list[str] = []
            tags: dict[str, int] = {}
            for path in files:
                meta = _read_meta_prefix(path)
                value = _meta_saved(meta, path)
                if value:
                    saved.append(value)
                for tag in _tag_list(meta.get("tags")):
                    tags[tag] = tags.get(tag, 0) + 1
            top = tuple(
                name
                for name, _count in sorted(tags.items(), key=lambda kv: (-kv[1], kv[0]))[:5]
            )
            topics.append(
                TopicInfo(
                    name=topic_dir.name,
                    files=len(files),
                    last_saved=max(saved) if saved else "",
                    top_tags=top,
                )
            )
    return topics, _radar()


class SeXTop(App[None]):
    """Live view of topics, freshness and SearXNG engine health."""

    CSS = """
    #radar {
        height: 3;
        background: $boost;
        padding: 1;
    }
    DataTable {
        height: 1fr;
    }
    """
    BINDINGS = [("r", "refresh", "Refresh"), ("q", "quit", "Quit")]

    def compose(self) -> ComposeResult:
        yield Header()
        yield Static("SEARCH_HEALTH_DEGRADED: probing...", id="radar")
        yield DataTable(id="topics")
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one(DataTable)
        table.add_columns("topic", "files", "last saved", "top tags")
        self.action_refresh()
        self.set_interval(5.0, self._tick)

    async def _tick(self) -> None:
        topics, radar = await anyio.to_thread.run_sync(_gather, config.VAULT_DIR)
        self._render(topics, radar)

    def action_refresh(self) -> None:
        self._render(*_gather(config.VAULT_DIR))

    def _render(self, topics: list[TopicInfo], radar: str) -> None:
        self.query_one("#radar", Static).update(radar)
        table = self.query_one(DataTable)
        table.clear()
        if not topics:
            table.add_row("(none)", "", "", "")
            return
        for topic in topics:
            table.add_row(
                topic.name,
                str(topic.files),
                topic.last_saved,
                ", ".join(topic.top_tags),
            )


if __name__ == "__main__":
    SeXTop().run()
