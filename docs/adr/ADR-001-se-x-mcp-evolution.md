# ADR-001: Kierunek rozwoju Se-X MCP — cztery ścieżki, zero lock-inu

- **Status:** Proposed (do zamknięcia po T-040)
- **Data:** 2026-12-10
- **Repozytorium:** `https://github.com/13ty-lab/se-x-mcp`
- **Zastępuje:** nieformalny plan „latarnia-mcp-impl.md” (poza repozytorium)
- **Kanoniczna nazwa produktu:** **Se-X MCP** (dawniej roboczo „Latarnia Zapytań”)

> „Bo każdy lubi se-x … Czyli search xng!”

## 1. Kontekst

Se-X MCP to prywatny, przenośny stos researchowy: prywatna instancja **SearXNG**
(`127.0.0.1:8888`) oraz serwer **MCP over Streamable HTTP** (`127.0.0.1:8890/mcp`),
który zapisuje oczyszczone źródła WWW jako zwykłe pliki Markdown w `./vault/<topic>/`.
Nie ma bazy danych, chmury ani kluczy API. `vault/` jest źródłem prawdy; sieć służy
wyłącznie do pozyskiwania nowych śladów (zasada „vault przed siecią”).

Stan bazowy (historyczny, 2026-12-10, commit `48e40f6`):

- 2 kontenery w `docker-compose.yml`, oba bindowane wyłącznie do `127.0.0.1`, healthchecki,
  `depends_on: service_healthy`, opcjonalny `docker-compose.override.example.yml` dla WSL.
- `mcp-server/server.py` (~1238 linii): 8 narzędzi MCP — `search_sources`,
  `save_source_to_md`, `save_many`, `read_url_clean`, `save_research_note`, `search_vault`,
  `list_topics`, `topic_overview`.
- Dedup URL: normalizacja (scheme/host lowercase, porty 80/443, fragment, `utm_*`,
  `fbclid`, `gclid`, `msclkid`, `mc_cid`, `mc_eid`, `_hsenc`, `_hsmi`, `ref`, `ref_src`,
  sortowanie query, trailing slash) + SHA1 z URL-a wejściowego i finalnego po redirectach.
- Atomowe zapisy (`mkstemp` + `fsync` + `os.replace` + fsync katalogu), generowany
  `vault/<topic>/_index.md`, testy jednostkowe `pytest` i bramki e2e `verify.py` (A–D).
- Klienci: `clients/opencode.jsonc.example`, `clients/pi-mcp.json.example`, zasady w
  `AGENTS.md`, runbook w `README.md`.

Stan aktualny (2026-12-11, po wdrożeniach P1/P2 częściowo + P3 części): 9 narzędzi MCP
(`search_vault`, `search_sources`, `search_health`, `save_source_to_md`, `save_many`,
`read_url_clean`, `save_research_note`, `list_topics`, `topic_overview`), frontmatter
`schema: "se-x/v1"` na nowych zapisach, `verify.py` Gate B sprawdza dokładnie te 9 narzędzi.

**Co jest mocną stroną:** zero lock-inu, pełna przenośność, czytelne pliki (Obsidian,
NotebookLM, skrypty), oszczędność kontekstu agenta, silne bramki weryfikacji.

**Co ogranicza dalszy rozwój:**

1. `save_source_to_md` / `read_url_clean` pobierają dowolny `http(s)` URL bez kontroli
   adresu — realne ryzyko SSRF (loopback, private, link-local `169.254.169.254`, IPv6).
2. Brak parametryzacji wyszukiwania (profile język/dziedzina) i jakości wyników
   (dedup domen, wykluczenia, filtrowanie śmieci); `read_url_clean` zwraca „pierwsze N
   znaków”, nie fragmenty wokół zapytania.
3. `search_vault` jest dobry, ale płytki: brak filtrów `kind`/`tag`/data, brak bezpiecznego
   narzędzia do odczytu konkretnego pliku po ścieżce, brak świadomego odświeżania źródeł.
4. Synteza jest „zwykłym plikiem” bez szkieletu; brak pakowania tematu do NotebookLM.
5. Historycznie nazwa produktu w dokumentacji brzmiała „Latarnia Zapytań” (rozwiązane: kanoniczna nazwa to `Se-X MCP`).

