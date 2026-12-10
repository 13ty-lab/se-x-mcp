# ToDoZmiany.md — Se-X MCP: plan wykonawczy (część I z IV)

> Decyzja źródłowa: [`docs/adr/ADR-001-se-x-mcp-evolution.md`](docs/adr/ADR-001-se-x-mcp-evolution.md).
> Numeracja **T-001…T-040** jest ciągła przez wszystkie cztery pliki.

| Plik | Zakres | Zadania |
|---|---|---|
| **ToDoZmiany.md** (ten) | Część I: nazwa, hardening, CI, schemat | T-001…T-010 |
| [ToDoZmiany-2.md](ToDoZmiany-2.md) | Część II: wyszukiwanie i ekstrakcja | T-011…T-020 |
| [ToDoZmiany-3.md](ToDoZmiany-3.md) | Część III: vault jako baza wiedzy | T-021…T-030 |
| [ToDoZmiany-4.md](ToDoZmiany-4.md) | Część IV: synteza, eksport, domknięcie | T-031…T-040 |

## Konwencje

- `[ ]` = do zrobienia, `[x]` = zrobione i zweryfikowane. Status aktualizujemy w miejscu zadania.
- **Efekt** jest zawsze obserwowalny (prefiks odpowiedzi, plik, wynik komendy).
- **Weryfikacja** to komenda albo test — bez niej zadanie nie jest zamknięte.
- Zasady z `AGENTS.md` obowiązują przez cały czas: vault przed siecią, brak DB,
  brak ścieżek absolutnych, loopback only, brak commitów bez zgody.
- Każde dodanie narzędzia MCP wymaga aktualizacji Gate B w `verify.py`; robimy to
  zbiorczo w **T-036**, nie po kolei.

---

## Faza P0 — Nazwa produktu (T-001…T-004)

### T-001 — Zmiana tytułu i tożsamości w README.md
- **Gdzie:** `README.md`
- **Co:** Nagłówek „Latarnia Zapytań” → „Se-X MCP”; dodać tagline „Bo każdy lubi se-x … Czyli search xng!”; pozostawić architekturę i komendy bez zmian.
- **Jak:** Zmienić tylko warstwę tekstową dla ludzi; nie ruszać nazw usług, kontenerów, zmiennych ani ścieżek.
- **Efekt:** `README.md` zaczyna się od `# Se-X MCP`, zero słowa „latarnia” w pliku.
- **Weryfikacja:** `grep -in latarnia README.md` → 0 trafień.
- **Zależności:** brak.
- **Status:** [ ]

### T-002 — Zmiana zasad pracy w AGENTS.md i odnośnik do nowego planu
- **Gdzie:** `AGENTS.md`
- **Co:** Nagłówek → `# AGENTS.md — zasady pracy z Se-X MCP`; odnośnik do `../.omo/plans/latarnia-mcp-impl.md` → `docs/adr/ADR-001-se-x-mcp-evolution.md` oraz `ToDoZmiany.md`.
- **Jak:** Zostawić twarde ograniczenia i sekcję weryfikacji nienaruszone; tabela 8 narzędzi zostaje uzupełniona w T-029.
- **Efekt:** Agent wchodzący do repo widzi nową nazwę i link do aktualnego planu.
- **Weryfikacja:** `grep -in latarnia AGENTS.md` → 0 trafień; oba linki względne istnieją.
- **Zależności:** brak.
- **Status:** [ ]

### T-003 — Nazwa widoczna w SearXNG
- **Gdzie:** `config/settings.yml`
- **Co:** `general.instance_name: "searxng-research"` → `"Se-X MCP"`.
- **Jak:** Zmienić tylko `instance_name`; `contact_url`, `limiter`, `formats`, listę silników zostawić.
- **Efekt:** Web UI SearXNG pokazuje „Se-X MCP”; `verify.py` nadal przechodzi Gate A (nie zależy od `instance_name`).
- **Weryfikacja:** `docker compose config --quiet` + `python3 verify.py` (Gate A bez failed).
- **Zależności:** T-001, T-002.
- **Status:** [ ]

### T-004 — Pole `product` w endpointsie `/health`
- **Gdzie:** `mcp-server/server.py` (funkcja `health`)
- **Co:** Do JSON dodać `"product": "Se-X MCP"`; istniejące klucze `status`, `searxng_url`, `vault` zostawić.
- **Jak:** Jedna linia w słowniku zwracanym przez `JSONResponse`; bez zmiany statusu HTTP.
- **Efekt:** `curl -s http://127.0.0.1:8890/health` zwraca `product`.
- **Weryfikacja:** `python3 -m py_compile mcp-server/server.py` + `python3 verify.py` (Gate B `/health`).
- **Zależności:** brak.
- **Status:** [ ]

---

## Faza P1 — Hardening i konfiguracja (T-005…T-010)

