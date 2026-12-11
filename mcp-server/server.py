"""Se-X MCP entry point.

This module is the composition root: it re-exports helpers for backwards
compatibility, registers every tool and serves the health route.
"""

import urllib.request
from starlette.responses import JSONResponse

import config
from fetcher import (
    _decode_http_bytes,
    _extract_markdown,
    _extract_title,
    _fetch_url,
    _is_html_content_type,
)
from frontmatter import (
    _frontmatter_diagnostic,
    _line_break_len,
    _line_end,
    _meta_saved,
    _meta_source,
    _mtime_iso,
    _parse_frontmatter,
    _read_frontmatter,
    _read_frontmatter_title,
    _read_meta_prefix,
    _split_frontmatter_text,
)
from mcp_app import mcp
from text_utils import (
    _clean_markdown,
    _frontmatter,
    _is_http_url,
    _md_cell,
    _md_link_title,
    _normalize_url,
    _slugify,
    _snippet,
    _stem_count,
    _tag_list,
    _tags_text,
    _tokens,
    _topic_slug,
    _url_hash,
)
from vault_store import (
    _VAULT_TEMP_SUFFIXES,
    _atomic_create,
    _atomic_write,
    _find_existing_by_hash,
    _fsync_directory,
    _render_index,
    _topic_md_files,
    _vault,
    is_vault_document,
)

# Importing the tool modules registers their tools on the shared mcp instance.
from tools_health import search_health  # noqa: F401
from tools_read import read_url_clean, save_research_note  # noqa: F401
from tools_save import save_many, save_source_to_md  # noqa: F401
from tools_search import search_sources, search_vault  # noqa: F401
from tools_vault import list_topics, topic_overview  # noqa: F401

# Re-exported configuration (kept for existing clients and tests).
SEARXNG_URL = config.SEARXNG_URL
VAULT_DIR = config.VAULT_DIR
MAX_FETCH_BYTES = config.MAX_FETCH_BYTES
FETCH_TIMEOUT = config.FETCH_TIMEOUT
MCP_HOST = config.MCP_HOST
MCP_PORT = config.MCP_PORT
USER_AGENT = config.USER_AGENT
DROP_QUERY_EXACT = config.DROP_QUERY_EXACT


@mcp.custom_route("/health", methods=["GET"])
async def health(_request):
    tools = await mcp.list_tools()
    searxng_ok = False
    try:
        with urllib.request.urlopen(
            f"{config.SEARXNG_URL.rstrip('/')}/healthz", timeout=1
        ) as resp:
            searxng_ok = resp.status == 200
    except (OSError, ValueError):
        searxng_ok = False
    ssrf_bypass = bool(config.SSRF_ALLOW_PRIVATE)
    return JSONResponse(
        {
            "status": "ok",
            "searxng_url": config.SEARXNG_URL,
            "vault": str(config.VAULT_DIR),
            "ssrf_guard": not ssrf_bypass,
            "ssrf_private_fetch_override": ssrf_bypass,
            "product": "Se-X MCP",
            "searxng_ok": searxng_ok,
            "tool_count": len(tools),
        }
    )


if __name__ == "__main__":
    if config.SSRF_ALLOW_PRIVATE:
        print(
            "WARNING: SE_X_ALLOW_PRIVATE_FETCH=1 disables SSRF private-address guard. "
            "Use only for local debugging and revert to 0.",
            flush=True,
        )
    mcp.run(transport="streamable-http")
