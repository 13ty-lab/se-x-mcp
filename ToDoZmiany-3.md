# ToDoZmiany-3.md — Se-X MCP: plan wykonawczy (część III z IV)

> Powrót do [ToDoZmiany.md](ToDoZmiany.md) · Decyzja: [ADR-001](docs/adr/ADR-001-se-x-mcp-evolution.md)
> Zakres: **Faza P3 — vault jako baza wiedzy (T-021…T-030)**.

---

## Faza P3 — Vault jako baza wiedzy

### T-021 — Filtry w `search_vault`
- **Gdzie:** `mcp-server/server.py` (`search_vault`)
- **Co:** Dodać addytywne parametry `kind: str | None = None`, `tags: list[str] | None = None`, `date_from: str | None = None`, `date_to: str | None = None`, `sort: str = "relevance"`.
- **Jak:** Puste wartości zachowują obecne zachowanie 1:1. Filtr `kind` czyta frontmatter `kind` (domyślnie `source`); `tags` wymaga dowolnego z podanych; daty porównywać z `fetched_at`/`created_at` w formacie ISO. `sort=recent` sortuje po dacie, `relevance` po obecnym scoringu. Prefiksy bez zmian.
- **Efekt:** `search_vault("mcp", kind="synthesis", date_from="2026-01-01")` zwraca tylko syntezy z podanego okresu.
- **Weryfikacja:** `pytest -q tests/test_vault.py` (nowe testy filtrów).
- **Zależności:** brak.
- **Status:** [ ]

### T-022 — Wykluczanie katalogów `_*` i symlinków ze skanów
- **Gdzie:** `mcp-server/server.py` (`search_vault`, `_topic_md_files`, `is_vault_document`)
- **Co:** Pomijać katalogi zaczynające się od `_` (w tym `_exports`, `_inbox`, `syntheses`) oraz dowiązania symboliczne przy `root.glob("*/*.md")` i `root.iterdir()`.
- **Jak:** Ujednolicić z `is_vault_document`; nie zmieniać nazw plików `_index.md`, `INDEX.md`, `README.md` pomijanych po nazwie. `list_topics` już pomija `_*` — zachować spójność.
- **Efekt:** Zawartość `vault/_exports/` nigdy nie pojawia się w wynikach wyszukiwania ani w `list_topics`.
- **Weryfikacja:** `pytest -q tests/test_vault.py` (fixture z `vault/_exports/x.md`).
- **Zależności:** brak; blokuje T-032.
- **Status:** [ ]

### T-023 — Nowe narzędzie `get_vault_note`
- **Gdzie:** `mcp-server/server.py` (nowa funkcja `@mcp.tool()`)
- **Co:** Bezpieczny odczyt konkretnego pliku: `get_vault_note(path, max_chars=12000)`. Akceptuje `vault/<topic>/<file>.md` albo `<topic>/<file>.md`.
- **Jak:** Rozwiązać ścieżkę względem `_vault().resolve()`, odrzucić `..`, symlinki, pliki poza vaultem i dokumenty niespełniające `is_vault_document`. Zwracać krótkie podsumowanie frontmatteru + treść do `max_chars`. Prefiksy `NOTE_READ:`, `INVALID_PATH:`, `NOT_FOUND:`. To **10. narzędzie**.
- **Efekt:** Agent czyta dokładny plik ze ścieżki zwróconej przez `search_vault`, bez dostępu do systemu plików.
- **Weryfikacja:** `pytest -q tests/test_vault.py` (traversal, symlink, poprawny plik).
- **Zależności:** T-022.
- **Status:** [ ]

### T-024 — Nowe narzędzie `refresh_source`
- **Gdzie:** `mcp-server/server.py` (nowa funkcja `@mcp.tool()`)
- **Co:** `refresh_source(path_or_url)`: jawny re-fetch istniejącego źródła i porównanie `content_hash`. Brak zmian → `UNCHANGED:`; zmiana → nowy plik z sufiksem hashu treści i polem `supersedes: <relpath>`.
- **Jak:** Nie nadpisywać istniejącego pliku. Dla tego wywołania ominąć dedup `_find_existing_by_hash` (inaczej zwróci `ALREADY_SAVED`). Po zapisie wywołać `_render_index`. Użyć guardu z T-005. To **11. narzędzie**.
- **Efekt:** `refresh_source(...)` zwraca `UNCHANGED:` lub `SAVED:` ze ścieżką nowej wersji i informacją o poprzedniej.
- **Weryfikacja:** `pytest -q tests/test_vault.py` (mock `_fetch_url`, dwa stany treści).
- **Zależności:** T-005, T-010, T-022.
- **Status:** [ ]

