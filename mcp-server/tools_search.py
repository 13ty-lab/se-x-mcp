"""Search tools: local vault search and SearXNG source discovery."""

import re
from urllib.parse import urlsplit

import httpx

import config
from frontmatter import _parse_frontmatter, _read_frontmatter_title
from mcp_app import mcp
from text_utils import (
    _normalize_url,
    _snippet,
    _stem_count,
    _tags_text,
    _tokens,
    _topic_slug,
)
from vault_store import _vault

_PROFILES = {
    "general": {"language": "all", "categories": "general"},
    "news": {"language": "all", "categories": "news"},
    "docs": {"language": "all", "categories": "general"},
    "academic": {"language": "all", "categories": "science"},
    "pl": {"language": "pl", "categories": "general"},
}


def _related_in_vault(query: str, topic_slug: str | None, limit: int = 5) -> list[str]:
    terms = _tokens(query)
    if not terms:
        return []
    root = _vault()
    current = _topic_slug(topic_slug) if topic_slug else None
    scored: list[tuple[int, str, str]] = []
    for topic_dir in sorted(root.iterdir()):
        if not topic_dir.is_dir() or topic_dir.name.startswith("."):
            continue
        if topic_dir.name in {"_inbox", "syntheses"} or topic_dir.name == current:
            continue
        for path in sorted(topic_dir.glob("*.md")):
            if path.name in {"_index.md", "INDEX.md", "README.md"}:
                continue
            try:
                raw = path.read_text(encoding="utf-8")
            except OSError:
                continue
            meta, _body = _parse_frontmatter(raw)
            title = str(meta.get("title") or path.name)
            tags = _tags_text(meta.get("tags")).lower()
            score = sum(
                _stem_count(term, title.lower()) * 2 + _stem_count(term, tags)
                for term in terms
            )
            if score:
                scored.append((score, path.relative_to(root).as_posix(), title))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [f"- {rel} | {title}" for _score, rel, title in scored[:limit]]


@mcp.tool()
def search_vault(
    query: str,
    topic_slug: str | None = None,
    limit: int = 10,
    explain: bool = False,
) -> str:
    """Search vault Markdown; explain=True adds a visible score breakdown per result."""
    query = (query or "").strip()
    if not query:
        return "QUERY_REQUIRED: provide a search query."
    try:
        max_results = max(1, min(int(limit), 50))
    except (TypeError, ValueError):
        max_results = 10
    terms = _tokens(query)
    query_lower = query.lower()
    safe_topic = _topic_slug(topic_slug) if topic_slug and topic_slug.strip() else None
    root = _vault()
    base = root / safe_topic if safe_topic else root
    scope = safe_topic or "all topics"
    if safe_topic:
        if not base.is_dir():
            return f"NO_TOPIC: vault/{safe_topic}/ does not exist."
        files = sorted(base.glob("*.md"))
    else:
        files = sorted(root.glob("*/*.md"))

    scored: list[tuple[int, str, list[str], str, dict, str, list[str]]] = []
    scanned = 0
    for path in files:
        if path.name in {"_index.md", "INDEX.md", "README.md"}:
            continue
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError:
            continue
        scanned += 1
        meta, body = _parse_frontmatter(raw)
        rel = path.relative_to(root).as_posix()
        topic = path.parent.name
        title = str(meta.get("title") or path.name)
        tags = _tags_text(meta.get("tags"))
        source = str(
            meta.get("source_url")
            or meta.get("normalized_url")
            or meta.get("kind")
            or ""
        )
        saved = str(meta.get("fetched_at") or meta.get("created_at") or "")
        query_field = str(meta.get("query") or "").lower()
        kind = str(meta.get("kind") or "source").lower()
        title_l = title.lower()
        body_l = body.lower()
        tag_l = tags.lower()
        full_l = f"{title_l}\n{query_field}\n{kind}\n{tag_l}\n{body_l}"

        score = 0
        reasons: list[str] = []
        if query_lower in title_l:
            score += 12
            reasons.append("phrase in title (+12)")
        if query_lower in body_l:
            score += 8
            reasons.append("phrase in body (+8)")
        if query_lower in tag_l:
            score += 3
            reasons.append("phrase in tags (+3)")
        for term in terms:
            for points, label, field in (
                (4, "term in title", title_l),
                (3, "term in tags", tag_l),
                (2, "term in query field", query_field),
                (1, "term in kind", kind),
            ):
                if _stem_count(term, field):
                    score += points
                    reasons.append(f"{label}: {term!r} (+{points})")
            body_points = min(_stem_count(term, body_l), 5)
            if body_points:
                score += body_points
                reasons.append(f"term in body: {term!r} (+{body_points})")
        if not terms and query_lower in full_l:
            score += 1
            reasons.append("phrase in metadata (+1)")
        if score <= 0:
            continue

        detail = [f"Title: {title}", f"Path: {rel}", f"Topic: {topic}"]
        if kind:
            detail.append(f"Kind: {kind}")
        if source:
            detail.append(f"Source: {source}")
        if saved:
            detail.append(f"Saved: {saved}")
        if tags:
            detail.append(f"Tags: {tags}")
        snippet = _snippet(body, terms + [query_lower], max_len=280)
        if snippet:
            detail.append(f"Snippet: {snippet}")
        scored.append((score, saved or "", detail, rel, meta, body, reasons))

    scored.sort(key=lambda item: (item[0], item[1], item[2][1]), reverse=True)
    total = len(scored)
    shown = scored[:max_results]

    if not shown:
        hint = (
            f"No saved vault notes match query={query!r}"
            + (f" in topic={safe_topic!r}." if safe_topic else ".")
            + " Check search_sources + save_source_to_md to add sources, "
            + "or save_research_note for synthesis notes."
        )
        return "NO_VAULT_MATCHES: " + hint

    lines = [
        f"Vault results: {len(shown)} shown of {total} matching; "
        f"{scanned} scanned; query={query!r}; scope={scope}"
    ]
    for i, (score, _saved, detail, _rel, _meta, _body, reasons) in enumerate(shown, start=1):
        lines.append("")
        lines.append(f"{i}. {detail[0].removeprefix('Title: ')}")
        for item in detail[1:]:
            lines.append("   " + item)
        if explain:
            shown_reasons = reasons[:8]
            omitted = len(reasons) - len(shown_reasons)
            suffix = f" (+{omitted} more)" if omitted else ""
            lines.append(f"   Score: {score} = {', '.join(shown_reasons)}{suffix}")
    if total > len(shown):
        lines.append("")
        lines.append(f"More matches omitted; limit={max_results}.")
    return "\n".join(lines)