## 2. Decyzja (skrót)

Przyjmujemy **cztery równoległe ścieżki rozwoju**, realizowane w fazach P1–P4, bez
naruszania guardrails. Plan historyczny: wzrost z **8 do 12** narzędzi (4 nowe).
Stan aktualny: **9 narzędzi** (dodane `search_health`); nadal propozycje do wdrożenia:
`get_vault_note`, `refresh_source`, `export_topic`. Pozostałe zmiany są addytywne.

| # | Ścieżka | Cel | Faza | Priorytet |
|---|---|---|---|---|
| 1 | Hardening i CI | Bezpieczny fetch, konfiguracja, automatyczna weryfikacja | P1 | Najwyższy |
| 2 | Wyszukiwanie i ekstrakcja | Lepsze wyniki, mniej śmieci, mniej tokenów | P2 | Wysoki |
| 3 | Vault jako baza wiedzy | Filtry, bezpieczny odczyt, odświeżanie, metadane | P3 | Wysoki |
| 4 | Synteza i eksport | Szablony notatek, context-pack do NotebookLM | P4 | Średni (zależy od P3) |

## 3. Guardrails — decyzje niezmienne

Niezależnie od ścieżek, następujące ograniczenia pozostają twarde:

- **Zero bazy danych.** Brak SQLite, Redis/Valkey, Qdrant, wektorów. Jedyny magazyn to
  pliki `.md`, JSON i YAML w `./vault/`.
