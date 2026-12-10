# ToDoZmiany-2.md — Se-X MCP: plan wykonawczy (część II z IV)

> Powrót do [ToDoZmiany.md](ToDoZmiany.md) · Decyzja: [ADR-001](docs/adr/ADR-001-se-x-mcp-evolution.md)
> Zakres: **Faza P2 — wyszukiwanie i ekstrakcja (T-011…T-020)**.

---

## Faza P2 — Wyszukiwanie i ekstrakcja

### T-011 — Profile wyszukiwania w `search_sources`
- **Gdzie:** `mcp-server/server.py` (`search_sources`)
- **Co:** Dodać parametr `profile: str = "general"` z wartościami `general|news|docs|academic|pl`, mapowany na `language`, `categories` i opcjonalnie `time_range` SearXNG.
- **Jak:** Profil to cienka warstwa nad istniejącymi parametrami; jawnie przekazane `language`/`categories` mają pierwszeństwo nad profilem. **Nie hardkodować listy silników** (zakaz z manifestu). Nieprawidłowy profil → `INVALID_PROFILE:` z listą dozwolonych.
- **Efekt:** `search_sources(query, profile="academic")` zwraca wyniki z odpowiednimi parametrami; linia `Results:` pokazuje użyty profil.
- **Weryfikacja:** `pytest -q tests/test_search.py` (nowe testy profili) + `python3 verify.py` (Gate D).
- **Zależności:** brak.
- **Status:** [ ]

### T-012 — Dedup i filtrowanie wyników SearXNG
- **Gdzie:** `mcp-server/server.py` (`search_sources`, helpery `_normalize_url`/`_url_hash`)
- **Co:** Deduplikacja wyników po znormalizowanym URL-u; parametr `exclude_domains: list[str] | None = None`; co najwyżej 2 wyniki z jednej domeny, jeśli kandydatów jest więcej.
- **Jak:** Filtracja przed ucięciem do `max_results`; zachować numerację `1. 2. ...` i pola `URL:`, `Engines:`, `Snippet:`. Prefiksy bez zmian.
- **Efekt:** Brak powtórzeń tego samego URL-a w jednej odpowiedzi; wyniki z wykluczonych domen nie pojawiają się.
- **Weryfikacja:** `pytest -q tests/test_search.py` (test duplikatów i exclude_domains).
- **Zależności:** T-011.
- **Status:** [ ]

### T-013 — Cross-topic recall w `search_sources`
- **Gdzie:** `mcp-server/server.py` (`search_sources`)
- **Co:** Parametr `recall_scope: str = "topic"` z wartościami `topic|all`; przy `all` dodawać sekcję `Related in vault (N)` z dopasowaniami w innych topicach (po `_tokens` i `_stem_count` na tytułach/tagach).
- **Jak:** Istniejąca sekcja `Already in vault (N)` zostaje bez zmian. Related lista ograniczona do 5 pozycji, format `- <relpath> | <title>`. Bez DB i bez wektorów.
- **Efekt:** Agent widzi „podobne już zapisane” także poza aktualnym tematem, przed wydaniem zapytania do sieci.
- **Weryfikacja:** `pytest -q tests/test_search.py` (fixture z dwoma topicami).
- **Zależności:** brak (używa istniejących helperów).
- **Status:** [ ]

### T-014 — `read_url_clean` z `focus_query`
- **Gdzie:** `mcp-server/server.py` (`read_url_clean`, `_snippet`)
- **Co:** Dodać `focus_query: str = ""`; gdy podany, zwracać okna wokół trafień wygenerowane `_snippet`, nie pierwsze N znaków.
- **Jak:** `max_chars` pozostaje twardym limitem sumarycznym; brak trafień → fallback do głowy tekstu bez błędu. Nagłówek `# title` i `Source:` bez zmian; znacznik `[TRUNCATED ...]` bez zmian.
- **Efekt:** Dla artykułu 50 tys. znaków zapytanie „mcp” zwraca fragmenty zawierające „mcp”, a nie wstęp.
- **Weryfikacja:** `pytest -q tests/test_search.py` (test focus i fallbacku).
- **Zależności:** T-005 (guard fetchu).
- **Status:** [ ]

