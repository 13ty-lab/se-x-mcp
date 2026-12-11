import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "mcp-server"))


def test_mcp_host_defaults_to_loopback(monkeypatch) -> None:
    monkeypatch.delenv("MCP_HOST", raising=False)
    sys.modules.pop("config", None)
    config = importlib.import_module("config")
    try:
        assert config.MCP_HOST == "127.0.0.1"
    finally:
        sys.modules.pop("config", None)
