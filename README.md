# Se-X MCP

> Każdy lubi Se-X. Ten projekt bierze ten fakt bardzo poważnie — i bardzo dosłownie.

**Se-X** to prywatny asystent researchu, który pomaga Ci szukać w sieci, ale nie traktuje internetu jak jednorazowej randki. Kiedy trafisz na coś wartościowego, Se-X pomaga to zatrzymać: pobiera źródło, czyści je z sieciowego hałasu i zapisuje jako porządną notatkę Markdown w Twoim `vault/`.

Nazwa jest żartem. Efekt jest praktyczny: mniej zgubionych linków, więcej rzeczy, do których naprawdę da się wrócić.

## O co tu chodzi

SearXNG robi pierwsze spojrzenie — znajduje kandydatów. MCP robi drugie — pomaga przeczytać, ocenić i zachować to, co warte uwagi. `vault/` jest pamięcią długą: lokalną, plikową, Twoją.

To nie jest kolejny „magiczny internetowy mózg w chmurze”. To raczej mały, prywatny rytuał: poszukaj → przeczytaj → zapisz → wróć później mądrzejszy.

## Co dostajesz

- **Prywatny research lokalnie.** Serwisy domyślnie siedzą na `127.0.0.1`.
- **Vault jako źródło prawdy.** Wiedza ląduje w plikach `.md`, które możesz czytać, wersjonować i zabierać ze sobą.
- **MCP dla agentów i narzędzi.** Możesz podpiąć Se-X do klienta MCP i pracować na tym samym vaultcie.
- **Dziennik, nie ulotka.** Zapisane źródła mają metadane, temat, zapytanie i kontekst — więc „co ja właściwie znalazłem w marcu?” przestaje być pytaniem egzystencjalnym.

## Mały spacer po repo

- `mcp-server/` — serce MCP: narzędzia, zapis, wyszukiwanie, zdrowie.
- `config/` — ustawienia SearXNG.
- `vault/` — Twój lokalny magazyn wiedzy (osobny świat, osobne git repo).
- `docs/` — architektura, decyzje ADR, poradniki operacyjne i dev.
- `tools/` — narzędzia pomocnicze (np. pipeline indeksu).
- `tests/` — testy.
- `se_x_top.py` — mały dashboard w terminalu.

## Jak zacząć (bez nadmiernej ceremonii)

Najprostsza ścieżka to Docker:

```bash
cp .env.example .env
# ustaw SEARXNG_SECRET w .env
docker compose config --quiet
docker compose build mcp && docker compose up -d
docker compose ps
python3 verify.py
```

Po starcie: SearXNG jest pod `http://127.0.0.1:8888`, MCP pod `http://127.0.0.1:8890/mcp`, a health pod `http://127.0.0.1:8890/health`.

Jeśli chcesz wejść głębiej (instalacja lokalna, env, testy, CI, pipeline indeksu, rozwiązywanie problemów) — to celowo żyje w poradnikach, nie tutaj:

- [docs/operations.md](docs/operations.md) — uruchamianie, konfiguracja, troubleshooting.
- [docs/development.md](docs/development.md) — lokalny dev, testy, zależności, narzędzia.
- [docs/architecture.md](docs/architecture.md) — jak to działa od wejścia do wyniku.
- [docs/schema-se-x-v1.md](docs/schema-se-x-v1.md) — kontrakt frontmatter `se-x/v1` (draft).
- [docs/contributing.md](docs/contributing.md) — jak zmieniać projekt i dokumentację.
- [docs/adr/](docs/adr/) — decyzje architektoniczne.

## Granice i obietnice

- **Vault przed siecią.** Najpierw sprawdzamy, co już wiemy.
- **Zero bazy danych dla MCP.** Prawda jest w plikach.
- **Prywatność domyślnie.** Loopback, bez wystawiania na świat.
- **Bez udawania.** Rzeczy eksperymentalne/planowane są oznaczone w dokumentacji (np. opcjonalny indeks ArcticDB, TUI), a nie sprzedawane jako gotowy produkt.

## Dlaczego to ma przetrwać

MCP, modele i wyszukiwarki mogą się zmienić. Wartość Se-X ma zostać w czymś prostszym: lokalnym vaultcie z provenance, do którego da się wrócić po latach. Więcej: [WHY.md](WHY.md).

## Se-X top (TUI)

Tak, mamy też terminalowy dashboard: `python3 se_x_top.py`. Jest eksperymentalny, wymaga TTY i zależy od [pyTermTk](https://github.com/ceccopierangiolieugenio/pyTermTk) — *Python Terminal Toolkit, a Spiced Up Cross Compatible TUI Library 🌶️*. Cytujemy to z pełną świadomością: nazwa biblioteki pasuje do nazwy projektu zbyt dobrze, żeby udawać, że to przypadek.

## Licencja

[MIT](LICENSE) © 2026 spARK Tree <sparktreehere@gmail.com>
