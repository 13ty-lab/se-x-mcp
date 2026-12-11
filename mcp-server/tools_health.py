"""Health tool: verify SearXNG reachability and usable search results."""

from datetime import datetime, timezone
from time import perf_counter

import httpx

import config
from mcp_app import mcp


def _engine_names(item: dict[str, object]) -> list[str]:
    raw = item.get("engines")
    if isinstance(raw, list):
        return [str(name) for name in raw if name]
    engine = item.get("engine")
    if engine:
        return [str(engine)]
    return []


def _as_text(value: object) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _classify_cause(message: str) -> str:
    upper = message.upper()
    if "CAPTCHA" in upper:
        return "CAPTCHA"
    if "429" in upper or "TOO MANY REQUESTS" in upper:
        return "429"
    if "403" in upper or "FORBIDDEN" in upper:
        return "403"
    if "TIMEOUT" in upper:
        return "timeout"
    return "error"


def _parse_unresponsive(raw: object) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    parsed: list[dict[str, str]] = []
    for item in raw:
        name = ""
        message = ""
        suspended = ""
        if isinstance(item, (list, tuple)):
            if len(item) > 0:
                name = _as_text(item[0])
            if len(item) > 1:
                message = _as_text(item[1])
            if len(item) > 2:
                suspended = _as_text(item[2])
        elif isinstance(item, dict):
            name = _as_text(item.get("engine") or item.get("name"))
            message = _as_text(item.get("error") or item.get("message") or item.get("reason"))
            suspended = _as_text(item.get("suspended_time") or item.get("suspended"))
        else:
            message = _as_text(item)
        if not (name or message or suspended):
            continue
        cause = _classify_cause(message)
        entry: dict[str, str] = {"cause": cause}
        if name:
            entry["engine"] = name
        if message:
            entry["error"] = message
        if suspended:
            entry["suspended_time"] = suspended
        parsed.append(entry)
    return parsed


def _format_unresponsive(entries: list[dict[str, str]]) -> str:
    parts: list[str] = []
    for entry in entries:
        engine = entry.get("engine", "?")
        cause = entry.get("cause", "error")
        suspended = entry.get("suspended_time")
        detail = f"{engine}:{cause}"
        if suspended:
            detail += f"(suspended={suspended})"
        parts.append(detail)
    return ",".join(parts)


@mcp.tool()
def search_health() -> str:
    """Probe SearXNG /healthz and /search; report OK or DEGRADED with diagnostics."""
    reasons: list[str] = []
    healthz_status = 0
    results_count = 0
    engine_counts: dict[str, int] = {}
    data: dict[str, object] | None = None
    unresponsive: list[dict[str, str]] = []
    search_latency_ms = -1
    checked_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    try:
        with httpx.Client(
            timeout=config.FETCH_TIMEOUT,
            headers={"User-Agent": config.USER_AGENT},
        ) as client:
            try:
                healthz = client.get(f"{config.SEARXNG_URL}/healthz")
                healthz_status = healthz.status_code
                if healthz_status != 200:
                    reasons.append(f"healthz={healthz_status}")
            except httpx.TimeoutException:
                reasons.append("healthz=timeout")
            except httpx.HTTPError as exc:
                reasons.append(f"healthz={type(exc).__name__}")

            params = {
                "q": "test",
                "format": "json",
                "language": "all",
                "categories": "general",
            }
            try:
                started = perf_counter()
                resp = client.get(f"{config.SEARXNG_URL}/search", params=params)
                search_latency_ms = int((perf_counter() - started) * 1000)
                resp.raise_for_status()
                payload = resp.json()
                if isinstance(payload, dict):
                    data = payload
                else:
                    reasons.append("search=invalid-payload")
            except httpx.TimeoutException:
                reasons.append("search=timeout")
            except httpx.HTTPError as exc:
                reasons.append(f"search={type(exc).__name__}")
            except ValueError as exc:
                reasons.append(f"search=bad-json:{type(exc).__name__}")
    except httpx.HTTPError as exc:
        reasons.append(f"client={type(exc).__name__}")

    if data is not None:
        unresponsive = _parse_unresponsive(data.get("unresponsive_engines"))
        raw_results = data.get("results")
        if isinstance(raw_results, list):
            for item in raw_results:
                if not isinstance(item, dict):
                    continue
                results_count += 1
                for name in _engine_names(item):
                    engine_counts[name] = engine_counts.get(name, 0) + 1
            if results_count == 0:
                reasons.append("results=0")
        else:
            reasons.append("results=invalid")
        if unresponsive:
            reasons.append("unresponsive_engines=" + _format_unresponsive(unresponsive))

    engines = ",".join(
        f"{name}:{count}" for name, count in sorted(engine_counts.items())
    ) or "none"
    unresponsive_names = ",".join(
        sorted({entry.get("engine", "?") for entry in unresponsive})
    ) or "none"
    summary = (
        f"healthz={healthz_status} "
        f"results={results_count} "
        f"engines={engines} "
        f"unresponsive={unresponsive_names} "
        f"unresponsive_count={len(unresponsive)} "
        f"latency_ms={search_latency_ms} "
        f"checked_at={checked_at}"
    )
    if reasons:
        return "SEARCH_HEALTH_DEGRADED: " + summary + " reasons=" + "; ".join(reasons)
    return "SEARCH_HEALTH_OK: " + summary
