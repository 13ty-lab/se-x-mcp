"""Se-X top — terminal dashboard for the Se-X MCP research vault (pyTermTk)."""

import sys
import threading
from dataclasses import dataclass
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "mcp-server"))

import config
from frontmatter import _meta_saved, _read_meta_prefix
from text_utils import _tag_list
from tools_health import search_health
from vault_store import _topic_md_files

HEADERS = ("topic", "files", "last saved", "top tags")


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


def _rows(topics: list[TopicInfo]) -> list[list[str]]:
    if not topics:
        return [["(none)", "", "", ""]]
    return [
        [topic.name, str(topic.files), topic.last_saved, ", ".join(topic.top_tags)]
        for topic in topics
    ]


def _rearm(timer, seconds: float) -> None:
    timer.start(seconds)


def make_app():
    """Build the pyTermTk app class; imported lazily so tests never touch the terminal."""
    import TermTk as ttk

    class SeXTop(ttk.TTk):
        """Live view of topics, freshness and SearXNG engine health."""

        def __init__(self, *args, **kwargs) -> None:
            super().__init__(*args, **kwargs)
            self._pending: tuple[list[TopicInfo], str] | None = None
            ttk.TTkLabel(
                parent=self, pos=(0, 0), text="Se-X MCP — topics (r=refresh, q=quit)"
            )
            self._radar_label = ttk.TTkLabel(
                parent=self, pos=(0, 1), text="SEARCH_HEALTH_DEGRADED: probing..."
            )
            self._model = ttk.TTkTableModelList(data=[], header=list(HEADERS))
            ttk.TTkTable(
                parent=self,
                pos=(0, 2),
                size=(max(20, self.width()), max(5, self.height() - 3)),
                tableModel=self._model,
            )

            self._apply_timer = ttk.TTkTimer()
            self._apply_timer.timeout.connect(self._on_apply_tick)
            _rearm(self._apply_timer, 0.25)

            self._refresh_timer = ttk.TTkTimer()
            self._refresh_timer.timeout.connect(self._on_refresh_tick)
            _rearm(self._refresh_timer, 5)
            self._start_worker()

        def keyEvent(self, evt) -> bool:
            if evt.key == "r":
                self._start_worker()
                return True
            if evt.key == "q":
                self.quit()
                return True
            return super().keyEvent(evt)

        def _start_worker(self) -> None:
            threading.Thread(target=self._worker, daemon=True).start()

        def _worker(self) -> None:
            self._pending = _gather(config.VAULT_DIR)

        def _on_apply_tick(self) -> None:
            _rearm(self._apply_timer, 0.25)
            self._apply_pending()

        def _on_refresh_tick(self) -> None:
            _rearm(self._refresh_timer, 5)
            self._start_worker()

        def _apply_pending(self) -> None:
            if self._pending is None:
                return
            topics, radar = self._pending
            self._pending = None
            self._model.setModelList(_rows(topics))
            self._radar_label.setText(radar)

    return SeXTop


if __name__ == "__main__":
    make_app()(title="Se-X MCP — top").mainloop()
