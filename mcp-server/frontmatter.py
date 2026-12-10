"""Frontmatter parsing and metadata readers for vault Markdown."""

import logging
from datetime import datetime, timezone
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)


def _frontmatter_diagnostic(
    kind: str, path: Path | str, reason: str, message: str
) -> None:
    logger.warning(
        "frontmatter kind=%s path=%s reason=%s message=%s",
        kind,
        path,
        reason,
        message,
    )


def _read_frontmatter(path: Path) -> tuple[dict, str] | None:
    """Return ``(metadata, raw_markdown)`` or ``None`` when ``path`` cannot be read."""
    try:
        with path.open("r", encoding="utf-8", errors="replace", newline="") as fh:
            raw = fh.read()
    except OSError as e:
        _frontmatter_diagnostic("OSError", path, type(e).__name__, str(e))
        return None
    _meta, _body = _parse_frontmatter(raw, path)
    return _meta, raw


def _read_frontmatter_title(path: Path) -> str:
    """Return the frontmatter ``title``, full scan to closing ``---`` delimiter.

    Only frontmatter metadata is parsed; a missing/unparseable frontmatter falls
    back to ``path.name``.
    """
    result = _read_frontmatter(path)
    if result is None:
        return path.name
    meta, _raw = result
    title = meta.get("title")
    if isinstance(title, str) and title.strip():
        return title.strip()
    return path.name


def _line_break_len(text: str, pos: int) -> int:
    """Return the length of the LF, CRLF, or CR line break at ``pos``."""
    if text.startswith("\r\n", pos):
        return 2
    if pos < len(text) and text[pos] in {"\r", "\n"}:
        return 1
    return 0


def _line_end(text: str, start: int) -> int:
    """Return the first CR, LF, or CRLF break position at or after ``start``."""
    pos = start
    while pos < len(text):
        if text[pos] in {"\r", "\n"}:
            return pos
        pos += 1
    return len(text)


def _split_frontmatter_text(text: str) -> tuple[str, str, bool]:
    """Split leading frontmatter while preserving original body slicing.

    The first and closing ``---`` lines accept LF, CRLF, or CR line breaks. The
    closing line must contain exactly ``---``. Returns ("", text, False) when
    there is no frontmatter; returned body retains its original line endings.
    """
    no_frontmatter = ("", text, False)
    open_end = _line_end(text, 0)
    if text[:open_end] != "---":
        return no_frontmatter
    open_break_len = _line_break_len(text, open_end)
    if open_break_len == 0:
        return no_frontmatter

    fm_start = open_end + open_break_len
    pos = fm_start
    prev_break_len = 0
    while pos <= len(text):
        line_end = _line_end(text, pos)
        if text[pos:line_end] == "---":
            close_break_len = _line_break_len(text, line_end)
            fm_end = pos - prev_break_len
            return (
                text[fm_start:fm_end],
                text[line_end + close_break_len :],
                True,
            )

        if line_end == len(text):
            break
        break_len = _line_break_len(text, line_end)
        if break_len == 0:
            break
        pos = line_end + break_len
        prev_break_len = break_len
    return no_frontmatter


def _parse_frontmatter(md: str, path: Path | None = None) -> tuple[dict, str]:
    source = path if path is not None else "<string>"
    fm_text, body, has_fm = _split_frontmatter_text(md)
    if not has_fm:
        kind = "malformed" if md.startswith("---") else "missing"
        _frontmatter_diagnostic(
            kind,
            source,
            "malformed_frontmatter" if kind == "malformed" else "missing_frontmatter",
            "no complete leading frontmatter block",
        )
        return {}, md
    try:
        meta = yaml.safe_load(fm_text) or {}
    except yaml.YAMLError as e:
        _frontmatter_diagnostic("YAML", source, "malformed_yaml", str(e))
        return {}, md
    if not isinstance(meta, dict):
        _frontmatter_diagnostic(
            "malformed",
            source,
            "non_dict_frontmatter",
            f"frontmatter parsed as {type(meta).__name__}, expected dict",
        )
        return {}, md
    return meta, body


def _mtime_iso(path: Path) -> str:
    try:
        ts = path.stat().st_mtime
    except OSError as e:
        _frontmatter_diagnostic("OSError", path, type(e).__name__, str(e))
        return ""
    return datetime.fromtimestamp(ts, timezone.utc).isoformat().replace("+00:00", "Z")


def _read_meta_prefix(path: Path) -> dict:
    """Return leading ``---`` frontmatter metadata without a length limit.

    LF, CRLF, and CR line breaks are accepted. Returns an empty dict when there
    is no opening or closing delimiter / malformed YAML.
    """
    result = _read_frontmatter(path)
    return {} if result is None else result[0]


def _meta_saved(meta: dict, path: Path) -> str:
    saved = str(meta.get("fetched_at") or meta.get("created_at") or "").strip()
    return saved or _mtime_iso(path)


def _meta_source(meta: dict) -> str:
    return str(
        meta.get("source_url") or meta.get("normalized_url") or meta.get("source") or ""
    )
