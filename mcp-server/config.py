"""Environment-driven configuration for Se-X MCP.

Values are module attributes (not constants) so tests can monkeypatch VAULT_DIR.
"""

import os
from pathlib import Path

SEARXNG_URL = os.getenv("SEARXNG_URL", "http://127.0.0.1:8888").rstrip("/")
VAULT_DIR = Path(os.getenv("VAULT_DIR", "./vault"))
MAX_FETCH_BYTES = int(os.getenv("MAX_FETCH_BYTES", "5242880"))
FETCH_TIMEOUT = float(os.getenv("FETCH_TIMEOUT", "30"))
MCP_HOST = os.getenv("MCP_HOST", "127.0.0.1")
MCP_PORT = int(os.getenv("MCP_PORT", "8890"))

# Local debugging escape hatch. Never enable it in a shared deployment.
SSRF_ALLOW_PRIVATE = os.getenv("SE_X_ALLOW_PRIVATE_FETCH", "0") == "1"
MAX_REDIRECTS = 5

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
