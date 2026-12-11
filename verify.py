#!/usr/bin/env python3
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CORE_URL = os.getenv("CORE_URL", "http://127.0.0.1:8888").rstrip("/")
MCP_URL = os.getenv("MCP_URL", "http://127.0.0.1:8890").rstrip("/")
VAULT_DIR = Path(os.getenv("VAULT_DIR", str(Path(__file__).resolve().parent / "vault")))

passed = 0
failed = 0


def log_pass(gate: str, msg: str) -> None:
    global passed
    passed += 1
    print(f"[PASS] {gate}: {msg}")


def log_fail(gate: str, msg: str) -> None:
    global failed
    failed += 1
    print(f"[FAIL] {gate}: {msg}")


def http_request(
    url: str,
    *,
    method: str = "GET",
    headers: dict | None = None,
    data: bytes | None = None,
    timeout: int = 30,
):
    req = urllib.request.Request(url, data=data, method=method)
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
            resp_headers = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, resp_headers, body
    except urllib.error.HTTPError as e:
        body = e.read()
        resp_headers = {k.lower(): v for k, v in e.headers.items()}
        return e.code, resp_headers, body


def parse_mcp_response(status: int, headers: dict, body: bytes):
    """Return parsed JSON object for MCP response. Handles JSON or SSE data lines."""
    if status == 202 or not body:
        return None
    text = body.decode("utf-8", errors="replace")
    ct = (headers.get("content-type") or "").lower()
    # Try direct JSON first
    stripped = text.strip()
    if stripped.startswith("{") or stripped.startswith("["):
        try:
            return json.loads(stripped)
        except Exception:
            pass
    # SSE: pick last JSON object from data: lines
    last_obj = None
    for line in text.splitlines():
        line = line.rstrip("\r")
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if not data or data == "[DONE]":
            continue
        try:
            obj = json.loads(data)
            if isinstance(obj, dict):
                last_obj = obj
        except Exception:
            continue
    if last_obj is not None:
        return last_obj
    # Fallback: try JSON anyway
    if stripped:
        return json.loads(stripped)
    return None


class MCPClient:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.session_id: str | None = None
        self.protocol_version: str | None = None

    def _post(self, payload: dict, *, include_session: bool = True, timeout: int = 30):
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if include_session and self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        if include_session and self.protocol_version:
            headers["MCP-Protocol-Version"] = self.protocol_version
        data = json.dumps(payload).encode("utf-8")
        status, resp_headers, body = http_request(
            self.base_url + "/mcp",
            method="POST",
            headers=headers,
            data=data,
            timeout=timeout,
        )
        # Capture session id if present
        sid = resp_headers.get("mcp-session-id")
        if sid:
            self.session_id = sid
        parsed = parse_mcp_response(status, resp_headers, body)
        return status, resp_headers, parsed, body

    def initialize(self):
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "verify.py", "version": "1.0"},
            },
        }
        status, headers, parsed, body = self._post(payload, include_session=False)
        if status != 200:
            raise RuntimeError(
                f"initialize HTTP {status}: {body.decode('utf-8', errors='replace')[:500]}"
            )
        if not isinstance(parsed, dict):
            raise RuntimeError(f"initialize returned non-object: {parsed!r}")
        if "error" in parsed:
            raise RuntimeError(f"initialize error: {parsed['error']}")
        result = parsed.get("result")
        if not isinstance(result, dict):
            raise RuntimeError(f"initialize missing result: {parsed}")
        pv = result.get("protocolVersion")
        if isinstance(pv, str):
            self.protocol_version = pv
        else:
            self.protocol_version = "2025-03-26"
        if not self.session_id:
            # Some servers may return it differently; fail clearly
            raise RuntimeError("initialize did not return Mcp-Session-Id header")
        # Send initialized notification
        notif = {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}
        n_status, _, _, n_body = self._post(notif, include_session=True)
        if n_status not in (200, 202, 204):
            raise RuntimeError(
                f"notifications/initialized HTTP {n_status}: {n_body.decode('utf-8', errors='replace')[:300]}"
            )
        return result

    def tools_list(self):
        payload = {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}
        status, _, parsed, body = self._post(payload, include_session=True)
        if status != 200:
            raise RuntimeError(
                f"tools/list HTTP {status}: {body.decode('utf-8', errors='replace')[:500]}"
            )
        if not isinstance(parsed, dict) or "error" in parsed:
            raise RuntimeError(f"tools/list error: {parsed}")
        result = parsed.get("result")
        if not isinstance(result, dict):
            raise RuntimeError(f"tools/list missing result: {parsed}")
        tools = result.get("tools")
        if not isinstance(tools, list):
            raise RuntimeError(f"tools/list missing tools: {parsed}")
        return tools

    def call_tool(
        self, name: str, arguments: dict, *, req_id: int = 10, timeout: int = 60
    ):
        payload = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
        status, _, parsed, body = self._post(
            payload, include_session=True, timeout=timeout
        )
        if status != 200:
            raise RuntimeError(
                f"tools/call {name} HTTP {status}: {body.decode('utf-8', errors='replace')[:500]}"
            )
        if not isinstance(parsed, dict):
            raise RuntimeError(f"tools/call {name} non-object response: {parsed!r}")
        if "error" in parsed:
            raise RuntimeError(f"tools/call {name} JSON-RPC error: {parsed['error']}")
        result = parsed.get("result")
        if not isinstance(result, dict):
            raise RuntimeError(f"tools/call {name} missing result: {parsed}")
        if result.get("isError") is True:
            raise RuntimeError(f"tools/call {name} isError=true: {result}")
        # Extract text content
        texts: list[str] = []
        content = result.get("content")
        if isinstance(content, list):
            for item in content:
                if isinstance(item, dict) and item.get("type") == "text":
                    texts.append(str(item.get("text", "")))
        return "\n".join(texts), result


