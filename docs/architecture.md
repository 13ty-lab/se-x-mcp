# Architektura Se-X MCP

Dokument opisuje, jak działa system „od wejścia do wyniku”, gdzie są zależności i które elementy są aktywne, a które planowane/martwe. Źródło prawdy: kod i konfiguracja w repo (`mcp-server/`, `tools/`, `docker-compose.yml`, `config/`, `.github/workflows/ci.yml`).

## 1. Jak to działa (od wejścia do wyniku)

### 1.1 Entry points

| Wejście | Komenda / konfiguracja | Adres / ścieżka | Efekt |
|---|---|---|---|
| MCP HTTP server | `docker compose up` / `python3 mcp-server/server.py` | host: `127.0.0.1:8890`; endpoint `/mcp` (Streamable HTTP), `/health` | 9 narzędzi MCP + health |
| SearXNG | `docker compose up` + `config/settings.yml` | host: `127.0.0.1:8888`; wewn. `http://core:8080`; `/search?format=json`, `/healthz` | wyszukiwanie WWW (źródła) |
| `verify.py` (CLI) | `python3 verify.py` (env: `CORE_URL`, `MCP_URL`, `VAULT_DIR`) | domyślnie `127.0.0.1:8888/8890` | Gate A–D (e2e) |
| `tools/build_index.py` (CLI) | `python3 tools/build_index.py --vault <dir> [--json] --db-uri <uri>` | lokalny plikowy vault | clean-step (ADR-003) + opcjonalny zapis do ArcticDB (ADR-002) |
| `se_x_top.py` (CLI) | `python3 se_x_top.py` | lokalny TUI | podgląd topiców + radar zdrowia |
| Klienci | `clients/opencode.jsonc.example`, `clients/pi-mcp.json.example` | `http://127.0.0.1:8890/mcp` | konfiguracje klientów MCP |

Brak cron/workerów — jedyny wątek „w tle” to timer odświeżania w `se_x_top.py` (proces lokalny).

### 1.2 Moduły i role

| Moduł | Rola |
|---|---|
| `mcp-server/config.py` | env → stałe (`SEARXNG_URL`, `VAULT_DIR`, `MAX_FETCH_BYTES`, `FETCH_TIMEOUT`, `MCP_HOST`, `MCP_PORT`, `SE_X_ALLOW_PRIVATE_FETCH`) |
| `mcp-server/mcp_app.py` | singleton `FastMCP` |
| `mcp-server/server.py` | kompozycja: import narzędzi (rejestracja), `/health`, `mcp.run(transport="streamable-http")` |
| `mcp-server/fetcher.py` | bezpieczny fetch (SSRF guard), dekodowanie, ekstrakcja HTML→markdown (trafilatura) |
| `mcp-server/text_utils.py` | normalizacja URL, slug, tagi, tokeny, snippet, dump frontmatter |
| `mcp-server/frontmatter.py` | parse frontmatter + diagnostyka, `_read_meta_prefix`, `_mtime_iso` |
| `mcp-server/vault_store.py` | ścieżki vault, atomic write, dedup hash, render `_index.md`, filtr dokumentów |
| `mcp-server/search_support.py` | profile, dedupe wyników, recall w innych topicach |
| `mcp-server/tools_*.py` | narzędzia MCP (`search_*`, `save_*`, `read_*`, `vault`, `health`) |
| `tools/build_index.py` | offline pipeline: `collect_rows` (clean-step) + `collect_snapshot` (sha256+mtime) + `write_to_arctic` (opcjonalnie) |
| `verify.py` | Gates A–D (własny minimalny parser frontmatter; wymagany set = 9 narzędzi) |

### 1.3 Klasyfikacja artefaktów

- **Kod/konfiguracja (repo):** `mcp-server/*.py`, `tools/build_index.py`, `verify.py`, `se_x_top.py`, `tests/`, `docker-compose.yml`, `docker-compose.override.example.yml`, `.env.example`, `config/settings.yml`, `.github/workflows/ci.yml`, `clients/*.example`, `README.md`, `AGENTS.md`, `docs/**`.
- **Trwały stan (source of truth):** `vault/` (bind-mount do kontenera jako `/vault`; w głównym repo ignorowany poza markerami; ma własne repo git). Pliki `.md` z frontmatter `schema: "se-x/v1"` (kontrakt: `schema-se-x-v1.md`).
- **Wygenerowane:** `vault/<topic>/_index.md` (regenerowane po zapisach; nie jest źródłem prawdy).
- **Tymczasowe/poza repo:** indeks ArcticDB (domyślny przykład `lmdb://` podawany jawnie w `--db-uri`), snapshoty z `collect_snapshot` (funkcja; nie jest wywoływana przez CLI).

