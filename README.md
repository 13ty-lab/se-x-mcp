# Se-X MCP — prywatny research MCP

Lokalny stos dwóch kontenerów: **SearXNG** (zwiadowca, `127.0.0.1:8888`) i **serwer MCP**
(`127.0.0.1:8890/mcp`). Sieć jest tylko źródłem; trwałym magazynem jest `vault/` z plikami `.md`.
Bez bazy danych, bez chmury, bez kluczy API.

```
klient (opencode / pi / terminal)
        │  MCP streamable HTTP
        ▼
127.0.0.1:8890/mcp  ──HTTP──▶  127.0.0.1:8888 (SearXNG)
        │
        ▼
./vault/<temat>/YYYY-MM-DD-<slug>-<hash8>.md
```

## Szybki start

Wymagania: Docker ≥ 24, Docker Compose ≥ 2.24 (dla `!reset` w fallbacku), Python 3.10+ tylko do
`verify.py`. Porty 8888 i 8890 muszą być wolne.

Jeśli któryś port jest zajęty, nie edytuj `docker-compose.yml` — ustaw `CORE_PORT` (domyślnie
8888) i `MCP_PORT` (domyślnie 8890) w środowisku lub w lokalnym, ignorowanym przez git pliku
`.env` (zawiera też `SEARXNG_SECRET`, wymagany przez SearXNG — generuj np. przez
`python3 -c 'import secrets; print(secrets.token_hex(32))'`):

```bash
echo 'CORE_PORT=18888' >> .env
docker compose up -d
CORE_URL=http://127.0.0.1:18888 python3 verify.py   # Gate A-D, oczekiwane: 0 failed
```

```bash
cd searxng-research-mcp
docker compose build
docker compose up -d
docker compose ps                     # oba serwisy: (healthy)
curl -s http://127.0.0.1:8890/health  # {"status":"ok",...}
python3 verify.py                     # Gate A-D, oczekiwane: 0 failed
```

Zatrzymanie: `docker compose down` (dane w `vault/` zostają; cache SearXNG w wolumenie
`searxng-cache`). Pełny reset cache: `docker compose down -v`.

Działa tak samo na Linux, macOS (Docker Desktop), WSL2 i Windows (Docker Desktop). W repo nie ma
ścieżek absolutnych — bind mount to `./vault:/vault`.

## Weryfikacja

`verify.py` używa wyłącznie biblioteki standardowej i sprawdza cztery bramki:

| Bramka | Co sprawdza |
|---|---|
| A | `/healthz` SearXNG = 200 oraz `/search?format=json` zwraca ≥1 wynik |
| B | `/health` MCP, `initialize` (protokół `2025-03-26`), `tools/list` zawiera 8 wymaganych narzędzi (zarejestrowanych jest 9) |
| C | zapis `https://example.com` do `vault/_verify_test/`, poprawny frontmatter, recall-first (`Already in vault` widzi zapisany plik), dedup `?utm_source=test` → `ALREADY_SAVED`, 1 plik, sprzątanie katalogu testowego |
| D | 6 zapytań (3 PL, 3 EN) — każde ≥1 wynik, brak realnych 429/403/CAPTCHA |

Zmienne środowiskowe: `CORE_URL` (domyślnie `http://127.0.0.1:8888`), `MCP_URL`
(`http://127.0.0.1:8890`), `VAULT_DIR` (domyślnie `./vault` obok skryptu). Kody wyjścia: `0` = PASS,
`1` = FAIL.

## Narzędzia MCP

| Narzędzie | Argumenty | Rola |
|---|---|---|
| `search_sources` | `query`, `language=None`, `categories=None`, `max_results=8`, `topic_slug=None`, `profile='general'`, `exclude_domains=None`, `recall_scope='topic'` | Oświecenie: lista kandydatów (tytuł, URL, silniki, urywek). Profile `general|news|docs|academic|pl`, dedup URL i `exclude_domains`; `topic_slug` dodaje `Already in vault (N)`, `recall_scope='all'` dodaje `Related in vault (N)`. |
| `save_source_to_md` | `url`, `topic_slug='general'`, `query=''`, `tags=None` | Zatrzymanie promienia: pobiera, czyści (trafilatura), zapisuje `.md` z frontmatterem. Dedup po znormalizowanym URL i po finalnym URL po redirectach. |
| `save_many` | `urls`, `topic_slug='general'`, `query=''`, `tags=None` | Batch zapisu do 10 URL sekwencyjnie; per-URL `SAVED` / `ALREADY_SAVED` / błędy; nagłówek `MANY_SAVED (x saved, y already, z failed of N):`. |
| `read_url_clean` | `url`, `max_chars=12000`, `focus_query=''` | Mignięcie: czysty tekst bez zapisu; `focus_query` zwraca fragmenty wokół trafień zamiast pierwszych znaków. |
| `save_research_note` | `topic_slug`, `filename`, `content`, `mode='overwrite'`, `query=''`, `sources=None` | Złożenie mapy: synteza/tabela jako zwykły `.md` w `vault/`. `mode`: `overwrite` \| `append` \| `create`. |
| `search_vault` | `query`, `topic_slug=None`, `limit=10`, `explain=False` | Pamięć: pełnotekstowe wyszukiwanie po zapisanych `.md` (tytuł, źródło, tagi, treść); `topic_slug` zawęża temat; `explain=True` dodaje linię `Score:` z rozbiciem punktacji; wyniki z `Path`, `Kind`, `Snippet`. `NO_VAULT_MATCHES`, `NO_TOPIC`. |
| `search_health` | (bez argumentów) | Radar: `/healthz` + przykładowe zapytanie; `SEARCH_HEALTH_OK:` z liczbą wyników i engine counts albo `SEARCH_HEALTH_DEGRADED:` z powodami. |
| `list_topics` | (bez argumentów) | Nawigacja: lista tematów w vault — `- topic | n_files | last_saved | top5 tagi`; pusty vault → `(none)`. |
| `topic_overview` | `topic_slug` | Widok tematu: per plik `- relpath | title | date | chars | source_url` + sekcja tagów; pusty temat → `NOTE: topic is empty`, nieistniejący → `(none)`. |