- **Zero ścieżek absolutnych** w artefaktach repo (brak `C:\`, `/mnt/c/`, `/Users/`,
  `/home/...`). Wyjątek: opcjonalny, lokalny `docker-compose.override.yml`.
- **Loopback only.** Domyślnie `127.0.0.1:8888` i `127.0.0.1:8890`; zakaz wystawiania
  na `0.0.0.0`/LAN w domyślnej konfiguracji.
- **Tylko `http`/`https`** dla fetchu zewnętrznego; `SEARXNG_URL` pozostaje osobnym,
  zaufanym adresem wewnętrznym (`http://core:8080` w kontenerze).
- **Prefiksy statusów są kontraktem** (`SAVED:`, `ALREADY_SAVED:`, `NOTE_SAVED:`,
  `SEARCH_FAILED:`, `INVALID_URL`, `FETCH_FAILED`, `FAILED_EXTRACTION`, `SAVE_FAILED`,
  `NOTE_EXISTS`, `NO_VAULT_MATCHES`, `NO_TOPIC`). Nowe odpowiedzi dostają nowe prefiksy,
  stare nie zmieniają znaczenia.
- **Nie osłabiamy bramek `verify.py`.** Bramka, która przestaje przechodzić, to regresja
  kodu, nie testu. Gate B asertywnie sprawdza dokładną listę narzędzi — każde dodanie
  narzędzia wymaga aktualizacji tej listy (T-036), nigdy usunięcia asercji.
- **Brak commitów bez wyraźnej zgody użytkownika.**
- **Nowe pliki w `vault/`** powstają wyłącznie przez narzędzia; agenci nie modyfikują
  istniejących źródeł ręcznie (wyjątek: `_verify_test/` sprzątany przez `verify.py`).

## 4. Decyzja o nazewnictwie (szczegółowa)

- **Kanoniczna nazwa produktu:** `Se-X MCP`. W dokumentacji dla ludzi (`README.md`,
  `AGENTS.md`, ADR) używamy wyłącznie tej nazwy; dopisek „czyli search xng!” może
  pozostać jako tagline.
- **Identyfikatory techniczne pozostają stabilne** w v1.x, żeby nie psuć klientów:
  nazwa serwera MCP `searxng-research`, klucze w `clients/*.example`,
  `container_name` (`searxng`, `searxng-research-mcp`), nazwa usługi Compose,
  zmienne `SEARXNG_URL`, `MCP_HOST`, `MCP_PORT`, `VAULT_DIR`.
- **Warstwa widoczna dla użytkownika/produktu**: pole `product` w `/health` = `Se-X MCP`.
  `instance_name` w `config/settings.yml` pozostaje identyfikatorem instancji SearXNG
  (`searxng-research`) i nie jest tym samym co nazwa produktu ani nazwa serwera MCP.
- Historyczny odnośnik do zewnętrznego planu został zastąpiony odnośnikami do ADR/ToDo w repo.
- Ścieżka katalogu roboczego `/home/omek/se-x-mcp` i nazwa repo GitHub już są poprawne.

## 5. Ścieżka 1 — Hardening i CI (P1)

**Problem.** Narzędzia pobierające dowolny URL są klasycznym wektorem SSRF: atakujący
może skierować serwer na `127.0.0.1`, `10.x`, `169.254.169.254` (metadata cloud) albo
IPv6 loopback. `_fetch_url` używa `httpx` z `follow_redirects=True`, więc nawet
„dobry” URL może przekierować do adresu prywatnego. Dodatkowo konfiguracja jest
rozproszona (porty, secret, limity) bez wzorca, a weryfikacja jest wyłącznie ręczna.

**Decyzja.**

1. Wprowadzić `_is_safe_fetch_url(url)` (obok `_is_http_url`) wykonującą:
   - sprawdzenie schematu `http`/`https` i obecności hosta,
   - rozwiązanie DNS przez `socket.getaddrinfo`,
   - blokadę adresów: `is_private`, `is_loopback`, `is_link_local`, `is_reserved`,
     `is_multicast`, `is_unspecified`, oraz IPv4-mapped IPv6,
   - opcjonalne `SE_X_ALLOW_PRIVATE_FETCH=1` **tylko** do lokalnego debugowania
     (domyślnie `0`, nigdy w `.env.example` jako włączone).
2. W `_fetch_url` sprawdzać bezpieczeństwo **przed** requestem i **po każdym hopie**
   redirectu (własna pętla z limitem hopów albo `httpx` event hook). Przekierowanie na
   adres prywatny kończy się `FETCH_BLOCKED: ...`.
3. Stosować guard w `save_source_to_md`, `save_many` (przez `save_source_to_md`) i
   `read_url_clean`. **Nie** stosować go do `SEARXNG_URL` — to zaufany adres wewnętrzny.
4. Dodać `.env.example` ze wszystkimi zmiennymi i dokumentacją; upewnić się, że
   `.gitignore` ignoruje `.env`.
5. Dodać `.github/workflows/ci.yml`: `py_compile`, `pytest`, `docker compose config
   --quiet`; opcjonalny job e2e `verify.py` z uruchomionym stackiem.
6. Wprowadzić `schema: "se-x/v1"` w frontmatterze nowych plików; czytanie plików bez
   `schema` (v0) pozostaje bez zmian — żadnej migracji dysku.

**Alternatywy odrzucone.** (a) Whitelist domen — zabiłoby otwartość researchu;
(b) blokada tylko `127.0.0.1` — przepuszcza `10.x` i metadata; (c) proxy zewnętrzne —
łamie zero chmury i prywatność; (d) migracja schematu z skryptem — niepotrzebna przy
plain-text i łamie zasadę „nie modyfikuj vaultu”.

**Konsekwencje.** + realna odporność na SSRF; + powtarzalna weryfikacja w CI;
+ jawna konfiguracja. − dodatkowy resolve DNS na fetch (akceptowalne przy 5 MB limicie);
− nowy prefiks `FETCH_BLOCKED` wymaga aktualizacji klientów i testów.

## 6. Ścieżka 2 — Wyszukiwanie i ekstrakcja (P2)

**Problem.** `search_sources` przyjmuje `language` i `categories`, ale nie ma profili,
nie deduplikuje wyników i pokazuje pierwsze 8 surowych trafień. `read_url_clean`
zwraca pierwsze `max_chars` znaków, więc trafne fragmenty bywają ucięte. Ekstrakcja
trafilaturą jest HTML-only, a błędy mają jeden ogólny prefiks.

**Decyzja.**

1. **`search_sources(profile=...)`**: profile `general|news|docs|academic|pl` mapowane
   na `language`, `categories` i opcjonalnie `time_range` SearXNG. **Zakaz hardkodowania
   listy silników** — profil to cienka warstwa parametrów, zgodnie z manifestem.
2. **Deduplikacja wyników** po `_normalize_url`/`_url_hash`; parametr
   `exclude_domains: list[str] | None`; opcjonalna dywersyfikacja domen (max 2 wyniki
   z jednej domeny, jeśli wyników jest więcej). Format listy i prefiksy bez zmian.
3. **`recall_scope=topic|all`**: oprócz istniejącej sekcji `Already in vault (N)` dodana
   zostaje `Related in vault (N)` — dopasowania w innych topicach liczone z
   `_tokens(query)` i `_stem_count` po tytułach/tagach. Bez wektorów i bez DB.
4. **`read_url_clean(focus_query=...)`**: zamiast „pierwsze N znaków” — okna wokół
   trafień wygenerowane przez `_snippet`; brak trafień → bezpieczny fallback do głowy
   tekstu. `max_chars` pozostaje twardym limitem.
5. **Ekstrakcja według typu treści**: `text/html`/`application/xhtml+xml` → trafilatura;
   `text/plain`, `text/markdown` → bezpośrednio; `application/pdf` → opcjonalny `pypdf`
   z graceful fallback; reszta → `FAILED_EXTRACTION: unsupported content-type <ct>`.
  Limit `MAX_FETCH_BYTES` bez zmian.
6. **`search_health`** (9. narzędzie): `/healthz` + przykładowe zapytanie, per-silnik
   latency i błędy z pola `engines`; prefiksy `SEARCH_HEALTH_OK` / `SEARCH_HEALTH_DEGRADED`.
7. `/health` dostaje `product`, `searxng_ok`, `tool_count` bez usuwania istniejących kluczy.

**Alternatywy odrzucone.** (a) Ranking LLM — wymaga kluczy API i łamie prywatność;
(b) indeks wektorowy — łamie zero DB; (c) stały `engines: [...]` w konfiguracji —
zabronione przez manifest „nie zgaduj silników a priori”.

**Konsekwencje.** + wyraźnie lepsza jakość wyników przy tym samym koszcie; + mniej
tokenów w kontekście agenta; − jeden dependency więcej (`pypdf`, pure Python);
− nowe parametry wymagają aktualizacji kart narzędzi w README/AGENTS i kontraktu w testach.

## 7. Ścieżka 3 — Vault jako baza wiedzy (P3)

**Problem.** `search_vault` skanuje wszystkie pliki i zwraca 10 najlepszych, ale nie
można zawęzić po `kind`, tagach czy dacie. Agent widzi `Path` w wyniku, ale nie ma
bezpiecznego narzędzia do odczytu tego pliku — musi używać zewnętrznego FS. Nie ma też
sposobu na świadome odświeżenie źródła bez nadpisywania historii.

**Decyzja.**

1. **`search_vault`**: addytywne parametry `kind`, `tags`, `date_from`, `date_to`,
   `sort=relevance|recent`. Wartości domyślne pusty → dokładnie obecne zachowanie.
   Prefiksy `Vault results` / `NO_VAULT_MATCHES` / `NO_TOPIC` bez zmian.
2. **Wykluczanie katalogów `_*`** (w tym przyszłego `_exports`) i symlinków w skanerach
   (`search_vault`, `_topic_md_files`), ujednolicone z `is_vault_document`.
3. **`get_vault_note(path, max_chars=...)`** (10. narzędzie): akceptuje
   `vault/<topic>/<file>.md` albo `<topic>/<file>.md`; rozwiązuje ścieżkę względem
   `_vault().resolve()`, odrzuca `..`, symlinki, pliki spoza vaultu i dokumenty nie
   spełniające `is_vault_document`; zwraca frontmatter + treść do limitu.
   Prefiksy: `NOTE_READ:`, `INVALID_PATH:`, `NOT_FOUND:`.
4. **`refresh_source(path_or_url)`** (11. narzędzie): jawny re-fetch, porównanie
   `content_hash`; brak zmian → `UNCHANGED:`, zmiana → **nowy plik** z sufiksem
   `content_hash`, polem `supersedes: <relpath stary>` i nowym `fetched_at`. Stary plik
   pozostaje nienaruszony; dedup po URL jest pomijana tylko dla tego wywołania.
5. **Bogatszy frontmatter źródeł**: `final_url`, `content_hash`, `content_type`,
   `lang`, `word_count`, `extractor`, `status` (pełny/partial/paywall) oraz `schema:
   se-x/v1`. Syntezy dostają `template` (P4) i `related`.
6. `_render_index` zachowuje stabilny format kolumn `| data | tytuł | znaki | URL |` —
   ewentualna rozbudowa indexu tylko po przejściu wszystkich bramek (poza tym ADR).

**Alternatywy odrzucone.** (a) Nadpisywanie pliku przy refreshu — traci historię i
narusza „nie modyfikuj vaultu”; (b) `superseded_by` dopisywany do starego pliku —
wymaga modyfikacji źródła; wybieramy tylko relację w przód; (c) SQLite FTS — łamie
zero DB; (d) wektory — jw.

**Konsekwencje.** + pełna praca na vaultie bez dostępu do FS; + ślad zmian źródeł;
+ lepsze metadane do oceny jakości. − więcej plików przy refreshu (akceptowalne;
`_index.md` porządkuje widok); − skaner musi poprawnie pomijać katalogi `_exports`.

## 8. Ścieżka 4 — Synteza i eksport (P4)

**Problem.** `save_research_note` zapisuje czysty plik, ale bez struktury — jakość
syntezy zależy wyłącznie od agenta. Nie ma jednego kroku „spakuj temat i wrzuć do
NotebookLM/Obsidiana”.

**Decyzja.**

1. **`save_research_note(template=...)`**: `none|brief|comparison|reading-list`
   (domyślnie `none` = obecne zachowanie). Szablon dodaje **szkielet sekcji**
   (pytanie, hipotezy, źródła, wnioski, luki / tabela porównawcza / lista lektur).
   Serwer **nie wymyśla faktów** — wstawia puste sekcje do uzupełnienia. Nazwa
   szablonu trafia do frontmatteru.
2. **`export_topic(topic_slug, format="md|tar.gz")`** (12. narzędzie): wynik w
   `vault/_exports/<topic>-<data>.<ext>`; `md` to pojedynczy context-pack z manifestem,
   spisem źródeł i względnymi linkami; `tar.gz` zawiera cały katalog tematu bez
   ścieżek absolutnych. Limity rozmiaru i `_slugify` nazwy. Eksport jest wykluczony
   z wyszukiwania (P3.2).
3. Pole `sources` w syntezach traktujemy jako referencje do ścieżek vault; ścieżki
   nieprawidłowe nie blokują zapisu, ale są raportowane w odpowiedzi jako
   `sources_invalid: N`.

**Alternatywy odrzucone.** (a) Export do PDF/DOCX — nowe zależności i formaty binarne
poza manifestem; (b) eksport poza `vault/` — nie przetrwa bind mountu
`./vault:/vault`; (c) automatyczna synteza przez model zewnętrzny — klucze API.

**Konsekwencje.** + spójne, czytelne syntezy; + gotowy artefakt do NotebookLM;
− katalog `_exports` wymaga konsekwentnego wykluczania w skanerach; − szablony są
opcjonalne, więc brak regresji dla obecnych klientów.

## 9. Kompatybilność i migracja

| Zmiana | Kompatybilność wsteczna | Akcja |
|---|---|---|
| Nowe parametry `search_sources`, `search_vault`, `read_url_clean`, `save_research_note` | Pełna (wartości domyślne) | T-011, T-013, T-014, T-021, T-031 |
| 4 nowe narzędzia MCP | Klient widzi więcej narzędzi | T-017, T-023, T-024, T-032 + T-036 (Gate B: 8 → 12) |
| Frontmatter `schema: se-x/v1` i nowe pola | Pliki v0 czytane bez zmian | T-010, T-026 |
| Nowy prefiks `FETCH_BLOCKED`, `NOTE_READ`, `INVALID_PATH`, `NOT_FOUND`, `UNCHANGED`, `SEARCH_HEALTH_*` | Addytywny | T-005, T-017, T-023, T-024 |
| Nazwa `Se-X MCP` w docs i `/health.product` | Identyfikatory techniczne bez zmian | T-001…T-004 |
| `instance_name` SearXNG | Tylko UI instancji | T-003 (verify.py nie zależy od tej wartości) |

Kolejność wdrożenia: **P1 → P2 → P3 → P4 → domknięcie (T-036…T-040)**.
P4 zależy od wykluczenia `_exports` z P3; aktualizacja Gate B (T-036) następuje
dopiero po dodaniu wszystkich czterech narzędzi.

## 10. Kryteria akceptacji (całość)

```bash
python3 -m py_compile mcp-server/server.py verify.py
pytest -q
docker compose config --quiet
docker compose build mcp && docker compose up -d
docker compose ps            # oba (healthy)
python3 verify.py            # 0 failed, exit 0; Gate B: dokładnie 12 narzędzi
```

Dodatkowo: `grep -ri "latarnia" README.md AGENTS.md clients/` → 0 trafień (ADR
dokumentuje historyczną nazwę i może ją cytować); archiwum z `export_topic` nie zawiera ścieżek
absolutnych; żadne narzędzie nie pobiera adresu prywatnego domyślnie.

## 11. Ryzyka i łagodzenie

| Ryzyko | Prawdopodobieństwo | Łagodzenie |
|---|---|---|
| SSRF guard zablokuje prawidłowy serwer w WSL/host-network | Średnie | `SE_X_ALLOW_PRIVATE_FETCH=1` tylko lokalnie, jawnie w `.env` (ignorowanym) |
| Zmiana listy narzędzi psuje klientów | Wysokie | T-036 jako ostatni krok przed weryfikacją; snapshot kontraktu w `tests/test_tool_contract.py` |
| `pypdf` zawiedzie na skomplikowanym PDF | Średnie | Graceful `FAILED_EXTRACTION` z powodem; HTML pozostaje ścieżką główną |
| Więcej plików przy refreshu zaśmieca vault | Średnie | `supersedes`, stabilny `_index.md`, brak modyfikacji starego pliku |
| Eksport trafia do wyszukiwania | Niskie | Wykluczenie katalogów `_*` w T-022 + test regresyjny |
| Nowa nazwa myli obecnych użytkowników | Niskie | Stabilne identyfikatory techniczne + mapowanie w T-039 |

## 12. Poza zakresem tego ADR

- Baza danych, wektory, wyszukiwanie semantyczne, chmura, klucze API, UI webowe.
- Uwierzytelnianie/wieloużytkownikowość i wystawienie usług poza `127.0.0.1`.
- Automatyczna migracja istniejących plików `vault/` do `schema: se-x/v1` (tylko nowe zapisy).
- Zmiana nazw identyfikatorów technicznych (`searxng-research`, `container_name`, klucze klientów) — zostawiona na osobny ADR, gdy będzie uzasadnienie.

## 13. Referencje

- `README.md` — runbook i tabela 8 narzędzi (do aktualizacji w T-039)
- `AGENTS.md` — zasady pracy (do aktualizacji w T-002 i T-029)
- `mcp-server/server.py` — implementacja narzędzi i helperów
- `verify.py` — bramki A–D, w tym asercja listy narzędzi (linie ~306–319)
- `tests/` — testy jednostkowe pytest
- `ToDoZmiany.md`, `ToDoZmiany-2.md`, `ToDoZmiany-3.md`, `ToDoZmiany-4.md` — zadania wykonawcze (T-001…T-040)

## Obecny stan (aktualizacja)

- `mcp-server/server.py` jest kompozycją korzenia (90 linii) i rejestruje 9 narzędzi, w tym `search_health`.
- `schema: "se-x/v1"` jest zapisywany przez `save_source_to_md` (`mcp-server/tools_save.py`) i `save_research_note` (`mcp-server/tools_read.py`).
- `verify.py` Gate B wymaga 9 narzędzi (w tym `search_health`).
- `tools/build_index.py` realizuje offline clean-step (ADR-003) + opcjonalny zapis do ArcticDB (ADR-002); nie używa `arb_proto.py`.
