# AGENTS.md — zasady pracy z Se-X MCP

Ten projekt to prywatny research MCP. Serwer działa pod `http://127.0.0.1:8890/mcp` i wystawia
dziewięć narzędzi. Poniższe reguły obowiązują każdego agenta pracującego w tym repo.

## Zasada nadrzędna: vault przed siecią

`vault/` jest źródłem prawdy i trwałym magazynem. Sieć służy do zdobycia nowych śladów, nie do
zastępowania tego, co już zapisane.

1. Zanim odpowiesz na pytanie tematyczne, sprawdź, co już jest w `vault/`: użyj
   `search_vault(query, topic_slug=...)`, `search_sources(..., topic_slug=...)` (zwraca sekcję
   `Already in vault`) lub glob po katalogu tematu.
2. Nie zapisuj ponownie tego, co już jest — dedup działa po znormalizowanym URL, ale nie duplikuj
   intencjonalnie.
3. Gdy użytkownik wraca do tematu, czytaj własne pliki **przed** ponownym pytaniem wyszukiwarki.

## Dziennik wiedzy

`vault/` ma własne repozytorium git — główne repo celowo ignoruje `vault/**`. Użyj
`git -C vault log --oneline -- <temat>/`, żeby zobaczyć, co zostało zapisane i kiedy
(odpowiedź na pytanie „co wiedziałem w marcu?”). Zmiany w vault commituj wyłącznie
za wyraźną zgodą użytkownika i nie mieszaj ich z commitem kodu.

## Narzędzia — kiedy którego użyć

| Sytuacja | Narzędzie |
|---|---|
| Rozpoznanie terenu, lista kandydatów | `search_sources` |
| Szukanie po zawartości vaultu: tytuł, treść, tagi, źródło, syntezy; scope `topic_slug`, `limit` | `search_vault` |
| Trwałe zachowanie strony | `save_source_to_md` |
| Trwałe zachowanie wielu źródeł (do 10) | `save_many` |
| Szybki podgląd bez zapisu | `read_url_clean` |
| Synteza, tabela, notatka z wnioskami | `save_research_note` |
| Lista tematów w vault (ile plików, ostatnia data, top 5 tagów) | `list_topics` |
| Widok pojedynczego tematu (per plik: relpath, tytuł, data, rozmiar, źródło) | `topic_overview` |
| Diagnostyka SearXNG (czy silniki odpowiadają) | `search_health` |

- `search_sources` zwraca tytuły, URL-e, silniki i urywki — **nie** pełną treść. Nie zgaduj treści
  na podstawie urywka; jeśli potrzebna, użyj `read_url_clean` lub zapisz. `profile` wybiera
  parametry SearXNG (`general|news|docs|academic|pl`), `recall_scope='all'` pokazuje też
  powiązane pliki z innych tematów — sprawdź je przed zapytaniem do sieci.
- `search_vault` zwraca `Snippet`, `Path`, `Topic`, `Kind`, `Source`, `Saved`, `Tags`; sprawdzaj
  prefiks `Vault results` / `NO_VAULT_MATCHES` / `NO_TOPIC`. Gdy urywek nie wystarcza, otwórz plik
  wskazany w `Path`. Status `kind='source'|'synthesis'`.
- `search_vault(query, explain=True)` dokłada linię `Score:` z rozbiciem punktacji na
  składniki. Użyj jej, gdy trafność wyniku jest wątpliwa — domyślnie format się nie zmienia.
- `save_source_to_md` zapisuje `.md` z frontmatterem (tytuł, źródło, data, temat, pytanie, tagi).
  Zawsze podawaj `topic_slug` i `query` — to one czynią plik użytecznym później.
- `read_url_clean` służy do jednorazowego odczytu. Jeśli tekst ma zostać, zapisz go.
  `focus_query` zawęża odpowiedź do fragmentów wokół trafień.
- `search_health` mówi, czy SearXNG odpowiada i które silniki zwracają wyniki; użyj go,
  zanim zaczniesz podejrzewać wyszukiwarkę o puste wyniki.
- `save_research_note` dla syntez. `mode='append'` dokłada treść, `mode='create'` nie nadpisze
  istniejącego pliku (`NOTE_EXISTS`).
- Każdy temat ma generowany `_index.md` z tabelą `| data | tytuł | znaki | URL |` i lokalnymi
  linkami; przebudowywany przy zapisach, pomijany przez wyszukiwanie.

## Higiena kontekstu

- **Nie wklejaj całych stron do kontekstu.** Używaj `read_url_clean` z `max_chars`, a do trwałego
  przechowywania `save_source_to_md`.
- Odpowiedzi narzędzi mają prefiksy statusu (`SAVED:`, `ALREADY_SAVED:`, `NOTE_SAVED:`,
  `SEARCH_FAILED:`, `FAILED_EXTRACTION`, …). Sprawdzaj prefiks zamiast zakładać sukces.
- Raportuj użytkownikowi ścieżkę pliku i liczbę znaków, nie całą treść.

## Twarde ograniczenia projektu

- Zero bazy danych. Jedynym magazynem są pliki `.md` w `vault/`.
- Zero ścieżek absolutnych w artefaktach (żadnego `C:\`, `/mnt/c/`, `/Users/`, `home/...`).
  Ścieżki w repo są względne; jedyny wyjątek to opcjonalny `docker-compose.override.yml`.
- Tylko `http`/`https`. Oba porty wyłącznie na `127.0.0.1`.
- Nie modyfikuj plików w `vault/` poza katalogami testowymi `_verify_test` i `_verify_many`
  (tworzone i sprzątane przez `verify.py`).
- Nie osłabiaj bramek `verify.py`. Bramka, która przestała przechodzić, oznacza regresję kodu —
  nie testu.
- Nie commituj bez wyraźnej zgody użytkownika.

## Weryfikacja przed uznaniem pracy za skończoną

```bash
python3 -m py_compile mcp-server/server.py verify.py
docker compose config --quiet
docker compose build mcp && docker compose up -d
docker compose ps            # oba (healthy)
python3 verify.py            # 0 failed, exit 0
```

Kontrakt narzędzi i kryteria akceptacji: `docs/adr/ADR-001-se-x-mcp-evolution.md`.
Runbook: `docs/operations.md`. Dev: `docs/development.md`. Architektura: `docs/architecture.md`.