### T-005 — SSRF guard dla fetchu zewnętrznego
- **Gdzie:** `mcp-server/server.py` (obok `_is_http_url`, `_fetch_url`)
- **Co:** Dodać `_is_safe_fetch_url(url)`: schemat http/https, rozwiązanie DNS (`socket.getaddrinfo`), blokada `is_private`, `is_loopback`, `is_link_local`, `is_reserved`, `is_multicast`, `is_unspecified` i IPv4-mapped IPv6. Własna pętla redirectów z limitem hopów; każdy hop sprawdzany.
- **Jak:** Wywoływać guard przed pierwszym requestem i przed każdym kolejnym hopem. Przekierowanie na adres prywatny → `FETCH_BLOCKED: ...`. `SEARXNG_URL` **nie** podlega guardowi (zaufany adres wewnętrzny). Env `SE_X_ALLOW_PRIVATE_FETCH=1` tylko do lokalnego debugu, domyślnie `0`.
- **Efekt:** `read_url_clean("http://127.0.0.1:8888/")` i `save_source_to_md` na `169.254.169.254` zwracają `FETCH_BLOCKED`, zanim nastąpi jakikolwiek request.
- **Weryfikacja:** `pytest -q tests/test_fetch_guard.py` (T-006) + `python3 verify.py` (brak regresji bramek).
- **Zależności:** brak; blokuje T-015, T-037.
- **Status:** [ ]

### T-006 — Testy SSRF guardu
- **Gdzie:** nowy plik `tests/test_fetch_guard.py`
- **Co:** Testy dla `127.0.0.1`, `10.0.0.1`, `192.168.1.1`, `169.254.169.254`, `::1`, `[::ffff:127.0.0.1]`, `file:///etc/passwd`, przekierowania na prywatny adres; przypadek pozytywny z zamockowanym DNS.
- **Jak:** Mockować `socket.getaddrinfo` i `httpx.Client`; nie wykonywać prawdziwych requestów.
- **Efekt:** Wszystkie przypadki prywatne → `FETCH_BLOCKED`, publiczny → przechodzi.
- **Weryfikacja:** `pytest -q tests/test_fetch_guard.py` → 0 failed.
- **Zależności:** T-005.
- **Status:** [ ]

### T-007 — Wzorzec `.env.example`
- **Gdzie:** nowy plik `.env.example`
- **Co:** `CORE_PORT`, `MCP_PORT`, `SEARXNG_SECRET`, `VAULT_DIR`, `MAX_FETCH_BYTES`, `FETCH_TIMEOUT`, `SE_X_ALLOW_PRIVATE_FETCH=0`, z komentarzami i instrukcją wygenerowania sekretu.
- **Jak:** Tylko wartości przykładowe i bezpieczne domyślne; żadnych prawdziwych sekretów. `SE_X_ALLOW_PRIVATE_FETCH` zakomentowany/wyłączony.
- **Efekt:** Nowy użytkownik kopiuje `cp .env.example .env` i ma komplet konfiguracji.
- **Weryfikacja:** `docker compose config --quiet` z skopiowanym `.env`; `git status --short` nie pokazuje `.env`.
- **Zależności:** T-005.
- **Status:** [ ]

### T-008 — Higiena `.gitignore`
- **Gdzie:** `.gitignore`
- **Co:** Zweryfikować i uzupełnić ignorowanie `.env`, `__pycache__/`, `.pytest_cache/`, `*.pyc`, `vault/_exports/`.
- **Jak:** Dodać brakujące wpisy; nie ruszać reguł dla `vault/` (zawiera `.gitkeep`).
- **Efekt:** Artefakty testów, lokalny `.env` i eksporty nie trafiają do gita.
- **Weryfikacja:** `git status --short` czysty po `pytest` i po `export_topic` (T-032).
- **Zależności:** brak.
- **Status:** [ ]

### T-009 — CI w GitHub Actions
- **Gdzie:** nowy plik `.github/workflows/ci.yml`
- **Co:** Job `static`: `python3 -m py_compile mcp-server/server.py verify.py`, `pytest -q`, `docker compose config --quiet`. Opcjonalny job `e2e` uruchamiający stack i `python3 verify.py`.
- **Jak:** Użyć `actions/checkout@v4`, `actions/setup-python@v5` z Python 3.12; bez sekretów w repozytorium; e2e jako osobny job z `continue-on-error` tylko jeśli wymaga portów.
- **Efekt:** Push/PR uruchamia statyczną weryfikację; brak regresji py_compile/pytest.
- **Weryfikacja:** Zielony check CI na przykładowym PR (lokalnie: identyczne komendy).
- **Zależności:** brak.
- **Status:** [ ]

### T-010 — Wersjonowanie schematu frontmatter
- **Gdzie:** `mcp-server/server.py` (`_frontmatter`, `save_source_to_md`, `save_research_note`), `tests/test_frontmatter.py`
- **Co:** Dodawać `schema: se-x/v1` do nowych plików; `_parse_frontmatter` czyta pliki bez `schema` bez zmian (v0).
- **Jak:** Jedno pole w słowniku frontmatteru; bez skryptu migracyjnego i bez modyfikacji istniejących plików.
- **Efekt:** Nowe pliki mają `schema`, stare są nadal wyszukiwane przez `search_vault`.
- **Weryfikacja:** `pytest -q tests/test_frontmatter.py` + `python3 verify.py` (Gate C).
- **Zależności:** brak.
- **Status:** [ ]

---

**Następny plik:** [ToDoZmiany-2.md — część II: wyszukiwanie i ekstrakcja (T-011…T-020)](ToDoZmiany-2.md)