def gate_a() -> bool:
    gate = "A"
    ok = True

    # /healthz
    try:
        status, headers, body = http_request(CORE_URL + "/healthz", timeout=15)
        text = body.decode("utf-8", errors="replace").strip()
        if status == 200 and "OK" in text:
            log_pass(gate, f"/healthz status={status} body={text!r}")
        else:
            log_fail(gate, f"/healthz unexpected status={status} body={text!r}")
            ok = False
    except Exception as e:
        log_fail(gate, f"/healthz error: {e}")
        ok = False

    # /search JSON
    try:
        q = urllib.parse.urlencode({"q": "test", "format": "json"})
        status, headers, body = http_request(CORE_URL + f"/search?{q}", timeout=30)
        try:
            data = json.loads(body.decode("utf-8", errors="replace"))
        except json.JSONDecodeError as e:
            ct = headers.get("content-type", "?")
            preview = body.decode("utf-8", errors="replace")[:120]
            log_fail(
                gate,
                f"/search JSON non-JSON status={status} content-type={ct!r} first_bytes={preview!r} "
                f"- is {CORE_URL} really SearXNG, not another process? ({e.msg})",
            )
            return False
        results = data.get("results") if isinstance(data, dict) else None
        if status == 200 and isinstance(results, list) and len(results) >= 1:
            log_pass(gate, f"/search JSON results={len(results)}")
        else:
            log_fail(
                gate,
                f"/search JSON unexpected status={status} results_type={type(results).__name__} count={len(results) if isinstance(results, list) else 'n/a'}",
            )
            ok = False
    except Exception as e:
        log_fail(gate, f"/search JSON error: {e}")
        ok = False

    return ok