## 2. Schematy

### 2.1 Usługi i wejścia

```mermaid
graph TB
    subgraph H["Host (loopback)"]
        S8888["SearXNG 127.0.0.1:8888"]
        M8890["MCP 127.0.0.1:8890 (/mcp, /health)"]
        CLI["CLI: verify.py, tools/build_index.py, se_x_top.py"]
    end
    subgraph D["Docker Compose"]
        CORE["core: searxng/searxng:latest (core:8080)"]
        MCP["mcp: python:3.12-slim → server.py"]
        V["volumes: ./config:/etc/searxng, ./vault:/vault"]
    end
    S8888 <--> CORE
    M8890 <--> MCP
    MCP -->|"SEARXNG_URL=http://core:8080"| CORE
    MCP -->|"VAULT_DIR=/vault"| V
    CLI --> S8888
    CLI --> M8890
```

### 2.2 Przepływ runtime (MCP)

```mermaid
graph LR
    subgraph Tools["Narzędzia MCP"]
        SS[search_sources]
        SV[search_vault]
        SAVE[save_source_to_md / save_many]
        READ[read_url_clean / save_research_note]
        VLT[list_topics / topic_overview / search_health]
    end
    subgraph Helpers["Moduły pomocnicze"]
        FE[fetcher.py]
        TU[text_utils.py]
        FM[frontmatter.py]
        VS[vault_store.py]
        SUP[search_support.py]
    end
    subgraph Ext["Zewnętrzne / dane"]
        SX["SearXNG /search,/healthz"]
        VAULT["vault/*.md + _index.md"]
    end
    SS --> SUP
    SS --> FE
    SS --> SX
    SV --> VS
    SV --> FM
    SV --> TU
    SAVE --> FE
    SAVE --> VS
    SAVE --> TU
    READ --> FE
    READ --> VS
    VLT --> SUP
    VS --> VAULT
    SAVE -.->|regeneruje| VAULT
```

### 2.3 Pipeline indeksu (offline, opcjonalny)

```mermaid
graph TB
    V["vault/*.md"] --> CR["collect_rows() (clean-step ADR-003)"]
    V --> CS["collect_snapshot() (sha256+mtime)"]
    CR --> J["--json → stdout"]
    CR --> DF["DataFrame (pandas)"]
    DF --> ADB["ArcticDB (lmdb://..., lib research, symbol vault_rows)"]
```

## 3. Martwe / planowane (nieaktywne)

- `_exports/`, `export_topic`, `get_vault_note`, `refresh_source`, `search_index` — planowane (ADR-001), brak implementacji.
- `prep_data.py`, `arb_proto.py` — historyczne nazwy z ADR/planów; zastąpione przez `tools/build_index.py`.
- PDF/pypdf — brak wsparcia; `fetcher` akceptuje tylko HTML.

## 4. Dokumentacja powiązana

- [../WHY.md](../WHY.md) — dlaczego projekt ma sens (timeless core / anty-wzorce).
- [operations.md](operations.md) — runbook (start, env, troubleshooting).
- [development.md](development.md) — dev/test, constraints, pipeline indeksu (opcjonalny).
- [contributing.md](contributing.md) — PR/commity/ADR.
- [TODO-deps.md](TODO-deps.md) — audyt zależności (zamknięte punkty P1–P3).
- `collect_snapshot` — funkcja istnieje, nie jest wywoływana przez CLI `build_index.py` (tylko testy).
- `_atomic_create` — helper w `vault_store.py` (testy); brak wywołań produkcyjnych.
- `vault/_inbox/`, `vault/syntheses/` — katalogi placeholder (marker `.gitkeep`).

## 4. Zasady utrzymania (żeby dokumentacja nie rozjechała się)

- **Źródło prawdy:** kod + `docker-compose.yml` + `config/` + testy. Zmiana zachowania = aktualizacja `README.md` i (gdy dotyczy architektury) `docs/architecture.md` w tym samym PR.
- **ADR:** decyzje architektoniczne w `docs/adr/ADR-00x-*.md`; nie przepisywać historii, dodawać sekcję „Obecny stan” przy istotnym rozjeździe.
- **Kontrakt narzędzi:** `verify.py` Gate B + `tests/test_tool_contract.py` muszą odzwierciedlać realną listę narzędzi; dodanie/usunięcie narzędzia = aktualizacja obu + README.
- **Prefiksy statusowe:** stabilny kontrakt; nowe prefiksy dopisać do README i testów.
- **Weryfikacja po zmianach:** `python3 -m py_compile mcp-server/*.py tools/*.py verify.py && pytest -q` (CI) + `python3 verify.py` (e2e, gdy działa stack).
