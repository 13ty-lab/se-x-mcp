# ToDoZmiany-4.md — Se-X MCP: plan wykonawczy (część IV z IV)

> Powrót do [ToDoZmiany.md](ToDoZmiany.md) · Decyzja: [ADR-001](docs/adr/ADR-001-se-x-mcp-evolution.md)
> Zakres: **Faza P4 — synteza i eksport (T-031…T-035)** oraz **domknięcie (T-036…T-040)**.

---

## Faza P4 — Synteza i eksport

### T-031 — Szablony w `save_research_note`
- **Gdzie:** `mcp-server/server.py` (`save_research_note`)
- **Co:** Dodać parametr `template: str = "none"` z wartościami `none|brief|comparison|reading-list`; szkielety sekcji wstawiane wokół przekazanej treści.
- **Jak:** Domyślnie `none` = obecne zachowanie 1:1. Szablon dodaje nagłówki i puste miejsca, serwer nie wymyśla faktów. Nazwa szablonu trafia do frontmatteru jako `template`. Tryby `overwrite|append|create` i prefiksy bez zmian.
- **Efekt:** Notatka z `template="comparison"` ma stałą tabelę do wypełnienia; brak regresji dla obecnych klientów.
- **Weryfikacja:** `pytest -q tests/test_synthesis.py` (nowy plik).
- **Zależności:** T-010, T-026.
- **Status:** [ ]

### T-032 — Nowe narzędzie `export_topic`
- **Gdzie:** `mcp-server/server.py` (nowa funkcja `@mcp.tool()`)
- **Co:** `export_topic(topic_slug, format="md|tar.gz")` zapisuje artefakt do `vault/_exports/<topic>-<data>.<ext>`. Wariant `md` = pojedynczy context-pack z manifestem, spisem źródeł i względnymi linkami; `tar.gz` = cały katalog tematu.
- **Jak:** Użyć `_slugify` dla nazwy; w archiwum wyłącznie ścieżki względne; limit rozmiaru według `MAX_FETCH_BYTES`; katalog `_exports` wykluczony z wyszukiwania (T-022). Prefiksy `EXPORTED:` / `INVALID_FORMAT:` / `NOT_FOUND:`. To **12. narzędzie**.
- **Efekt:** Gotowy plik do wgrania do NotebookLM/Obsidiana bez bazy i bez konwersji.
- **Weryfikacja:** `pytest -q tests/test_synthesis.py` (zawartość archiwum, brak ścieżek absolutnych).
- **Zależności:** T-022, T-031.
- **Status:** [ ]

### T-033 — Referencje `sources` w syntezach
- **Gdzie:** `mcp-server/server.py` (`save_research_note`)
- **Co:** Traktować `sources` jako ścieżki vault; ścieżki nieprawidłowe nie blokują zapisu, lecz są liczone i raportowane jako `sources_invalid: N` w odpowiedzi. Dodać opcjonalne pole `related`.
- **Jak:** Walidacja przez `is_vault_document` i sprawdzenie istnienia pliku; bez modyfikowania wskazanych plików.
- **Efekt:** `NOTE_SAVED:` zawiera informację o liczbie nieprawidłowych referencji zamiast błędu.
- **Weryfikacja:** `pytest -q tests/test_synthesis.py`.
- **Zależności:** T-026, T-031.
- **Status:** [ ]

### T-034 — Bezpieczeństwo eksportu
- **Gdzie:** `mcp-server/server.py` (`export_topic`)
- **Co:** `_slugify` nazwy pliku, brak `..`, brak ścieżek absolutnych w archiwum, brak symlinków, jawny limit liczby plików i rozmiaru.
- **Jak:** Użyć `tarfile` z trybem `w:gz` i nazwami względnymi; odrzucić wpisy spoza katalogu tematu.
- **Efekt:** Archiwum nie może zapisać poza `vault/_exports/` przy rozpakowaniu.
- **Weryfikacja:** `pytest -q tests/test_synthesis.py` (test złośliwej nazwy i symlinku).
- **Zależności:** T-032.
- **Status:** [ ]

### T-035 — Testy ścieżki P4
- **Gdzie:** nowy plik `tests/test_synthesis.py`
- **Co:** Pokryć szablony, `sources_invalid`, eksport `md` i `tar.gz`, brak ścieżek absolutnych, odrzucenie symlinków i `..`, zgodność z trybami zapisu.
- **Jak:** `tmp_path` jako `VAULT_DIR`; styl zgodny z `tests/test_frontmatter.py`.
- **Efekt:** `pytest -q` → 0 failed.
- **Weryfikacja:** `pytest -q tests/test_synthesis.py`.
- **Zależności:** T-031…T-034.
- **Status:** [ ]

---

## Domknięcie — kontrakt, bramki, dokumentacja (T-036…T-040)