def gate_b() -> tuple[bool, MCPClient | None]:
    gate = "B"
    ok = True
    client = MCPClient(MCP_URL)

    # /health
    try:
        status, headers, body = http_request(MCP_URL + "/health", timeout=15)
        data = json.loads(body.decode("utf-8", errors="replace"))
        if status == 200 and isinstance(data, dict) and data.get("status") == "ok":
            log_pass(
                gate,
                f"/health status=ok searxng_url={data.get('searxng_url')!r} vault={data.get('vault')!r}",
            )
        else:
            log_fail(gate, f"/health unexpected status={status} body={data!r}")
            ok = False
    except Exception as e:
        log_fail(gate, f"/health error: {e}")
        ok = False

    # initialize + tools/list
    try:
        init_result = client.initialize()
        server_info = (
            init_result.get("serverInfo", {}) if isinstance(init_result, dict) else {}
        )
        log_pass(
            gate,
            f"initialize ok server={server_info!r} session={client.session_id!r} protocol={client.protocol_version!r}",
        )
    except Exception as e:
        log_fail(gate, f"initialize failed: {e}")
        return False, None

    try:
        tools = client.tools_list()
        names = sorted(
            [
                name
                for t in tools
                if isinstance(t, dict)
                for name in [t.get("name")]
                if isinstance(name, str)
            ]
        )
        required = {
            "list_topics",
            "read_url_clean",
            "save_many",
            "save_research_note",
            "save_source_to_md",
            "search_health",
            "search_sources",
            "search_vault",
            "topic_overview",
        }
        missing = sorted(required - set(names))
        duplicated = len(names) != len(set(names))
        if not missing and not duplicated:
            log_pass(
                gate,
                f"tools/list has required {len(required)} tools "
                f"(total={len(names)}): {names}",
            )
        else:
            log_fail(
                gate,
                f"tools/list mismatch: got={names} missing={missing} duplicated={duplicated}",
            )
            ok = False
    except Exception as e:
        log_fail(gate, f"tools/list failed: {e}")
        ok = False

    return ok, client