### T-015 — Ekstrakcja według typu treści
- **Gdzie:** `mcp-server/server.py` (`_fetch_url`, `_is_html_content_type`, `_extract_markdown`, `save_source_to_md`, `read_url_clean`)
- **Co:** Rozróżnić `text/html`/`application/xhtml+xml` (trafilatura), `text/plain` i `text/markdown` (bezpośrednio), `application/pdf` (opcjonalny `pypdf` z graceful fallback). Pozostałe typy → `FAILED_EXTRACTION: unsupported content-type <ct>`.
- **Jak:** Zachować `MAX_FETCH_BYTES` i `FETCH_TIMEOUT`. Dla PDF zapisywać `content_type` i `extractor: pypdf` w frontmatterze. Guard z T-005 obowiązuje dla każdego typu.
- **Efekt:** Zapisanie PDF kończy się `SAVED:` z poprawną treścią albo `FAILED_EXTRACTION:` z powodem — nigdy pustym plikiem.
- **Weryfikacja:** `pytest -q tests/test_extract.py` (mockowane typy treści) + `python3 verify.py` (Gate C).
- **Zależności:** T-005, T-010, T-016.
- **Status:** [ ]

### T-016 — Dependency dla PDF i jego graceful degradation
- **Gdzie:** `mcp-server/requirements.txt`, `mcp-server/Dockerfile`
- **Co:** Dodać `pypdf>=5,<7`; przy braku modułu lub błędzie parsowania zwracać `FAILED_EXTRACTION`, nie wywalać serwera.
- **Jak:** Import wewnątrz funkcji ekstrakcji, w `try/except ImportError`; bez zmiany bazowego obrazu `python:3.12-slim`.
- **Efekt:** `docker compose build mcp` przechodzi; serwer startuje nawet gdy PDF jest nieczytelny.
- **Weryfikacja:** `docker compose build mcp` + `pytest -q tests/test_extract.py`.
- **Zależności:** brak.
- **Status:** [ ]

### T-017 — Nowe narzędzie `search_health`
- **Gdzie:** `mcp-server/server.py` (nowa funkcja z dekoratorem `@mcp.tool()`)
- **Co:** Narzędzie bez argumentów: sprawdza `GET {SEARXNG_URL}/healthz` i przykładowe zapytanie `format=json`; agreguje per-silnik czas i błędy z pola `engines`.
- **Jak:** Prefiksy `SEARCH_HEALTH_OK:` / `SEARCH_HEALTH_DEGRADED:`; brak zmiany istniejących narzędzi. To **9. narzędzie** — zapisać je w `tests/test_tool_contract.py` (T-020), ale Gate B aktualizujemy dopiero w T-036.
- **Efekt:** `search_health()` zwraca listę silników z statusem, bez zgadywania ich listy w kodzie.
- **Weryfikacja:** `pytest -q tests/test_search.py` + ręczne wywołanie przez klienta MCP.
- **Zależności:** brak.
- **Status:** [ ]

### T-018 — Rozszerzenie `/health` o diagnostykę
- **Gdzie:** `mcp-server/server.py` (`health`)
- **Co:** Dodać klucze `searxng_ok: bool` i `tool_count: int`; zachować `status`, `searxng_url`, `vault`, `product`.
- **Jak:** Lekki `GET {SEARXNG_URL}/healthz` z krótkim timeoutem; błąd → `searxng_ok: false`, status HTTP nadal 200 (nie psuć healthchecku kontenera).
- **Efekt:** `curl /health` pokazuje gotowość całego stosu jednym requestem.
- **Weryfikacja:** `python3 verify.py` (Gate B bez failed) + `curl -s .../health`.
- **Zależności:** T-004, T-017.
- **Status:** [ ]

### T-019 — Testy jednostkowe ścieżki P2
- **Gdzie:** `tests/test_search.py`, nowy `tests/test_extract.py`
- **Co:** Pokryć: profile, nieprawidłowy profil, dedup, `exclude_domains`, `recall_scope`, `focus_query` i fallback, typy treści, PDF z mockiem, komunikaty błędów.
- **Jak:** Styl testów zgodny z istniejącymi (AAA + docstring „Given / when / then”); zero realnych requestów sieciowych.
- **Efekt:** `pytest -q` przechodzi bez żadnych pominięć.
- **Weryfikacja:** `pytest -q` → 0 failed.
- **Zależności:** T-011…T-016.
- **Status:** [ ]

### T-020 — Kontrakt narzędzi w testach
- **Gdzie:** nowy plik `tests/test_tool_contract.py`
- **Co:** Snapshot nazw narzędzi i ich parametrów (domyślnych); stała `EXPECTED_TOOLS` aktualizowana przy każdym nowym narzędziu.
- **Jak:** Test porównuje zarejestrowane narzędzia FastMCP do listy; nie duplikuje asercji z `verify.py`, ale wykrywa przypadkowe usunięcie parametru.
- **Efekt:** Zmiana kontraktu bez aktualizacji testu natychmiast staje się failed testem.
- **Weryfikacja:** `pytest -q tests/test_tool_contract.py` → 0 failed (na tym etapie: 9 narzędzi).
- **Zależności:** T-017.
- **Status:** [ ]

---

**Następny plik:** [ToDoZmiany-3.md — część III: vault jako baza wiedzy (T-021…T-030)](ToDoZmiany-3.md)
