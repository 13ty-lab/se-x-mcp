import hashlib
import logging
import os
import re
import tempfile
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Final
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

import httpx
import trafilatura
import yaml
from mcp.server.fastmcp import FastMCP
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)

SEARXNG_URL = os.getenv("SEARXNG_URL", "http://127.0.0.1:8888").rstrip("/")
VAULT_DIR = Path(os.getenv("VAULT_DIR", "./vault"))
MAX_FETCH_BYTES = int(os.getenv("MAX_FETCH_BYTES", "5242880"))
FETCH_TIMEOUT = float(os.getenv("FETCH_TIMEOUT", "30"))
MCP_HOST = os.getenv("MCP_HOST", "0.0.0.0")
MCP_PORT = int(os.getenv("MCP_PORT", "8890"))

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

DROP_QUERY_EXACT = {
    "fbclid",
    "gclid",
    "msclkid",
    "mc_cid",
    "mc_eid",
    "_hsenc",
    "_hsmi",
    "ref",
    "ref_src",
}

mcp = FastMCP("searxng-research", host=MCP_HOST, port=MCP_PORT)


def _slugify(text: str, max_len: int = 60, fallback: str = "untitled") -> str:
    normalized = unicodedata.normalize("NFKD", text or "")
    normalized = normalized.replace("ł", "l").replace("Ł", "L")
    ascii_text = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    ascii_text = ascii_text.lower()
    ascii_text = re.sub(r"[^a-z0-9]+", "-", ascii_text).strip("-")
    if not ascii_text:
        ascii_text = fallback
    return ascii_text[:max_len].strip("-") or fallback


def _topic_slug(value: str, max_len: int = 40) -> str:
    """Sanitize a topic directory name. Keeps underscores (e.g. _verify_test) and
    never allows path separators or dots, so the result is a single safe path segment."""
    text = unicodedata.normalize("NFKD", (value or "").strip().lower())
    text = text.replace("ł", "l")
    ascii_text = "".join(ch for ch in text if not unicodedata.combining(ch))
    ascii_text = re.sub(r"[^a-z0-9_]+", "-", ascii_text)
    ascii_text = re.sub(r"-{2,}", "-", ascii_text)
    ascii_text = ascii_text.strip("-")
    ascii_text = ascii_text[:max_len].strip("-")
    return ascii_text or "general"


def _normalize_url(raw_url: str) -> str:
    raw = (raw_url or "").strip()
    parts = urlsplit(raw)
    scheme = (parts.scheme or "").lower()
    netloc = (parts.netloc or "").lower()

    # Strip default ports
    hostname = ""
    port = None
    if parts.hostname:
        hostname = parts.hostname.lower()
        port = parts.port
        userinfo = ""
        if parts.username:
            userinfo = parts.username
            if parts.password:
                userinfo += f":{parts.password}"
            userinfo += "@"
        if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
            netloc = f"{userinfo}{hostname}"
        elif port is not None:
            netloc = f"{userinfo}{hostname}:{port}"
        else:
            netloc = f"{userinfo}{hostname}"
    else:
        # Fallback: best-effort lowercase netloc without port parsing
        netloc = netloc

    # Drop fragment; filter and sort query params
    query_pairs = parse_qsl(parts.query, keep_blank_values=True)
    filtered = [
        (k, v)
        for k, v in query_pairs
        if not k.lower().startswith("utm_") and k.lower() not in DROP_QUERY_EXACT
    ]
    filtered.sort(key=lambda kv: (kv[0], kv[1]))
    query = urlencode(filtered, doseq=True)

    path = parts.path or "/"
    # Strip one trailing slash unless path is just "/"
    if path != "/" and path.endswith("/"):
        path = path[:-1]

    return urlunsplit((scheme, netloc, path, query, ""))


def _url_hash(normalized_url: str) -> str:
    return hashlib.sha1(normalized_url.encode("utf-8")).hexdigest()[:8]


def _is_http_url(url: str) -> bool:
    try:
        parts = urlsplit(url)
    except Exception:
        return False
    return parts.scheme.lower() in {"http", "https"} and bool(parts.netloc)


def _vault() -> Path:
    VAULT_DIR.mkdir(parents=True, exist_ok=True)
    return VAULT_DIR


def _find_existing_by_hash(hash8: str) -> Path | None:
    vault = _vault()
    matches = sorted(vault.glob(f"*/*-{hash8}.md"))
    return matches[0] if matches else None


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


