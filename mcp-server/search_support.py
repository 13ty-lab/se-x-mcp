"""Pure helpers shared by the web-search tool."""

from urllib.parse import urlsplit

from frontmatter import _parse_frontmatter
from text_utils import _normalize_url, _stem_count, _tags_text, _tokens, _topic_slug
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


def _dedupe_results(
    raw_results: list[dict], limit: int, exclude_domains: list[str] | None
) -> list[dict]:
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

    if len(candidates) <= limit:
        return [item for item, _host in candidates]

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
    return selected[:limit]
