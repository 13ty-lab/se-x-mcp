"""Source-saving tools: single URL and bounded batch."""

import re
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
    _topic_slug,
    _url_hash,
)
from vault_store import _atomic_write, _find_existing_by_hash, _render_index, _vault


@mcp.tool()
def save_source_to_md(
    url: str,
    topic_slug: str = "general",
    query: str = "",
    tags: list[str] | None = None,
) -> str:
    """Fetch a URL, extract clean markdown, and save it into the vault with YAML frontmatter. Dedup by normalized URL hash."""
    if not _is_http_url(url):
        return "INVALID_URL: only http/https URLs are supported"

    safe_topic = _topic_slug(topic_slug)
    norm_input = _normalize_url(url)
    hash8 = _url_hash(norm_input)

    existing = _find_existing_by_hash(hash8)
    if existing:
        rel = existing.relative_to(_vault()).as_posix()
        return f"ALREADY_SAVED: {rel} (normalized_url={norm_input})"

    try:
        final_url, content_type, html = _fetch_url(url)
    except FetchBlockedError as e:
        return f"FETCH_BLOCKED: {e}"
    except Exception as e:
        return f"FETCH_FAILED: {type(e).__name__}: {e}"

    norm_final = _normalize_url(final_url)
    final_hash = _url_hash(norm_final)
    existing_final = _find_existing_by_hash(final_hash)
    if existing_final:
        rel = existing_final.relative_to(_vault()).as_posix()
        return f"ALREADY_SAVED: {rel} (normalized_url={norm_final})"

    if not _is_html_content_type(content_type):
        return f"FAILED_EXTRACTION: unsupported content-type {content_type!r}"

    body = _extract_markdown(html)
    if not body:
        return "FAILED_EXTRACTION: trafilatura returned no main content"

    title = _extract_title(html, norm_final)
    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    fetched_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    title_slug = _slugify(title, max_len=60, fallback="untitled")
    filename = f"{date_str}-{title_slug}-{final_hash}.md"
    out_path = _vault() / safe_topic / filename

    if out_path.exists():
        rel = out_path.relative_to(_vault()).as_posix()
        return f"ALREADY_SAVED: {rel} (normalized_url={norm_final})"

    fm = {
        "schema": "se-x/v1",
        "title": title,
        "source_url": url.strip(),
        "normalized_url": norm_final,
        "fetched_at": fetched_at,
        "topic": safe_topic,
        "query": query or "",
        "tags": tags if isinstance(tags, list) else [],
    }
    content = _frontmatter(fm) + f"# {title}\n\n{body.strip()}\n"

    try:
        _atomic_write(out_path, content)
        _render_index(out_path.parent)
    except Exception as e:
        return f"SAVE_FAILED: {type(e).__name__}: {e}"

    rel = out_path.relative_to(_vault()).as_posix()
    preview = re.sub(r"\s+", " ", body).strip()[:350]
    return f"SAVED: {rel}\nTitle: {title}\nChars: {len(body)}\nPreview: {preview}"


@mcp.tool()
def save_many(
    urls: list[str],
    topic_slug: str = "general",
    query: str = "",
    tags: list[str] | None = None,
) -> str:
    """Save up to 10 http(s) URLs sequentially; returns per-URL status and totals."""
    urls = urls or []
    total = len(urls)
    if total > 10:
        return f"TOO_MANY_URLS: provide at most 10 URLs (got {total})."

    safe_topic = _topic_slug(topic_slug or "general")
    clean_urls = ["" if url is None else str(url).strip() for url in urls]
    results: list[tuple[str, str, str]] = []

    for url in clean_urls:
        try:
            result = save_source_to_md(
                url,
                topic_slug=safe_topic,
                query=query,
                tags=tags,
            )
        except Exception as e:
            result = f"SAVE_FAILED: {url or '(empty)'}: {e!r}"
        first_line = result.splitlines()[0].strip() if result else "SAVE_FAILED"
        if first_line.startswith("SAVED:"):
            status = "saved"
        elif first_line.startswith("ALREADY_SAVED:"):
            status = "already"
        else:
            status = "failed"
        results.append((url or "(empty)", status, first_line))

    saved = sum(1 for _url, status, _line in results if status == "saved")
    already = sum(1 for _url, status, _line in results if status == "already")
    failed = sum(1 for _url, status, _line in results if status == "failed")
    lines = [
        f"MANY_SAVED ({saved} saved, {already} already, {failed} failed of {total}):"
    ]
    for i, (url, _status, first_line) in enumerate(results, start=1):
        lines.append(f"{i}. {url} -> {first_line}")
    return "\n".join(lines)