@mcp.tool()
def search_sources(
    query: str,
    language: str | None = None,
    categories: str | None = None,
    max_results: int = 8,
    topic_slug: str | None = None,
    profile: str = "general",
    exclude_domains: list[str] | None = None,
    recall_scope: str = "topic",
) -> str:
    """Search SearXNG with a profile; optionally report vault recall before network results."""
    try:
        limit = max(1, min(int(max_results), 20))
    except Exception:
        limit = 8

    profile_norm = (profile or "general").strip().lower()
    if profile_norm not in _PROFILES:
        return f"INVALID_PROFILE: use {', '.join(sorted(_PROFILES))}"
    effective_language = language or _PROFILES[profile_norm]["language"]
    effective_categories = categories or _PROFILES[profile_norm]["categories"]
    scope_norm = (recall_scope or "topic").strip().lower()
    if scope_norm not in {"topic", "all"}:
        return "INVALID_RECALL_SCOPE: use topic|all"

    header_lines: list[str] = []

    if topic_slug:
        safe_topic = _topic_slug(topic_slug)
        topic_dir = _vault() / safe_topic
        existing: list[str] = []
        if topic_dir.exists() and topic_dir.is_dir():
            for md_file in sorted(topic_dir.glob("*.md")):
                if md_file.name == "_index.md":
                    continue
                title = _read_frontmatter_title(md_file)
                rel = md_file.relative_to(_vault()).as_posix()
                existing.append(f"- {rel} | {title}")
        header_lines.append(f"Already in vault ({len(existing)}):")
        if existing:
            header_lines.extend(existing)
        else:
            header_lines.append("- (none)")
        header_lines.append("")

    if scope_norm == "all":
        related = _related_in_vault(query, topic_slug)
        header_lines.append(f"Related in vault ({len(related)}):")
        header_lines.extend(related if related else ["- (none)"])
        header_lines.append("")

    params = {
        "q": query,
        "format": "json",
        "language": effective_language,
        "categories": effective_categories,
        "pageno": 1,
    }

    try:
        with httpx.Client(
            timeout=config.FETCH_TIMEOUT, headers={"User-Agent": config.USER_AGENT}
        ) as client:
            resp = client.get(f"{config.SEARXNG_URL}/search", params=params)
            resp.raise_for_status()
            data = resp.json()
    except Exception as e:
        msg = f"SEARCH_FAILED: {type(e).__name__}: {e}"
        if header_lines:
            return "\n".join(header_lines) + "\n" + msg
        return msg

    raw_results = data.get("results", []) if isinstance(data, dict) else []
    if not isinstance(raw_results, list):
        raw_results = []

    excluded = {
        str(domain).strip().lower().lstrip(".")
        for domain in (exclude_domains or [])
        if str(domain).strip()
    }
    seen: set[str] = set()
    candidates: list[tuple[dict, str]] = []
    for item in raw_results:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        normalized = _normalize_url(url)
        if normalized in seen:
            continue
        seen.add(normalized)
        host = (urlsplit(url).hostname or "").lower()
        if any(host == domain or host.endswith(f".{domain}") for domain in excluded):
            continue
        candidates.append((item, host))

    if len(candidates) > limit:
        counts: dict[str, int] = {}
        selected: list[dict] = []
        for item, host in candidates:
            if counts.get(host, 0) >= 2:
                continue
            counts[host] = counts.get(host, 0) + 1
            selected.append(item)
            if len(selected) >= limit:
                break
        for item, _host in candidates:
            if len(selected) >= limit:
                break
            if item not in selected:
                selected.append(item)
        results = selected[:limit]
    else:
        results = [item for item, _host in candidates]

    lines: list[str] = []
    lines.extend(header_lines)
    lines.append(
        f"Results: {len(results)} (query={query!r}, profile={profile_norm!r}, "
        f"language={effective_language!r}, categories={effective_categories!r})"
    )
    if not results:
        lines.append("No results.")
        return "\n".join(lines)

    for i, item in enumerate(results, 1):
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip() or "(no title)"
        url = str(item.get("url") or "").strip()
        snippet = str(item.get("content") or "").strip()
        snippet = re.sub(r"\s+", " ", snippet)
        if len(snippet) > 280:
            snippet = snippet[:277] + "..."
        engines = item.get("engines")
        if isinstance(engines, list):
            engines_str = ", ".join(str(e) for e in engines if e)
        else:
            engine = item.get("engine")
            engines_str = str(engine) if engine else ""
        lines.append(f"{i}. {title}")
        lines.append(f"   URL: {url}")
        if engines_str:
            lines.append(f"   Engines: {engines_str}")
        if snippet:
            lines.append(f"   Snippet: {snippet}")
    return "\n".join(lines)