def _fsync_directory(path: Path) -> None:
    flags = os.O_RDONLY
    if hasattr(os, "O_DIRECTORY"):
        flags |= os.O_DIRECTORY
    dir_fd = None
    try:
        dir_fd = os.open(str(path), flags)
        os.fsync(dir_fd)
    except (PermissionError, OSError, AttributeError):
        pass
    finally:
        if dir_fd is not None:
            os.close(dir_fd)


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".tmp-", suffix=".md", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_name, str(path))
        _fsync_directory(path.parent)
    except Exception:
        try:
            os.unlink(tmp_name)
        except Exception:
            pass
        raise


def _atomic_create(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    fd = os.open(str(path), flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        _fsync_directory(path.parent)
    except Exception:
        try:
            os.unlink(path)
        except Exception:
            pass
        raise


def _frontmatter(data: dict) -> str:
    dumped = yaml.safe_dump(data, allow_unicode=True, sort_keys=False).strip()
    return "\n".join(["---", dumped, "---", "", ""])


_MD_ESCAPE_TABLE: Final = str.maketrans(
    {
        "\\": r"\\",
        "|": r"\|",
        "[": r"\[",
        "]": r"\]",
        "(": r"\(",
        ")": r"\)",
        "<": r"\<",
        ">": r"\>",
        "&": r"\&",
    }
)


def _md_cell(text: str) -> str:
    """Collapse whitespace and escape characters that break a Markdown table cell."""
    return re.sub(r"\s+", " ", text).strip().translate(_MD_ESCAPE_TABLE)


def _md_link_title(text: str) -> str:
    """Collapse whitespace and escape characters that break a generated link label."""
    return re.sub(r"\s+", " ", text).strip().translate(_MD_ESCAPE_TABLE)


_VAULT_TEMP_SUFFIXES: Final = (
    ".tmp",
    ".temp",
    ".swp",
    ".bak",
    ".orig",
    ".rej",
    "~",
    ".tmp.md",
    ".temp.md",
    ".md.tmp",
    ".md.temp",
    ".md.swp",
    ".md.bak",
    ".md.orig",
    ".md.rej",
    ".md~",
)


def is_vault_document(path: Path, include_synthesis: bool = True) -> bool:
    """Return True only for a direct vault/<topic>/*.md document.

    With include_synthesis=False, kind is read from the document resolved against
    CWD or VAULT_DIR. One-part names also scan direct topic directories under
    VAULT_DIR; a name is rejected only when every resolved match is synthesis.
    """
    if "\x00" in str(path):
        return False

    parts = path.parts
    if len(parts) == 1:
        name = parts[0]
    elif len(parts) == 3 and parts[0] == "vault":
        topic = parts[1]
        if topic in {".", ".."} or topic.startswith(".") or "\\" in topic:
            return False
        name = parts[2]
    else:
        return False
    if "\\" in name:
        return False

    if not name.endswith(".md") or name == ".md":
        return False
    if name.startswith("_") or name.startswith("."):
        return False
    if name in {"_index.md", "INDEX.md", "README.md"}:
        return False
    if name.endswith(_VAULT_TEMP_SUFFIXES):
        return False

    if not include_synthesis:
        if len(parts) == 1:
            candidates: tuple[Path, ...] = (Path.cwd() / path, VAULT_DIR / path)
            meta_paths = [item for item in candidates if item.is_file()]
            try:
                meta_paths.extend(
                    topic_dir / name
                    for topic_dir in VAULT_DIR.iterdir()
                    if topic_dir.is_dir()
                    and not topic_dir.is_symlink()
                    and not topic_dir.name.startswith(".")
                    and (topic_dir / name).is_file()
                )
            except OSError:
                pass
        else:
            topic, name = parts[1], parts[2]
            candidates = (
                Path.cwd() / path,
                VAULT_DIR / path,
                VAULT_DIR / "vault" / topic / name,
                VAULT_DIR / topic / name,
            )
            meta_paths = [item for item in candidates if item.is_file()]
        if not meta_paths:
            return False
        kinds = {
            str(_read_meta_prefix(item).get("kind") or "").strip()
            for item in meta_paths
        }
        if kinds == {"synthesis"}:
            return False

    return True


def _render_index(topic_dir: Path) -> None:
    rows: list[str] = []
    for p in sorted(topic_dir.glob("*.md"), key=lambda item: item.name.lower()):
        if p.name == "_index.md":
            continue
        result = _read_frontmatter(p)
        if result is None:
            continue
        meta, raw = result
        title = str(meta.get("title") or p.name)
        saved = str(meta.get("fetched_at") or meta.get("created_at") or "")
        source = str(
            meta.get("source_url")
            or meta.get("normalized_url")
            or meta.get("source")
            or ""
        )
        link = f"[{_md_link_title(title)}]({quote(p.name)})"
        raw_universal_newlines = raw.replace("\r\n", "\n").replace("\r", "\n")
        rows.append(
            f"| {_md_cell(saved)} | {link} | {len(raw_universal_newlines)} | {_md_cell(source)} |"
        )
    lines = [
        "| data | tytuł | znaki | URL |",
        "|---|---|---:|---|",
        *rows,
    ]
    _atomic_write(topic_dir / "_index.md", "\n".join(lines) + "\n")


def _decode_http_bytes(raw: bytes, content_type: str) -> str:
    if not raw:
        return ""

    candidates: list[str] = []
    match = re.search(r"charset=([^;]+)", content_type or "", flags=re.IGNORECASE)
    if match:
        candidates.append(match.group(1).strip().strip('"').strip("'"))

    candidates.append("utf-8")
    for encoding in candidates:
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            pass

    try:
        from charset_normalizer import from_bytes

        detected = from_bytes(raw).best()
        if detected:
            return str(detected)
    except (ImportError, TypeError, ValueError):
        pass

    for encoding in ("iso-8859-2", "cp1250"):
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            pass

    return raw.decode("utf-8", errors="replace")


def _fetch_url(url: str) -> tuple[str, str, str]:
    """Return (final_url, content_type, text). Raises on network/size errors."""
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
    }
    with httpx.Client(
        follow_redirects=True, timeout=FETCH_TIMEOUT, headers=headers
    ) as client:
        with client.stream("GET", url) as resp:
            resp.raise_for_status()
            content_type = resp.headers.get("content-type", "")
            chunks: list[bytes] = []
            total = 0
            for chunk in resp.iter_bytes():
                if not chunk:
                    continue
                total += len(chunk)
                if total > MAX_FETCH_BYTES:
                    raise ValueError(
                        f"response exceeds MAX_FETCH_BYTES ({MAX_FETCH_BYTES})"
                    )
                chunks.append(chunk)
            raw = b"".join(chunks)
            final_url = str(resp.url)
    text = _decode_http_bytes(raw, content_type)
    return final_url, content_type, text


def _is_html_content_type(content_type: str) -> bool:
    ct = (content_type or "").lower()
    # Allow common HTML types and empty (some servers omit); reject obvious non-html
    if not ct:
        return True
    html_markers = ["text/html", "application/xhtml+xml"]
    return any(marker in ct for marker in html_markers)


def _extract_markdown(html: str) -> str | None:
    extracted = trafilatura.extract(
        html,
        output_format="markdown",
        include_links=True,
        include_tables=True,
        favor_recall=True,
    )
    if extracted is None:
        return None
    extracted = extracted.strip()
    return extracted if extracted else None


def _extract_title(html: str, fallback_url: str) -> str:
    try:
        meta = trafilatura.extract_metadata(html)
        if meta:
            title = getattr(meta, "title", None)
            if isinstance(title, str) and title.strip():
                return title.strip()
    except Exception:
        pass
    # Fallback: hostname/path
    try:
        parts = urlsplit(fallback_url)
        host = parts.netloc or "untitled"
        path = (
            parts.path.strip("/").split("/")[-1]
            if parts.path and parts.path != "/"
            else ""
        )
        return (path or host).replace("-", " ").replace("_", " ").strip() or "untitled"
    except Exception:
        return "untitled"


@mcp.custom_route("/health", methods=["GET"])
async def health(_request):
    return JSONResponse(
        {"status": "ok", "searxng_url": SEARXNG_URL, "vault": str(VAULT_DIR)}
    )


_STOPWORDS = {
    "and",
    "are",
    "co",
    "czy",
    "dla",
    "for",
    "from",
    "how",
    "jak",
    "na",
    "nie",
    "not",
    "od",
    "oraz",
    "po",
    "sie",
    "się",
    "that",
    "the",
    "this",
    "to",
    "twój",
    "twoje",
    "w",
    "we",
    "with",
    "you",
    "your",
    "z",
    "ze",
}


def _tokens(text: str) -> list[str]:
    tokens = re.findall(r"\w+", text.casefold(), flags=re.UNICODE)
    return [t for t in tokens if len(t) >= 2 and t not in _STOPWORDS]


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


def _clean_markdown(md: str) -> str:
    s = re.sub(r"(?m)^::.*$", " ", md)
    s = re.sub(r"```.*?```", " ", s, flags=re.DOTALL)
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"(?m)^\s{0,3}#{1,6}\s+", "", s)
    s = re.sub(r"(?m)^\s{0,3}[-*+>|]\s+", "", s)
    s = re.sub(r"(?m)^\s*\d+\.\s+", "", s)
    s = re.sub(r"[`*_~|]+", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _snippet(md: str, query_terms: list[str], max_len: int = 280) -> str:
    text = _clean_markdown(md)
    if not text:
        return ""
    pos = -1
    for term in query_terms:
        if not term:
            continue
        pattern = r"(?<!\w)" + re.escape(term) + r"(?!\w)"
        match = re.search(pattern, text, flags=re.IGNORECASE | re.UNICODE)
        if match is not None:
            pos = match.start()
            break
    if pos == -1:
        return text[:max_len] + ("…" if len(text) > max_len else "")
    start = max(0, pos - max_len // 4)
    end = min(len(text), start + max_len)
    if start > 0:
        space = text.rfind(" ", max(0, start - 30), start)
        if space != -1:
            start = space + 1
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(text) else ""
    return prefix + text[start:end].strip() + suffix


def _tags_text(raw) -> str:
    if isinstance(raw, list):
        return " ".join(str(t) for t in raw if str(t).strip())
    if raw is None:
        return ""
    return str(raw)


def _stem_count(term: str, text_lower: str) -> int:
    if not term:
        return 0
    pattern = r"(?<!\w)" + re.escape(term.casefold()) + r"(?!\w)"
    return len(re.findall(pattern, text_lower.casefold(), flags=re.UNICODE))


def _tag_list(raw) -> list[str]:
    if isinstance(raw, list):
        return [str(t).strip() for t in raw if str(t).strip()]
    if raw is None:
        return []
    text = str(raw).strip()
    return [text] if text else []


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


def _topic_md_files(base: Path) -> list[Path]:
    if not base.is_dir():
        return []
    out: list[Path] = []
    for path in sorted(base.glob("*.md")):
        if not is_vault_document(Path("vault") / base.name / path.name):
            continue
        out.append(path)
    return out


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
    language: str = "all",
    categories: str = "general",
    max_results: int = 8,
    topic_slug: str | None = None,
) -> str:
    """Search SearXNG and return a compact numbered source list. Optionally reports existing vault files for topic_slug."""
    try:
        limit = max(1, min(int(max_results), 20))
    except Exception:
        limit = 8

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

    params = {
        "q": query,
        "format": "json",
        "language": language,
        "categories": categories,
        "pageno": 1,
    }

    try:
        with httpx.Client(
            timeout=FETCH_TIMEOUT, headers={"User-Agent": USER_AGENT}
        ) as client:
            resp = client.get(f"{SEARXNG_URL}/search", params=params)
            resp.raise_for_status()
            data = resp.json()
    except Exception as e:
        msg = f"SEARCH_FAILED: {type(e).__name__}: {e}"
        if header_lines:
            return "\n".join(header_lines) + "\n" + msg
        return msg

    results = data.get("results", []) if isinstance(data, dict) else []
    if not isinstance(results, list):
        results = []
    results = results[:limit]

    lines: list[str] = []
    lines.extend(header_lines)
    lines.append(
        f"Results: {len(results)} (query={query!r}, language={language!r}, categories={categories!r})"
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

    # Final guard against race/duplicate filename
    if out_path.exists():
        rel = out_path.relative_to(_vault()).as_posix()
        return f"ALREADY_SAVED: {rel} (normalized_url={norm_final})"

    fm = {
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

    for i, url in enumerate(clean_urls, start=1):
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


@mcp.tool()
def read_url_clean(url: str, max_chars: int = 12000) -> str:
    """Fetch a URL and return cleaned markdown content without saving to vault."""
    if not _is_http_url(url):
        return "INVALID_URL: only http/https URLs are supported"
    try:
        limit = max(1, int(max_chars))
    except Exception:
        limit = 12000

    try:
        final_url, content_type, html = _fetch_url(url)
    except Exception as e:
        return f"FETCH_FAILED: {type(e).__name__}: {e}"

    if not _is_html_content_type(content_type):
        return f"FAILED_EXTRACTION: unsupported content-type {content_type!r}"

    body = _extract_markdown(html)
    if not body:
        return "FAILED_EXTRACTION: trafilatura returned no main content"

    title = _extract_title(html, _normalize_url(final_url))
    text = f"# {title}\n\nSource: {final_url}\n\n{body.strip()}"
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
            # Append body only, no duplicate frontmatter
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


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