Dodatkowo `GET http://127.0.0.1:8890/health` → `{status, searxng_url, vault, ssrf_guard}`.

Odpowiedzi są tekstowe i mają stałe prefiksy: `SAVED:`, `ALREADY_SAVED:`, `NOTE_SAVED:`,
`SEARCH_FAILED:`, `INVALID_URL`, `FETCH_BLOCKED`, `INVALID_PROFILE`, `INVALID_RECALL_SCOPE`,
`FETCH_FAILED`, `FAILED_EXTRACTION`, `SAVE_FAILED`, `NOTE_EXISTS`,
`SEARCH_HEALTH_OK:`, `SEARCH_HEALTH_DEGRADED:`.
Klient powinien sprawdzać prefiks, nie zakładać sukcesu.

## Pliki w `vault/`

Nazwa: `vault/<temat>/YYYY-MM-DD-<tytul-slug>-<sha1(normalized_url)[:8]>.md`.

Każdy temat zawiera też generowany `vault/<temat>/_index.md`: tabelę `| data | tytuł | znaki | URL |`
z lokalnymi linkami `[title](file.md)`. Przebudowywany po zapisach; frontmatter plików źródłowych
nie jest modyfikowany. Generowany indeks jest pomijany przez `search_sources` i `search_vault`.

```yaml
---
title: Example Domain
source_url: https://example.com
normalized_url: https://example.com/
fetched_at: 2026-12-07T13:00:13.960010Z
topic: _verify_test
query: verify gate c
tags: [verify]
---
```

Syntezy (`save_research_note`) mają `created_at`, `sources` i `kind: synthesis`. Plik jest czytelny
bez narzędzi: można go otworzyć w Obsidianie, wkleić do NotebookLM albo edytować ręcznie.

Normalizacja URL (dedup): lowercase scheme/host, usunięcie portów 80/443, fragmentu, parametrów
`utm_*`, `fbclid`, `gclid`, `msclkid`, `mc_cid`, `mc_eid`, `_hsenc`, `_hsmi`, `ref`, `ref_src`,
sortowanie query i końcowego `/`. Dodatkowo drugi hash z finalnego URL-a po redirectach.

## Fallback: sieć hosta

Gdy publikacja portów nie działa (np. specyficzna konfiguracja WSL), użyj trybu host-network:

```bash
cp docker-compose.override.example.yml docker-compose.override.yml
docker compose up -d
```

Override ustawia `network_mode: host` dla obu serwisów, czyści `ports` (`!reset`) i przestawia
SearXNG na `127.0.0.1:8888` oraz MCP na `127.0.0.1:8890`. Wymaga Compose ≥ 2.24.

## Klienci

Gotowe przykłady: `clients/opencode.jsonc.example`, `clients/pi-mcp.json.example`.

**opencode** — wpis w `~/.config/opencode/opencode.json(c)` w standardowym formacie `mcp.<nazwa>`
(tak przetestowano: `opencode mcp list` → `searxng-research connected`). Jeśli Twoja instalacja
używa zagnieżdżonego `mcp.servers`, przenieś wpis pod `servers`:

```jsonc
{
  "mcp": {
    "searxng-research": {
      "type": "remote",
      "url": "http://127.0.0.1:8890/mcp",
      "enabled": true
    }
  }
}
```

**pi** — jedna komenda zapisuje globalny config (w tym środowisku
`~/pi-workspace/pi-agent/mcp.json`; standardowo `~/.pi/agent/mcp.json`):

```bash
pi mcp add searxng-research --url http://127.0.0.1:8890/mcp
pi mcp list
```

