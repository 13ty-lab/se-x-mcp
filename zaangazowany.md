# Se-X MCP w oczach geeka, który 20 lat naprawiał Windows 95 :)

**Data:** 2026-12-10
**Perspektywa:** „Wiem, że to naprawię. I zrobię z tego coś, czego nikt się nie spodziewał”.
**Zasada:** `krytyk.md` to dla niego nie wyrok. To lista rzeczy do zrobienia po kolacji.

## 1. On nie widzi błędów. On widzi potencjał.

Wyobraź sobie komputer z 1995 roku. Windows 95, dyskietka `A:`, dźwięk startupu, niebieski ekran, DLL hell, rejestr, sterowniki VxD. W 2026 ten sam komputer wciąż stoi na biurku. Nikt go nie uznał za „wspierany”. On nie czekał na XP, nie czekał na pozwolenie, nie czekał na zgodę działu produktu. Po godzinach, wieczór po wieczorze, wymieniał podzespoły pod maską — zachowując **duszę**: menu Start, pasek zadań, dźwięk, znajomy układ okien.

Dziś ten box robi rzeczy, o których Microsoftowi nawet nie śniło się, że można by je z niego wyciągnąć. Nie dlatego, że napisał nowy system. Dlatego, że **nigdy nie przestał wierzyć, że stary system umie więcej, niż pokazuje**.

Dokładnie tak patrzy na Se-X MCP.

Dla niego `verify.py` z czerwonym Gate B nie jest dowodem porażki — jest wyzwaniem. `_find_existing_by_hash`, który gubi wersje po refreshu, to nie błąd projektowy, tylko sterownik do wymiany. `8 narzędzi` w prozie dokumentacji to nie niespójność, tylko skin, który jeszcze nie został podmieniony. On nie wykreśla pomysłów z `krytyk.md`. On je **dopisuje do kolejki**.

## 2. Jego Windows 95, nasz Se-X MCP

| Windows 95, który kochał | Odpowiednik w Se-X MCP |
|---|---|
| Menu Start i pasek zadań — rytuał, którego nie zmienia | Prefiksy `SAVED:`, `ALREADY_SAVED:` i folder `vault/<temat>/` |
| Rejestr — dziwaczny, ale wszystko w jednym miejscu | Frontmatter YAML: `title`, `source_url`, `tags`, `supersedes`, `schema` |
| Sterowniki VxD — każdy dodawał nową możliwość | Narzędzia MCP: `search_sources`, `save_source_to_md`, `export_topic`… |
| DLL hell — jedna zmiana psuje wszystko | Gate B z twardą listą 8 narzędzi (do wymiany na wersjonowany manifest) |
| System Restore — punkty przywrócenia | `git -C vault log --oneline -- <temat>/` + `refresh_source` z historią wersji |
| Motywy — ten sam pulpit, inny wygląd | Eksporty: Anki, BibTeX, `.canvas`, timeline, context-pack |
| Portable Apps — skopiuj folder, działa wszędzie | `tar -czf temat.tar.gz vault/<temat>` |
| Zaplanowane zadania | Cron z porannym digestem zmian |
| Network Neighborhood — kto dziś online | `search_health`: silniki, latency, status |
| Defragmentacja | `_render_index` — porządkuje pliki, żeby czytać szybciej |
| Alt-Tab między oknami | `topic_slug` — przełączanie się między światami researchu |
| Find File | `search_vault(query, explain=True)` — zobaczyć, dlaczego coś pasuje |
| Niebieski ekran, który da się przeczytać | `FAILED_EXTRACTION: unsupported content-type …` — komunikat, nie katastrofa |
| Tryb awaryjny | `SE_X_ALLOW_PRIVATE_FETCH=0`: bezpieczny, ale z widoczną plakietką |

Zauważ, co robi: **nie zmienia rytuału, wymienia silnik pod spodem**. To jest jego metoda. Interfejs zostaje ten sam — Prefiks, folder, pięć sekcji w pliku. A pod spodem może być wszystko.

## 3. Pierwsze dziesięć wieczorów

1. **`se-x top`** — nowy Eksplorator i menu Start w jednym: TUI z tematami, świeżością i radar silników.
2. **`vault-reg`** — edytor rejestru: bezpieczna, zbiorcza zmiana frontmatteru we wszystkich plikach tematu.
3. **`timeline.mmd` / `.canvas`** — graf krawędzi z `sources` i `supersedes`; Obsidian rysuje to za darmo.
4. **`search_vault(explain=True)`** — pokazuje scoring. Czarna skrzynka staje się przezroczysta.
5. **`se-x-q`** — mały język zapytań: `site:`, `filetype:`, `lang:`, `fresh:` → parametry SearXNG.
6. **`digest` w `_inbox`** — zaplanowane zadanie, które rankiem mówi: „3 źródła się zmieniły”.
7. **`watchlist`** — `fetched_at` jako data ważności; vault zaczyna się starzeć i domagać uwagi.
8. **`anki`/`bibtex`/`outline`** — motywy tej samej wiedzy, zero konwersji.
9. **`usage.jsonl`** — system mierzy własne zużycie; po roku sam podpowiada, który sterownik wyrzucić.
10. **`tool manifest`** — wersjonowana lista narzędzi zamiast twardej ósemki. Koniec DLL hell.

