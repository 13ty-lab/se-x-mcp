"""HTTP fetching and HTML-to-Markdown extraction."""

import re
from urllib.parse import urlsplit

import httpx
import trafilatura

import config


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
        "User-Agent": config.USER_AGENT,
        "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
    }
    with httpx.Client(
        follow_redirects=True, timeout=config.FETCH_TIMEOUT, headers=headers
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
                if total > config.MAX_FETCH_BYTES:
                    raise ValueError(
                        f"response exceeds MAX_FETCH_BYTES ({config.MAX_FETCH_BYTES})"
                    )
                chunks.append(chunk)
            raw = b"".join(chunks)
            final_url = str(resp.url)
    text = _decode_http_bytes(raw, content_type)
    return final_url, content_type, text


def _is_html_content_type(content_type: str) -> bool:
    ct = (content_type or "").lower()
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