Nowa sesja klienta powinna widzieć 9 narzędzi (`search_sources`, `save_source_to_md`,
`save_many`, `read_url_clean`, `save_research_note`, `search_vault`, `search_health`,
`list_topics`, `topic_overview`).

## `se-x top` — dashboard w terminalu

Opcjonalny, lokalny widok tematów, świeżości i stanu silników SearXNG (nowy Eksplorator
dla vaultu). Zbudowany na **[pyTermTk](https://github.com/ceccopierangiolieugenio/pyTermTk)**
— terminal toolkit inspirowany Qt, z własnym layoutem i tabelami. Wymaga go osobno,
serwer MCP bez niego działa:

```bash
python3 -m pip install -r requirements-top.txt
python3 se_x_top.py          # r = odśwież, q = wyjście; auto-refresh co 5 s
```

Dashboard czyta bezpośrednio `vault/` i sonduje `127.0.0.1:8888` oraz `127.0.0.1:8890`.
Gdy stack nie działa, pokazuje `SEARCH_HEALTH_DEGRADED:` zamiast błędu. Zero bazy, zero kluczy.

## Eksport do NotebookLM / Obsidiana

`vault/` to zwykłe pliki. Wskaż katalog jako vault w Obsidianie albo spakuj temat:

```bash
tar -czf temat.tar.gz vault/<temat>
```

Do NotebookLM wgraj wybrane `.md` — frontmatter zostaje jako kontekst (tytuł, źródło, data,
pytanie). Nie ma eksportu binarnego ani bazy do migracji.

## Struktura repo

```
docker-compose.yml                  # core (SearXNG) + mcp
docker-compose.override.example.yml # fallback host-network
config/settings.yml                 # overlay SearXNG (use_default_settings)
mcp-server/server.py                # FastMCP, 9 narzędzi + /health (composition root)
mcp-server/tools_*.py               # narzędzia; config.py, text_utils.py, vault_store.py, fetcher.py, frontmatter.py
mcp-server/requirements.txt
mcp-server/Dockerfile
se_x_top.py                         # opcjonalny TUI: tematy + radar SearXNG
requirements-top.txt                # pyTermTk dla se_x_top.py
verify.py                           # Gate A-D, tylko stdlib
tests/                              # pytest jednostki
clients/                            # przykłady konfiguracji klientów
AGENTS.md                          # zasady pracy dla agenta
.gitignore                         # ignorowane pliki deweloperskie
vault/                              # trwały magazyn (poza gitem)
```

## Silniki SearXNG

`config/settings.yml` jawnie włącza `brave`, `bing`, `mojeek`, `startpage` (obok domyślnych
`google cse` i `duckduckgo`), usuwa onionowe `ahmia` i `torch`, a `wikidata` wyłącza
(timeouty/429). `contact_url` jest wymagane przez silniki `wikipedia`/`wikidata`/`openstreetmap`.
DuckDuckGo sporadycznie zwraca CAPTCHA — pozostałe silniki pokrywają wynik.

Po każdej zmianie `settings.yml` odtwórz kontener: `docker compose up -d --force-recreate core`
(Compose nie śledzi plików konfiguracyjnych).

## Rozwiązywanie problemów

| Objaw | Co zrobić |
|---|---|
| `port is already allocated` | Ustaw `CORE_PORT`/`MCP_PORT` w `.env` (bez edycji repo) albo użyj fallbacku host-network. |
| `verify.py`: `/search` zwraca non-JSON, a `/healthz` działa | Na porcie stoi inny proces, nie SearXNG. Sprawdź `CORE_URL`/`CORE_PORT` i `docker compose ps`. |
| `searxng` restartuje się | `docker compose logs core`; najczęściej zły `config/settings.yml` — sprawdź `docker compose config --quiet`. |
| MCP `unhealthy` | `docker compose logs mcp`; sprawdź, czy `SEARXNG_URL` wskazuje `http://core:8080`. |
| Puste/nic nie zapisane | Strona JS lub PDF → `FAILED_EXTRACTION` (v1 nie obsługuje PDF/Playwright). |
| 429 / CAPTCHA od silnika | `limiter: false` jest ustawione; poczekaj lub zawęź `categories`/`language`. |
| WSL: porty niewidoczne z Windowsa | `docker-compose.override.yml` z `network_mode: host`. |

## Bezpieczeństwo

Oba porty są publikowane wyłącznie na `127.0.0.1`. `public_instance: false`, `limiter: false`
(instancja prywatna), `image_proxy: false`. `server.secret_key` nie jest ustawiony w
`config/settings.yml` (żeby nie publikować sekretu w repo) — przekazuj go przez zmienną
środowiskową `SEARXNG_SECRET` (np. w pliku `.env` w katalogu projektu; klucz generuj np. przez
`python3 -c 'import secrets; print(secrets.token_hex(32))'`). Serwer MCP przyjmuje tylko
`http`/`https`; brak auth jest świadomym założeniem single-user.