### T-036 — Gate B: 8 → 12 narzędzi
- **Gdzie:** `verify.py` (list `expected`, linie ~306–319)
- **Co:** Zaktualizować listę do 12 nazw: `export_topic`, `get_vault_note`, `list_topics`, `read_url_clean`, `refresh_source`, `save_many`, `save_research_note`, `save_source_to_md`, `search_health`, `search_sources`, `search_vault`, `topic_overview`. Komunikat: `tools/list exactly 12 tools`.
- **Jak:** Zmienić tylko oczekiwaną listę i komunikat; nie usłabiać asercji równości. Zaktualizować stałą `EXPECTED_TOOLS` w `tests/test_tool_contract.py`.
- **Efekt:** Gate B przechodzi z nowym zestawem; próba usunięcia dowolnego narzędzia nadal kończy się failed.
- **Weryfikacja:** `python3 verify.py` → 0 failed + `pytest -q tests/test_tool_contract.py`.
- **Zależności:** T-017, T-023, T-024, T-032 (wszystkie narzędzia dodane).
- **Status:** [ ]

### T-037 — Nowe bramki: SSRF i kontrakt prefiksów
- **Gdzie:** `verify.py` (Gate E i F), `tests/test_fetch_guard.py`
- **Co:** Gate E: `read_url_clean("http://127.0.0.1:<CORE_PORT>/")` i `http://169.254.169.254/` muszą zwrócić `FETCH_BLOCKED`. Gate F: sprawdzenie prefiksów nowych narzędzi i `schema: se-x/v1` w zapisanym pliku.
- **Jak:** Dodać bramki, nie zmieniać A–D. Sprawdzić też, że `search_health` zwraca `SEARCH_HEALTH_OK` albo `SEARCH_HEALTH_DEGRADED`, nigdy pusty wynik.
- **Efekt:** `verify.py` raportuje 0 failed dla bramek A–F.
- **Weryfikacja:** `python3 verify.py` → exit 0.
- **Zależności:** T-005, T-006, T-017, T-028, T-036.
- **Status:** [ ]

### T-038 — Pełna weryfikacja stosu
- **Gdzie:** całe repo
- **Co:** Uruchomić komplet z `AGENTS.md`.
- **Jak:**
  ```bash
  python3 -m py_compile mcp-server/server.py verify.py
  pytest -q
  docker compose config --quiet
  docker compose build mcp && docker compose up -d
  docker compose ps
  python3 verify.py
  ```
- **Efekt:** `py_compile` bez błędów, `pytest` 0 failed, oba kontenery `(healthy)`, `verify.py` exit 0 (A–F).
- **Weryfikacja:** powyższe komendy, wynik zapisany w raporcie wykonania.
- **Zależności:** T-001…T-037.
- **Status:** [ ]

### T-039 — Finalna dokumentacja produktu Se-X MCP
- **Gdzie:** `README.md`, `AGENTS.md`, `clients/*.example`
- **Co:** Tabela wszystkich 12 narzędzi z argumentami; przykłady `Se-X MCP`; sprawdzenie, że klient po podłączeniu widzi 12 narzędzi i nowe nazwy nie psują konfiguracji (klucze `searxng-research` zostają).
- **Jak:** Nie zmieniać identyfikatorów technicznych opisanych w ADR §4; usuwać ostatnie wystąpienia starej nazwy.
- **Efekt:** `grep -ri latarnia README.md AGENTS.md clients/` → 0 trafień (ADR dokumentuje historyczną nazwę i może ją cytować).
- **Weryfikacja:** `grep -ri latarnia README.md AGENTS.md clients/` + `opencode mcp list` (lub `pi mcp list`) pokazuje 12 narzędzi.
- **Zależności:** T-036, T-038.
- **Status:** [ ]

### T-040 — Zamknięcie ADR i listy zmian
- **Gdzie:** `docs/adr/ADR-001-se-x-mcp-evolution.md`, pliki `ToDoZmiany*.md`
- **Co:** Status ADR `Proposed` → `Accepted`, data zamknięcia; zaznaczyć `[x]` przy wszystkich zadaniach; dodać krótki wpis „Wynik: 0 failed” z T-038.
- **Jak:** Bez commitowania — czeka na wyraźną zgodę użytkownika.
- **Efekt:** Dokumenty odzwierciedlają stan końcowy; łatwe rozpoczęcie kolejnego ADR.
- **Weryfikacja:** `grep -n "Status:" docs/adr/ADR-001-se-x-mcp-evolution.md` → `Accepted`; brak `[ ]` w plikach ToDoZmiany*.
- **Zależności:** T-038, T-039.
- **Status:** [ ]

---

## Podsumowanie faz

| Faza | Zadania | Efekt końcowy |
|---|---|---|
| P0 | T-001…T-004 | Se-X MCP w docs, UI i `/health` |
| P1 | T-005…T-010 | SSRF guard, `.env.example`, CI, `schema: se-x/v1` |
| P2 | T-011…T-020 | Profile, dedup, recall, focus, PDF, `search_health` (9 narzędzi) |
| P3 | T-021…T-030 | Filtry, `get_vault_note`, `refresh_source`, metadane (11 narzędzi) |
| P4 | T-031…T-035 | Szablony syntezy i `export_topic` (12 narzędzi) |
| Domknięcie | T-036…T-040 | Gate B 12, bramki E–F, pełna weryfikacja, docs, ADR Accepted |

**Wszystkie 40 zadań zaplanowane. Kolejny krok po Twojej decyzji: T-001.**