def _read_frontmatter(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---\n", 4)
    if end == -1:
        return {}
    fm_text = text[4:end]
    data = yaml_safe_load(fm_text)
    return data if isinstance(data, dict) else {}


def yaml_safe_load(text: str):
    # Minimal YAML loader via json-like fallback? No: use PyYAML not available on host guaranteed.
    # Implement tiny frontmatter parser for simple key: value / list we emit.
    # Our frontmatter is flat (strings, list of strings). Parse manually.
    result: dict = {}
    current_key: str | None = None
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line:
            continue
        if line.startswith("- ") and current_key is not None:
            val = line[2:].strip()
            if isinstance(result.get(current_key), list):
                result[current_key].append(_unquote_yaml_scalar(val))
            else:
                # malformed, ignore
                pass
            continue
        m = re.match(r"^([A-Za-z0-9_]+):\s*(.*)$", line)
        if not m:
            continue
        key = m.group(1)
        val = m.group(2).strip()
        current_key = key
        if val == "[]":
            result[key] = []
        elif val == "":
            # could be start of list; default to empty list
            result[key] = []
        elif val.startswith("[") and val.endswith("]"):
            inner = val[1:-1].strip()
            if not inner:
                result[key] = []
            else:
                parts = [p.strip() for p in inner.split(",")]
                result[key] = [_unquote_yaml_scalar(p) for p in parts if p]
        else:
            result[key] = _unquote_yaml_scalar(val)
    # Convert empty lists that were meant as scalars? keep as-is; our fields are known.
    return result


def _unquote_yaml_scalar(val: str):
    if len(val) >= 2 and (
        (val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")
    ):
        inner = val[1:-1]
        if val[0] == '"':
            inner = inner.replace('\\"', '"').replace("\\\\", "\\")
        return inner
    # booleans/null/numbers - keep simple
    low = val.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in ("null", "none", "~"):
        return None
    return val


def gate_c(client: MCPClient) -> bool:
    gate = "C"
    ok = True
    test_dir = VAULT_DIR / "_verify_test"
    if test_dir.exists():
        shutil.rmtree(test_dir)

    try:
        # First save
        text1, _ = client.call_tool(
            "save_source_to_md",
            {
                "url": "https://example.com",
                "topic_slug": "_verify_test",
                "query": "verify gate c",
                "tags": ["verify"],
            },
            req_id=20,
            timeout=60,
        )
        print(
            f"[INFO] {gate}: save_source_to_md #1 -> {text1.splitlines()[0] if text1 else text1!r}"
        )
        if not text1.startswith("SAVED:"):
            log_fail(gate, f"first save not SAVED: {text1[:300]}")
            return False
        log_pass(gate, "first save returned SAVED")

        saved_rel = text1.splitlines()[0].removeprefix("SAVED:").strip()
        saved_path = VAULT_DIR / saved_rel
        print(f"[INFO] {gate}: saved_path={saved_path}")
        if saved_path.parent != test_dir:
            log_fail(
                gate,
                f"save landed in {saved_path.parent} instead of {test_dir} "
                "(topic_slug must remain a literal directory name)",
            )
            ok = False

        files = (
            sorted(p for p in test_dir.glob("*.md") if p.name != "_index.md")
            if test_dir.exists()
            else []
        )
        if len(files) != 1:
            log_fail(
                gate,
                f"expected exactly 1 md file in {test_dir}, found {len(files)}: "
                f"{[f.name for f in files]}",
            )
            ok = False
        else:
            log_pass(gate, f"exactly 1 markdown file created: {files[0].name}")
            fm = _read_frontmatter(files[0])
            if fm.get("source_url") and fm.get("fetched_at"):
                log_pass(
                    gate,
                    f"frontmatter has source_url={fm.get('source_url')!r} "
                    f"fetched_at={fm.get('fetched_at')!r}",
                )
            else:
                log_fail(gate, f"frontmatter missing required keys: {fm}")
                ok = False
            if fm.get("topic") != "_verify_test":
                log_fail(
                    gate,
                    f"frontmatter topic={fm.get('topic')!r}, expected '_verify_test'",
                )
                ok = False
            print(f"[INFO] {gate}: saved_file={files[0]}")
            print(f"[INFO] {gate}: frontmatter={json.dumps(fm, ensure_ascii=False)}")

        recall_text, _ = client.call_tool(
            "search_sources",
            {
                "query": "example domain",
                "language": "en",
                "categories": "general",
                "max_results": 3,
                "topic_slug": "_verify_test",
            },
            req_id=22,
            timeout=60,
        )
        if (
            "Already in vault (1):" in recall_text
            and files
            and files[0].name in recall_text
        ):
            log_pass(gate, "recall-first shows saved file before network results")
        else:
            log_fail(
                gate,
                f"recall-first missing vault hit: {recall_text[:400]}",
            )
            ok = False

        # search_vault: full-text search finds saved source, output has required fields
        try:
            vault_text, _ = client.call_tool(
                "search_vault",
                {"query": "Example Domain", "topic_slug": "_verify_test", "limit": 5},
                req_id=23,
                timeout=30,
            )
            if (
                files
                and files[0].name in vault_text
                and not vault_text.startswith("NO_VAULT_MATCHES")
            ):
                log_pass(gate, "search_vault finds saved source in topic")
            else:
                log_fail(gate, f"search_vault missed saved file: {vault_text[:400]}")
                ok = False
            for needle in ("Vault results:", "Path:", "Topic:", "Kind:", "Snippet:"):
                if needle in vault_text:
                    log_pass(gate, f"search_vault output contains {needle!r}")
                else:
                    log_fail(
                        gate,
                        f"search_vault output missing {needle!r}: {vault_text[:400]}",
                    )
                    ok = False
        except Exception as e:
            log_fail(gate, f"search_vault finds saved source in topic: {e!r}")
            ok = False

        try:
            vault_text_all, _ = client.call_tool(
                "search_vault",
                {"query": "example.com", "limit": 10},
                req_id=24,
                timeout=30,
            )
            if files and files[0].name in vault_text_all:
                log_pass(gate, "search_vault finds saved source across topics")
            else:
                log_fail(gate, f"search_vault cross-topic miss: {vault_text_all[:400]}")
                ok = False
        except Exception as e:
            log_fail(gate, f"search_vault finds saved source across topics: {e!r}")
            ok = False

        try:
            vault_text_miss, _ = client.call_tool(
                "search_vault",
                {"query": "zzzzxunlikelysuchphrasexzzzz", "topic_slug": "_verify_test"},
                req_id=25,
                timeout=30,
            )
            if vault_text_miss.startswith("NO_VAULT_MATCHES"):
                log_pass(
                    gate, "search_vault returns NO_VAULT_MATCHES for missing phrase"
                )
            else:
                log_fail(gate, f"search_vault no-match failed: {vault_text_miss[:300]}")
                ok = False
        except Exception as e:
            log_fail(
                gate, f"search_vault returns NO_VAULT_MATCHES for missing phrase: {e!r}"
            )
            ok = False

        # Second save with tracking param
        text2, _ = client.call_tool(
            "save_source_to_md",
            {
                "url": "https://example.com/?utm_source=test",
                "topic_slug": "_verify_test",
                "query": "verify gate c dedup",
            },
            req_id=21,
            timeout=60,
        )
        print(
            f"[INFO] {gate}: save_source_to_md #2 -> {text2.splitlines()[0] if text2 else text2!r}"
        )
        if text2.startswith("ALREADY_SAVED:"):
            log_pass(gate, "second save returned ALREADY_SAVED")
        else:
            log_fail(gate, f"second save not ALREADY_SAVED: {text2[:300]}")
            ok = False

        # _index.md: generated per-topic table exists, contains saved file once, not duplicated by dedup
        index_path = test_dir / "_index.md"
        if not index_path.exists():
            log_fail(gate, "_index.md was not created for topic")
            ok = False
        else:
            index_text = index_path.read_text(encoding="utf-8")
            for needle in ("| data | tytuł | znaki | URL |",):
                if needle not in index_text:
                    log_fail(
                        gate, f"_index.md missing header {needle!r}: {index_text[:300]}"
                    )
                    ok = False
            if files:
                link = f"]({files[0].name})"
                if link in index_text:
                    log_pass(gate, "_index.md links saved file")
                else:
                    log_fail(
                        gate, f"_index.md missing link {link!r}: {index_text[:400]}"
                    )
                    ok = False
                if index_text.count(link) == 1:
                    log_pass(gate, "_index.md has no duplicate after ALREADY_SAVED")
                else:
                    log_fail(
                        gate,
                        f"_index.md link count for {files[0].name!r} = "
                        f"{index_text.count(link)}, expected 1",
                    )
                    ok = False

        files_after = (
            sorted(p for p in test_dir.glob("*.md") if p.name != "_index.md")
            if test_dir.exists()
            else []
        )
        if len(files_after) == 1:
            log_pass(gate, "file count still 1 after dedup attempt")
        else:
            log_fail(gate, f"file count changed after dedup: {len(files_after)} files")
            ok = False

    except Exception as e:
        log_fail(gate, f"exception: {e}")
        ok = False
    finally:
        if test_dir.exists():
            try:
                shutil.rmtree(test_dir)
                print(f"[INFO] {gate}: cleaned up {test_dir}")
            except Exception as e:
                log_fail(gate, f"cleanup failed for {test_dir}: {e}")
                ok = False

    many_dir = VAULT_DIR / "_verify_many"
    if many_dir.exists():
        shutil.rmtree(many_dir)
    try:
        many_text, _ = client.call_tool(
            "save_many",
            {
                "urls": [
                    "https://example.com",
                    "https://example.com/?utm_source=test",
                    "notaurl",
                ],
                "topic_slug": "_verify_many",
                "query": "verify gate c many",
                "tags": ["verify"],
            },
            req_id=26,
            timeout=120,
        )
        checks = [
            ("MANY_SAVED (1 saved, 1 already, 1 failed of 3):", "save_many totals"),
            ("SAVED:", "save_many per-url SAVED"),
            ("ALREADY_SAVED:", "save_many per-url ALREADY_SAVED"),
            ("INVALID_URL", "save_many per-url INVALID_URL"),
        ]
        for needle, label in checks:
            if needle in many_text:
                log_pass(gate, label)
            else:
                log_fail(gate, f"{label}: {many_text[:500]}")
                ok = False
        many_files = (
            [p for p in many_dir.glob("*.md") if p.name != "_index.md"]
            if many_dir.exists()
            else []
        )
        if len(many_files) == 1:
            log_pass(gate, "save_many no duplicate for normalized URL")
        else:
            log_fail(gate, f"save_many file count={len(many_files)}, expected 1")
            ok = False
    except Exception as e:
        log_fail(gate, f"save_many exception: {e}")
        ok = False
    finally:
        if many_dir.exists():
            shutil.rmtree(many_dir)

    return ok


def gate_d(client: MCPClient) -> bool:
    gate = "D"
    ok = True
    queries = [
        ("pl", "general", "bezpieczeństwo aplikacji webowych OWASP"),
        ("pl", "general", "jak działa protokół MCP Model Context Protocol"),
        ("pl", "general", "wyszukiwarka SearXNG konfiguracja docker"),
        ("en", "general", "SearXNG JSON API documentation"),
        ("en", "general", "Model Context Protocol streamable HTTP transport"),
        ("en", "general", "web content extraction trafilatura python"),
    ]

    for i, (lang, categories, q) in enumerate(queries, start=30):
        try:
            text, _ = client.call_tool(
                "search_sources",
                {
                    "query": q,
                    "language": lang,
                    "categories": categories,
                    "max_results": 5,
                },
                req_id=i,
                timeout=60,
            )
            lower = text.lower()
            # Must not contain 429/403 rate-limit/forbidden markers.
            # Use digit-boundary match to avoid false positives from version hashes like "410179429".
            has_429 = bool(re.search(r"(?<!\d)429(?!\d)", text)) and (
                "too many" in lower
                or "rate" in lower
                or "limit" in lower
                or "error" in lower
            )
            has_403 = bool(re.search(r"(?<!\d)403(?!\d)", text)) and (
                "forbidden" in lower or "error" in lower or "blocked" in lower
            )
            has_block = "captcha" in lower or "access denied" in lower
            # Count results by looking for "Results: N" header
            m = re.search(r"Results:\s*(\d+)", text)
            count = int(m.group(1)) if m else 0
            # Also accept if numbered items exist
            numbered = len(re.findall(r"(?m)^\d+\.\s+", text))
            effective = max(count, numbered)

            if effective < 1 and (has_429 or has_403 or has_block):
                log_fail(
                    gate,
                    f"[{lang}] {q!r} -> contains 429/403/block marker; count={effective}",
                )
                ok = False
            elif effective < 1:
                log_fail(gate, f"[{lang}] {q!r} -> no results (count={effective})")
                ok = False
            else:
                log_pass(gate, f"[{lang}] {q!r} -> results={effective}")
            urls = re.findall(r"(?m)^\s+URL:\s*(\S+)\s*$", text)
            bad_urls = [u for u in urls if not urllib.parse.urlparse(u).netloc]
            if bad_urls:
                log_fail(
                    gate,
                    f"[{lang}] {q!r} -> {len(bad_urls)} URL(s) without host: {bad_urls[:3]}",
                )
                ok = False
            # Print compact evidence line
            first_line = text.splitlines()[0] if text else ""
            print(
                f"[INFO] {gate}: query[{lang}] count={effective} header={first_line!r}"
            )
        except Exception as e:
            log_fail(gate, f"[{lang}] {q!r} -> exception: {e}")
            ok = False

    return ok


def main() -> int:
    print(f"CORE_URL={CORE_URL}")
    print(f"MCP_URL={MCP_URL}")
    print(f"VAULT_DIR={VAULT_DIR}")

    a_ok = gate_a()
    b_ok, client = gate_b()
    c_ok = False
    d_ok = False
    if b_ok and client is not None:
        c_ok = gate_c(client)
        d_ok = gate_d(client)
    else:
        log_fail("C", "skipped because Gate B failed")
        log_fail("D", "skipped because Gate B failed")

    print("")
    print("=== SUMMARY ===")
    print(f"Gate A: {'PASS' if a_ok else 'FAIL'}")
    print(f"Gate B: {'PASS' if b_ok else 'FAIL'}")
    print(f"Gate C: {'PASS' if c_ok else 'FAIL'}")
    print(f"Gate D: {'PASS' if d_ok else 'FAIL'}")
    print(f"TOTAL: {passed} passed, {failed} failed")

    all_ok = a_ok and b_ok and c_ok and d_ok
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
