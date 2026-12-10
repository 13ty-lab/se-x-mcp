"""Health tool: verify SearXNG reachability and usable search results."""

import httpx

import config
from mcp_app import mcp


def _engine_names(item: dict[str, object]) -> list[str]:
    """Return non-empty engine names from a single search result."""
    raw = item.get("engines")
    if isinstance(raw, list):
        return [str(name) for name in raw if name]
    engine = item.get("engine")
    if engine:
        return [str(engine)]
    return []


@mcp.tool()
def search_health() -> str:
    """Probe SearXNG /healthz and /search; report OK with engine counts or DEGRADED."""
    reasons: list[str] = []
    healthz_status = 0
    results_count = 0
    engine_counts: dict[str, int] = {}
    data: dict[str, object] | None = None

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
                resp = client.get(f"{config.SEARXNG_URL}/search", params=params)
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

    if reasons:
        return "SEARCH_HEALTH_DEGRADED: " + "; ".join(reasons)

    engines = ",".join(
        f"{name}:{count}" for name, count in sorted(engine_counts.items())
    )
    return (
        f"SEARCH_HEALTH_OK: healthz={healthz_status} "
        f"results={results_count} engines={engines}"
    )
