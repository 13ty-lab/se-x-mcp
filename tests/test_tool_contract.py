"""Machine-readable contract for the MCP tool surface."""

import inspect
import sys
from pathlib import Path

import anyio

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp-server"))

import server  # noqa: F401  - registers all tools on the shared mcp instance
from mcp_app import mcp
import tools_health
import tools_read
import tools_save
import tools_search
import tools_vault

EXPECTED_TOOLS = {
    "search_vault": ("query", "topic_slug", "limit", "explain"),
    "search_sources": (
        "query",
        "language",
        "categories",
        "max_results",
        "topic_slug",
        "profile",
        "exclude_domains",
        "recall_scope",
    ),
    "search_health": (),
    "save_source_to_md": ("url", "topic_slug", "query", "tags"),
    "save_many": ("urls", "topic_slug", "query", "tags"),
    "read_url_clean": ("url", "max_chars", "focus_query"),
    "save_research_note": ("topic_slug", "filename", "content", "mode", "query", "sources"),
    "list_topics": (),
    "topic_overview": ("topic_slug",),
}


def test_tool_names_and_parameters_match_contract() -> None:
    """Given registered tools, when inspecting signatures, then the contract is unchanged."""
    found: dict[str, tuple[str, ...]] = {}
    for module in (tools_health, tools_read, tools_save, tools_search, tools_vault):
        for name, fn in vars(module).items():
            if name.startswith("_") or not callable(fn):
                continue
            if getattr(fn, "__module__", None) != module.__name__:
                continue
            found[name] = tuple(inspect.signature(fn).parameters)

    assert found == EXPECTED_TOOLS


def test_registered_tools_match_contract() -> None:
    """Given the MCP registry, when listing tools, then all nine names are registered."""
    tools = anyio.run(mcp.list_tools)
    assert sorted(tool.name for tool in tools) == sorted(EXPECTED_TOOLS)
