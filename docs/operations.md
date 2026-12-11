# Operacje i uruchamianie (runbook)

Ten dokument jest praktycznym uzupełnieniem `README.md`. README jest celowo narracyjne; tutaj jest „jak to odpalić i utrzymać”.

## Model działania (krótko)

- **SearXNG (`core`)** szuka kandydatów w sieci.
- **MCP (`mcp`)** wystawia narzędzia pod `/mcp` (Streamable HTTP) i zapisuje/czyta wiedzę z `vault/`.
- **`vault/`** to źródło prawdy (pliki `.md`). MCP nie używa bazy danych.

Szczegóły przepływów: [architecture.md](architecture.md).

## Wymagania

- Docker + Docker Compose (zalecane).
- Python 3.12+ (do `verify.py`, testów i narzędzi lokalnych) — zgodne z Dockerfile/CI.
- Opcjonalnie `uv` (do regeneracji plików constraints).

## Szybki start (Docker)

```bash
cp .env.example .env
# ustaw SEARXNG_SECRET (wymagane)
python3 -c 'import secrets; print(secrets.token_hex(32))'  # przykładowy generator
docker compose config --quiet
docker compose build mcp && docker compose up -d
docker compose ps
python3 verify.py
```

Oczekiwane: oba serwisy `healthy`, `verify.py` kończy się `exit 0` i raportuje `0 failed`.

## Endpointy (domyślnie, loopback)

| Usługa | Adres |
|---|---|
| SearXNG | `http://127.0.0.1:8888` |
| MCP (Streamable HTTP) | `http://127.0.0.1:8890/mcp` |
| MCP health | `http://127.0.0.1:8890/health` |

Porty są bindowane wyłącznie na `127.0.0.1` (patrz `docker-compose.yml`).

## Konfiguracja (`.env`)

Źródło: `.env.example` + `mcp-server/config.py` + `docker-compose.yml`.

| Zmienna | Wymagana | Domyślna | Cel / uwagi |
|---|---:|---|---|
| `SEARXNG_SECRET` | tak | pusta | sekret SearXNG; ustaw przed startem |
| `CORE_PORT` | nie | `8888` | port hosta dla SearXNG |
| `MCP_PORT` | nie | `8890` | port hosta dla MCP |
| `VAULT_DIR` | nie | `./vault` | lokalnie; w kontenerze MCP nadpisywane na `/vault` |
| `MAX_FETCH_BYTES` | nie | `5242880` | limit bajtów pobierania |
| `FETCH_TIMEOUT` | nie | `30` | timeout fetch (sekundy) |
| `SE_X_ALLOW_PRIVATE_FETCH` | nie | `0` | `1` wyłącza globalnie blokadę prywatnych/localhost adresów w fetchu. **Tylko lokalny debug / świadomie**; domyślnie zostaw `0` (SSRF guard). Gdy `1`, `/health` raportuje `ssrf_guard=false`. |

## Weryfikacja (Gate A–D)

`verify.py` używa wyłącznie stdlib i sprawdza:

- **A**: SearXNG `/healthz` + `/search?format=json` zwraca >=1 wynik.
- **B**: MCP `/health`, `initialize` (protokół `2025-03-26`), `tools/list` zawiera 9 wymaganych narzędzi.
- **C**: zapis `https://example.com` do `vault/_verify_test/`, frontmatter, recall-first, dedup (`?utm_source=test` -> `ALREADY_SAVED`), sprzątanie.
- **D**: 6 zapytań (3 PL, 3 EN) — każde >=1 wynik, brak realnych 429/403/CAPTCHA.

Zmienne: `CORE_URL` (domyślnie `http://127.0.0.1:8888`), `MCP_URL` (`http://127.0.0.1:8890`), `VAULT_DIR` (`./vault`). Kody: `0` = PASS, `1` = FAIL.

```bash
python3 verify.py
```

## Vault (higiena operacyjna)

- `vault/` jest lokalnym magazynem wiedzy i ma **własne repo git**; główne repo ignoruje `vault/**`.
- Nie modyfikuj `vault/` ręcznie poza świadomą pracą na danych; katalog `_verify_test` jest używany/sprzątany przez `verify.py`.
- `_index.md` w tematach jest generowany przy zapisach — nie traktuj go jako źródła prawdy.
- Zmiany w vault commituj tylko za wyraźną zgodą użytkownika i osobno od commitów kodu.

## Typowe problemy

| Objaw | Co sprawdzić |
|---|---|
| SearXNG unhealthy / puste wyniki | `docker compose logs core`, `curl http://127.0.0.1:8888/healthz`, potem `python3 verify.py` (Gate A/D) |
| MCP unhealthy | `docker compose logs mcp`, `curl http://127.0.0.1:8890/health` |
| `SEARXNG_SECRET is not set` | uzupełnij `.env` i zrób `docker compose up -d` |
| `ALREADY_SAVED` | to dedup (znormalizowany URL / finalny URL po redirect) — oczekiwane |
| Brak wyników w vault | użyj `search_vault` z właściwym `topic_slug`/`query`; sprawdź czy plik istnieje w `vault/` |
| Konflikt portu | zmień `CORE_PORT`/`MCP_PORT` w `.env`, przebuduj/uruchom ponownie |
| Potrzeba fetch do prywatnego hosta (dev) | ustaw `SE_X_ALLOW_PRIVATE_FETCH=1` tylko lokalnie/świadomie; to jest globalny bypass (nie per-request). Po debugowaniu ustaw z powrotem `0` i zrestartuj MCP. |
| Logi SearXNG: `X-Forwarded-For nor X-Real-IP header is set!` / `missing config file: /etc/searxng/limiter.toml` | W tym repo domyślnie `server.limiter=false`, SearXNG jest lokalny i bindowany na loopback (`127.0.0.1`). Takie logi są zwykle nieszkodliwym szumem, o ile `verify.py`/health przechodzą. Nie włączaj limitera tylko po to, żeby uciszyć logi. Jeśli świadomie włączasz `limiter=true` (np. za reverse proxy), dodaj właściwy `limiter.toml` i ustaw zaufane nagłówki proxy (`X-Real-IP` / `X-Forwarded-For`) wyłącznie dla zaufanego proxy. |

## Ograniczenia bezpieczeństwa (nie osłabiaj)

- Tylko `http/https`.
- Porty tylko na loopback.
- SSRF guard domyślnie włączony (`SE_X_ALLOW_PRIVATE_FETCH=0`). Globalny bypass (`=1`) jest tylko debugowy; `/health` pokazuje stan guardu.
- Brak ścieżek absolutnych w artefaktach (wyjątek: lokalny `docker-compose.override*.yml`).
