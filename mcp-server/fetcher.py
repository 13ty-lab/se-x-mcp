"""HTTP fetching and HTML-to-Markdown extraction."""

import ipaddress
import re
import socket
from urllib.parse import urlsplit

import httpx
import trafilatura

import config
from text_utils import _is_http_url


class FetchBlockedError(ValueError):
    """Raised when a fetch target resolves to a non-public address."""


def _is_public_ip(address: str) -> bool:
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_reserved
        or ip.is_multicast
        or ip.is_unspecified
    )


def _ssrf_private_override_enabled() -> bool:
    if not config.SSRF_ALLOW_PRIVATE:
        return False
    # Keep a global override only as an explicit debug escape hatch.
    # Production/shared usage should keep this off and use normal public URLs.
    return True


def _is_safe_fetch_url(url: str) -> bool:
    if _ssrf_private_override_enabled():
        return True
    if not _is_http_url(url):
        return False
    parts = urlsplit(url)
    try:
        port = parts.port or (443 if parts.scheme.lower() == "https" else 80)
        infos = socket.getaddrinfo(parts.hostname, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, ValueError, UnicodeError):
        return False
    return bool(infos) and all(_is_public_ip(info[4][0]) for info in infos)


def _reject_private(request: httpx.Request) -> None:
    if not _is_safe_fetch_url(str(request.url)):
        if config.SSRF_ALLOW_PRIVATE:
            raise FetchBlockedError(f"non-public address for {request.url.host} (private-fetch override active)")
        raise FetchBlockedError(f"non-public address for {request.url.host}")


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
        follow_redirects=True,
        timeout=config.FETCH_TIMEOUT,
        headers=headers,
        max_redirects=config.MAX_REDIRECTS,
        event_hooks={"request": [_reject_private]},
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
