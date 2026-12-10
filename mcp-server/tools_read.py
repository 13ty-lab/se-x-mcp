"""One-off URL preview and synthesis-note tools."""

from datetime import datetime, timezone

from fetcher import (
    FetchBlockedError,
    _extract_markdown,
    _extract_title,
    _fetch_url,
    _is_html_content_type,
)
from mcp_app import mcp
from text_utils import (
    _frontmatter,
    _is_http_url,
    _normalize_url,
    _slugify,
    _snippet,
    _stem_count,
    _tokens,
    _topic_slug,
)
from vault_store import _atomic_write, _render_index, _vault


def _focused_text(body: str, focus_query: str, limit: int) -> str:
    terms = _tokens(focus_query)
    if not terms:
        return body[:limit]
    parts: list[str] = []
    used = 0
    for term in terms:
        remaining = max(1, min(limit - used, 280))
        piece = _snippet(body, [term], max_len=remaining)
        if not piece or piece in parts:
            continue
        parts.append(piece)
        used += len(piece) + 2
        if used >= limit:
            break
    return "\n\n".join(parts)[:limit] if parts else body[:limit]


@mcp.tool()
def read_url_clean(url: str, max_chars: int = 12000, focus_query: str = "") -> str:
    """Fetch a URL and return cleaned markdown content without saving to vault."""
    if not _is_http_url(url):
        return "INVALID_URL: only http/https URLs are supported"
    try:
        limit = max(1, int(max_chars))
    except Exception:
        limit = 12000

    try:
        final_url, content_type, html = _fetch_url(url)
    except FetchBlockedError as e:
        return f"FETCH_BLOCKED: {e}"
    except Exception as e:
        return f"FETCH_FAILED: {type(e).__name__}: {e}"

    if not _is_html_content_type(content_type):
        return f"FAILED_EXTRACTION: unsupported content-type {content_type!r}"

    body = _extract_markdown(html)
    if not body:
        return "FAILED_EXTRACTION: trafilatura returned no main content"

    title = _extract_title(html, _normalize_url(final_url))
    header = f"# {title}\n\nSource: {final_url}\n\n"
    selected = _focused_text(body, focus_query, max(1, limit - len(header))) if focus_query else body
    text = header + selected.strip()
    if len(text) > limit:
        return (
            text[:limit].rstrip()
            + "\n\n...[TRUNCATED — use save_source_to_md to store full file]"
        )
    return text


@mcp.tool()
def save_research_note(
    topic_slug: str,
    filename: str,
    content: str,
    mode: str = "overwrite",
    query: str = "",
    sources: list[str] | None = None,
) -> str:
    """Save a synthesis/research note into the vault. Modes: overwrite, append, create."""
    safe_topic = _topic_slug(topic_slug)
    raw_name = (filename or "").strip()
    if raw_name.lower().endswith(".md"):
        raw_name = raw_name[:-3]
    name_slug = _slugify(raw_name, max_len=60, fallback="note")
    out_name = f"{name_slug}.md"

    out_path = _vault() / safe_topic / out_name
    mode_norm = (mode or "overwrite").strip().lower()
    if mode_norm not in {"overwrite", "append", "create"}:
        return "INVALID_MODE: use overwrite|append|create"

    if mode_norm == "create" and out_path.exists():
        rel = out_path.relative_to(_vault()).as_posix()
        return f"NOTE_EXISTS: {rel}"

    created_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    fm = {
        "schema": "se-x/v1",
        "title": filename.strip() or name_slug,
        "topic": safe_topic,
        "created_at": created_at,
        "query": query or "",
        "sources": sources if isinstance(sources, list) else [],
        "kind": "synthesis",
    }

    body = (content or "").rstrip() + "\n"

    try:
        if mode_norm == "append" and out_path.exists():
            existing = out_path.read_text(encoding="utf-8", errors="replace")
            if existing and not existing.endswith("\n"):
                existing += "\n"
            new_content = existing + "\n" + body
            _atomic_write(out_path, new_content)
        else:
            new_content = _frontmatter(fm) + body
            _atomic_write(out_path, new_content)
        _render_index(out_path.parent)
    except Exception as e:
        return f"SAVE_FAILED: {type(e).__name__}: {e}"

    rel = out_path.relative_to(_vault()).as_posix()
    size = out_path.stat().st_size
    return f"NOTE_SAVED: {rel} (mode={mode_norm}, bytes={size})"
