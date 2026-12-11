# Development

Praktyczny poradnik dla pracy nad kodem. README jest narracyjne; architektura jest w `docs/architecture.md`.

## Wymagania

- Python **3.12+** (docelowo 3.12; zgodne z `mcp-server/Dockerfile` i CI).
- Docker + Docker Compose (do pełnego stacka i `verify.py` e2e).
- `uv` opcjonalnie (regeneracja constraints).

## Instalacja zależności (lokalnie)

Osobne pliki dla osobnych celów (świadomie). Wspieramy `pip` i `uv` (oba działają; constraints są commitowane).

### Opcja A: pip

```bash
# runtime serwera MCP
python3 -m pip install -r mcp-server/requirements.txt

# dev/testy (CI używa tego pliku)
python3 -m pip install -r requirements-dev.txt

# TUI (eksperymentalne) + deps serwera potrzebne do importów
python3 -m pip install -r requirements-top.txt

# pipeline indeksu (opcjonalnie, ADR-002/003)
python3 -m pip install -r requirements-index.txt
```

### Opcja B: uv

```bash
uv venv .venv
uv pip install -r requirements-dev.txt -c constraints-dev.txt

# opcjonalnie (zamiast dev-only): osobne zestawy
uv pip install -r mcp-server/requirements.txt -c constraints.txt
uv pip install -r requirements-top.txt -c constraints-dev.txt
uv pip install -r requirements-index.txt -c constraints-dev.txt
```

Uruchamianie komend przez `uv` (bez ręcznej aktywacji venv):

```bash
uv run python -m pytest -q
uv run python verify.py
uv run python mcp-server/server.py
```

Pliki constraints (reprodukowalność, dev-only workflow):
- `constraints.txt` — runtime (`mcp-server/requirements.txt`)
- `constraints-dev.txt` — dev/index/tui (`requirements-dev.txt`, `requirements-index.txt`, `requirements-top.txt`)

Regeneracja (przykład):

```bash
uv pip compile mcp-server/requirements.txt --universal -o constraints.txt
uv pip compile requirements-dev.txt requirements-index.txt requirements-top.txt --universal -o constraints-dev.txt
```

## Komendy (codzienna praca)

```bash
# kompilacja/składnia
python3 -m py_compile mcp-server/*.py tools/*.py verify.py

# testy jednostkowe (nie wymagają Dockera)
python3 -m pytest -q

# konfiguracja compose
docker compose config --quiet

# pełna weryfikacja e2e (wymaga działającego stacka)
docker compose build mcp && docker compose up -d
python3 verify.py
```

CI (`.github/workflows/ci.yml`) uruchamia: `py_compile`, instalację z `requirements-dev.txt`, `pytest -q`, oraz budowę/uruchomienie compose + `verify.py`.

## Struktura katalogów (skrót)

| Ścieżka | Rola |
|---|---|
| `mcp-server/` | serwer MCP i narzędzia (`server.py` = composition root) |
| `mcp-server/tools_*.py` | implementacje narzędzi MCP |
| `mcp-server/vault_store.py` | zapis/odczyt vault, dedup, `_index.md` |
| `mcp-server/fetcher.py` | fetch + SSRF guard + ekstrakcja |
| `config/` | konfiguracja SearXNG |
| `tests/` | pytest (unit/contract) + `tests/fixtures/` |
| `tools/build_index.py` | offline pipeline clean-step/snapshot/ArcticDB (opcjonalny) |
| `docs/` | architektura, ADR, runbooki |
| `vault/` | dane lokalne (osobne repo git; nie część kodu) |

Mapowanie przepływów: [architecture.md](architecture.md).

## Makefile (skrót)

```bash
make help
make install-dev
make compile
make test
```

## Pipeline indeksu (opcjonalny, eksperymentalny)

`tools/build_index.py` realizuje clean-step (ADR-003) i opcjonalny zapis do ArcticDB (ADR-002). Domyślnie bezpieczny jest tryb JSON:

```bash
python3 tools/build_index.py --vault tests/fixtures/vault --json
```

Zapis do ArcticDB (wymaga `requirements-index.txt`; podaj lokalny URI, bez ścieżek absolutnych w artefaktach):

```bash
python3 tools/build_index.py --vault <vault_dir> --db-uri lmdb://<lokalna-sciezka> --lib research --symbol vault_rows
```

## TUI (`se_x_top.py`) — eksperymentalne

```bash
python3 -m pip install -r requirements-top.txt
python3 se_x_top.py
```

Wymaga TTY. Zależność: [pyTermTk](https://github.com/ceccopierangiolieugenio/pyTermTk) — *Python Terminal Toolkit, a Spiced Up Cross Compatible TUI Library 🌶️* (tak, pasuje do żartu z nazwą Se-X).

## Uwagi o zależnościach / proxy

- SOCKS proxy (`socks://...`) nie jest obecnie deklarowanym zakresem wsparcia MCP. Nie dodajemy `PySocks` "dla ściszenia warningu".
- Jeśli kiedyś dodamy wsparcie SOCKS, zrób to świadomie: zależność + constraints + test realnego proxy + dokumentacja konfiguracji.
- Ostrzeżenie `urllib3 ... socks ... PySocks` w testach lokalnych może pochodzić ze środowiska Pythona i nie oznacza, że Se-X MCP wymaga SOCKS.

## Ograniczenia projektu (ważne przy zmianach)

- Zero bazy danych dla MCP; `vault/` to source of truth.
- Porty tylko na `127.0.0.1`; tylko `http/https`.
- Brak ścieżek absolutnych w artefaktach (wyjątek: lokalny override compose).
- Status-prefiksy narzędzi są kontraktem (testy/klienci na tym polegają).
- Zachowuj styl: małe moduły, bez `Any`, bez `type: ignore`, bez szerokich `except` poza uzasadnionymi miejscami.
- Nie osłabiaj `verify.py`.