### T-025 — Linia pochodzenia źródeł w indeksie
- **Gdzie:** `mcp-server/server.py` (`_render_index`, `refresh_source`)
- **Co:** Nowa wersja zapisuje `supersedes`, a `_index.md` pozostaje czytelnym spisem obu wersji (bez zmiany liczby kolumn).
- **Jak:** Nie modyfikować frontmatteru starego pliku; tylko nowy plik niesie relację w przód. Format `| data | tytuł | znaki | URL |` nienaruszony.
- **Efekt:** W `vault/<topic>/_index.md` widać starą i nową wersję jako osobne wiersze.
- **Weryfikacja:** `pytest -q tests/test_render_index.py` + `python3 verify.py` (Gate C sprawdza index).
- **Zależności:** T-024.
- **Status:** [ ]

### T-026 — Bogatszy frontmatter źródła
- **Gdzie:** `mcp-server/server.py` (`save_source_to_md`, `save_research_note`)
- **Co:** Dodać pola `final_url`, `content_hash`, `content_type`, `lang`, `word_count`, `extractor`, `status` dla źródeł oraz `related` dla syntez; `schema: se-x/v1` już z T-010.
- **Jak:** Wszystkie pola opcjonalne przy czytaniu (v0 bez nich działa). `status` przyjmuje `full|partial|paywall` — wyznaczany z długości ekstrakcji i typu treści, bez zgadywania. Żadnych nowych plików konfiguracyjnych.
- **Efekt:** `get_vault_note` i `topic_overview` pokazują metadane jakości bez otwierania treści.
- **Weryfikacja:** `pytest -q tests/test_frontmatter.py` + `python3 verify.py` (Gate C).
- **Zależności:** T-010, T-015.
- **Status:** [ ]

### T-027 — Testy ścieżki P3
- **Gdzie:** nowy plik `tests/test_vault.py`
- **Co:** Pokryć filtry `search_vault`, `sort=recent`, wykluczenia `_*`, `get_vault_note` (poprawny/traversal/symlink), `refresh_source` (unchanged/changed), metadane z T-026.
- **Jak:** Tymczasowy katalog `tmp_path` jako `VAULT_DIR`; bez modyfikowania prawdziwego `vault/`.
- **Efekt:** `pytest -q` przechodzi i nie dotyka magazynu projektu.
- **Weryfikacja:** `pytest -q tests/test_vault.py` → 0 failed.
- **Zależności:** T-021…T-026.
- **Status:** [ ]

### T-028 — Rozszerzenie Gate C o nowe zachowania
- **Gdzie:** `verify.py` (Gate C)
- **Co:** Po zapisie `https://example.com` sprawdzić obecność `schema: se-x/v1`, `content_hash`, `final_url`; odczytać plik przez `get_vault_note` i porównać ścieżkę; zostawić sprzątanie `vault/_verify_test/`.
- **Jak:** Tylko dodawać asercje; nie osłabiać istniejących (recall-first, dedup `?utm_source=test`, 1 plik).
- **Efekt:** Gate C nadal `0 failed` i dodatkowo potwierdza nowy kontrakt.
- **Weryfikacja:** `python3 verify.py` → exit 0.
- **Zależności:** T-023, T-026.
- **Status:** [ ]

### T-029 — Aktualizacja AGENTS.md o nowe narzędzia
- **Gdzie:** `AGENTS.md`
- **Co:** Tabela narzędzi: 8 → 11 (dodać `get_vault_note`, `search_health`, `refresh_source`); zasada „refresh tylko jawnie, nigdy automatycznie”; wskazówka, że `Related in vault` ma pierwszeństwo przed siecią.
- **Jak:** Zostawić twarde ograniczenia i sekcję higieny kontekstu bez zmian.
- **Efekt:** Agent pracujący w repo używa nowych narzędzi zgodnie z przeznaczeniem.
- **Weryfikacja:** `grep -c "^| \`" AGENTS.md` odpowiada liczbie narzędzi; brak „latarnia”.
- **Zależności:** T-017, T-023, T-024.
- **Status:** [ ]

### T-030 — Dokumentacja P3 w README.md
- **Gdzie:** `README.md`
- **Co:** Tabela narzędzi 8 → 11; opisać filtry `search_vault`, `focus_query`, profile, `recall_scope`, `search_health`, `get_vault_note`, `refresh_source` i nowe pola frontmatteru.
- **Jak:** Zachować styl tabeli i sekcję „Pliki w vault/”; przykład frontmatteru uzupełnić o nowe pola.
- **Efekt:** Użytkownik klienta widzi aktualny kontrakt bez czytania kodu.
- **Weryfikacja:** `grep -in latarnia README.md` → 0 trafień; liczba wierszy tabeli = 11.
- **Zależności:** T-021…T-026.
- **Status:** [ ]

---

**Następny plik:** [ToDoZmiany-4.md — część IV: synteza, eksport, domknięcie (T-031…T-040)](ToDoZmiany-4.md)
