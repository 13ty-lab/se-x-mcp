"""Pure text/URL helpers shared by tools and storage."""

import hashlib
import re
import unicodedata
from typing import Final
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import yaml

import config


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

    query_pairs = parse_qsl(parts.query, keep_blank_values=True)
    filtered = [
        (k, v)
        for k, v in query_pairs
        if not k.lower().startswith("utm_") and k.lower() not in config.DROP_QUERY_EXACT
    ]
    filtered.sort(key=lambda kv: (kv[0], kv[1]))
    query = urlencode(filtered, doseq=True)

    path = parts.path or "/"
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
