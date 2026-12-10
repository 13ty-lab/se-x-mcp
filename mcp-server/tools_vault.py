"""Vault navigation tools: topics and per-topic overview."""

from frontmatter import _meta_saved, _meta_source, _read_meta_prefix
from mcp_app import mcp
from text_utils import _md_cell, _tag_list, _topic_slug
from vault_store import _topic_md_files, _vault


@mcp.tool()
def list_topics() -> str:
    """List vault topics with file counts, latest saved time, and top five tags."""
    root = _vault()
    if not root.is_dir():
        return "(none)"

    lines: list[str] = ["Topics:"]
    any_topic = False
    for topic_dir in sorted(root.iterdir(), key=lambda p: p.name):
        if not topic_dir.is_dir():
            continue
        if topic_dir.name.startswith("_") or topic_dir.name in {"_inbox", "syntheses"}:
            continue
        any_topic = True
        files = _topic_md_files(topic_dir)
        saved_dates: list[str] = []
        tag_counts: dict[str, int] = {}
        for path in files:
            meta = _read_meta_prefix(path)
            saved = _meta_saved(meta, path)
            if saved:
                saved_dates.append(saved)
            for tag in _tag_list(meta.get("tags")):
                tag_counts[tag] = tag_counts.get(tag, 0) + 1
        top_tags = [
            tag
            for tag, _count in sorted(
                tag_counts.items(), key=lambda kv: (-kv[1], kv[0])
            )[:5]
        ]
        last_saved = max(saved_dates) if saved_dates else ""
        lines.append(
            f"- {topic_dir.name} | {len(files)} | {last_saved} | {', '.join(top_tags)}"
        )

    if not any_topic:
        return "(none)"
    return "\n".join(lines)


@mcp.tool()
def topic_overview(topic_slug: str) -> str:
    """Show per-file relpath, title, date, size, source and tag counts for a vault topic."""
    safe_topic = _topic_slug(topic_slug or "general")
    root = _vault()
    base = root / safe_topic
    if not base.is_dir():
        return "(none)"

    files = _topic_md_files(base)
    if not files:
        return "NOTE: topic is empty"

    lines: list[str] = [f"Topic: {safe_topic}", "Files:"]
    tag_counts: dict[str, int] = {}
    for path in files:
        meta = _read_meta_prefix(path)
        for tag in _tag_list(meta.get("tags")):
            tag_counts[tag] = tag_counts.get(tag, 0) + 1

        rel = path.relative_to(root).as_posix()
        title = str(meta.get("title") or path.name)
        date = _meta_saved(meta, path)
        try:
            chars = path.stat().st_size
        except OSError:
            chars = 0
        source = _meta_source(meta)
        lines.append(
            f"- {_md_cell(rel)} | {_md_cell(title)} | {_md_cell(date)} | {chars} | {_md_cell(source)}"
        )

    lines.append("")
    lines.append("Tags:")
    if tag_counts:
        for tag, count in sorted(tag_counts.items(), key=lambda kv: (-kv[1], kv[0])):
            lines.append(f"- {_md_cell(tag)} | {count}")
    else:
        lines.append("- (none)")
    return "\n".join(lines)