## 4. Czego nie potrafił Microsoft

Nie chodzi o więcej funkcji. Chodzi o rzeczy, których **nowoczesne narzędzia w ogóle nie potrafią zaoferować**, bo są zbudowane z myślą o abonamencie, nie o właścicielu:

- **Czas jako dane.** Dziennik wiedzy w zagnieżdżonym repo `vault/`: `git -C vault log --oneline -- <temat>/` odpowiada na pytanie „co wiedziałem o X w marcu 2019?”. NotebookLM tego nie ma, bo nie ma historii. On ma.
- **Trwałość ponad wszystko.** Za 20 lat nie będzie hasła do logowania, ale będzie folder z plikami. Można go otworzyć w `less` na maszynie bez Dockera. To jest funkcja, której SaaS nie potrafi skopiować.
- **Komponowalność.** Rytuał ma 4 kroki, sterowników jest 12, uporządkowanych trójek 1320. Większość śmieszna, kilkanaście zmienia codzienną pracę. Nowe narzędzie nie dodaje funkcji — dodaje **możliwość złożenia**.
- **System, który się rozumie.** `explain=True`, prefiksy, stały format frontmatteru. Żadna wyszukiwarka nie pokazuje, dlaczego coś zwróciła. Jego tak.
- **Prywatność jako architektura.** Nie „ustawienie prywatności”, tylko fakt, że serwer siedzi na `127.0.0.1` i nie ma gdzie wysłać danych. Własność, nie przełącznik.
- **Samopoznanie.** Telemetria w zwykłym `.jsonl`, self-pruning, raport „których narzędzi nie używasz”. Narzędzie, które samo prosi o zwolnienie miejsca.

Nikt nie spodziewał się, że folder z plikami `.md` może być jednocześnie systemem operacyjnym wiedzy, dziennikiem czasu, terminalowym dashboardem i tablicą ogłoszeń dla agentów. A jednak może — bo nikt nie zabronił mu w tym folderze grzebać.

## 5. Jak on czyta `krytyk.md`

- „Gate B czerwony przez 19 zadań?” — *Tak. Więc zrobię wersjonowany manifest i przestanie być kruchy.*
- „Refresh gubi bieżącą wersję?” — *Wiem. Dodam wskaźnik w indeksie i stare pliki zostaną jako punkty przywrócenia.*
- „Prompt injection?” — *Oczywiście, że to widzę. Oznamę treść ze świata jako dane i dam jej ramkę. To następna poprawka.*
- „Zakres się rozjeżdża?” — *Nie rozjeżdża. Rytuał się nie zmienił. Zmieniło się tylko to, co pod spodem.*

Nie dyskutuje z krytyką. **Krytyka jest mu potrzebna tak samo jak śrubokręt.** Ale nie po to, żeby przestać — tylko żeby wiedzieć, który śrubokręt wziąć następnego wieczoru.

## 6. 20 lat, jeden wieczór w tygodniu

To około tysiąca wieczorów. Jeśli każdy przyniesie jedną małą poprawkę, po dwudziestu latach box będzie nie do poznania: 40 sterowników zamiast 12, własny język zapytań, graf wiedzy, dziennik zmian, TUI, lokalny model streszczający syntezy, a pod tym wszystkim — wciąż ten sam folder `vault/<temat>/*.md`, który otwiera się w `less`.

I to jest najpiękniejsze: **nikt nie pozna, że to wciąż ten sam system — a jednocześnie nikt nie będzie miał wątpliwości, że to wciąż on.**

Bo on nie naprawia Se-X MCP. On odkrywa, co Se-X MCP umiał cały czas, tylko nikt nie kazał mu tego pokazać.

## 7. Na koniec

`krytyk.md` ma rację co do sekwencji i trzech błędów technicznych. Ale on by powiedział: „Wiem. Naprawię to jutro. A pojutrze dodam coś, o czym ty jeszcze nie śnisz”.

Bo każdy lubi se-x. A on lubi go tak bardzo, że będzie go naprawiał długo po tym, jak wszyscy inni przejdą na nowszy system. I w końcu okaże się, że jego „stary” system robi rzeczy, których nowszy nigdy nie umiał. :)

[Plan zmian](ToDoZmiany.md) · [Krytyka](krytyk.md) · [Decyzja](docs/adr/ADR-001-se-x-mcp-evolution.md)
