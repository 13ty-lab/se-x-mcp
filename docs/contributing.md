# Contributing / utrzymanie

## Zanim zaczniesz

- Przeczytaj [../AGENTS.md](../AGENTS.md) (zasady operacyjne projektu).
- Sprawdź [architecture.md](architecture.md) i odpowiednie ADR-y w [`docs/adr/`](adr/).
- `vault/` to dane (osobne repo git) — nie mieszaj zmian danych z kodem.

## Zasady zmian

- **Małe, sprawdzalne zmiany.** Jedna intencja na PR/commit.
- **Nie osłabiaj `verify.py`** ani kontraktów status-prefixów narzędzi.
- **Bez ścieżek absolutnych** w artefaktach repo (wyjątek: lokalny `docker-compose.override*.yml`).
- **Nie commituj bez wyraźnej zgody użytkownika.**

## Testy i weryfikacja przed PR

```bash
python3 -m py_compile mcp-server/*.py tools/*.py verify.py
python3 -m pytest -q
docker compose config --quiet
# opcjonalnie pełne e2e (wymaga stacka):
# docker compose build mcp && docker compose up -d && python3 verify.py
```

## Commity

- Styl: **semantyczny** i po angielsku (np. `docs: ...`, `fix: ...`, `feat: ...`).
- Wymagane stopki (gdy commit jest tworzony przez agenta Sisyphus):

```text
Ultraworked with [Sisyphus](https://github.com/code-yeongyu/oh-my-openagent)

Co-authored-by: Sisyphus <clio-agent@sisyphuslabs.ai>
```

## Pull requesty

Szablon: `.github/pull_request_template.md`.


W opisie PR podaj:
- co i dlaczego (problem / zachowanie),
- wpływ na kontrakt narzędzi / statusy / vault format,
- jak zweryfikowano (komendy, wynik),
- ryzyka/rollout (jeśli dotyczy).

Nazewnictwo gałęzi: [DO USTALENIA ZESPOŁOWO] (brak wymuszonej konwencji w repo; propozycja: `feat/...`, `fix/...`, `docs/...`).

## Dokumentacja i ADR

- Zmieniasz zachowanie/konfigurację/komendy → aktualizuj `README.md` i/lub `docs/operations.md` / `docs/development.md`.
- Zmieniasz decyzję architektoniczną → dodaj/zmodyfikuj ADR (`docs/adr/ADR-00N-*.md`).
- Elementy eksperymentalne/planowane oznaczaj wprost (status + źródło).

## Vault

- `vault/` ma osobne repo git. Commituj zmiany vault osobno i tylko za zgodą użytkownika.
- Nie używaj vaultu testowego `_verify_test` jako miejsca na realne dane.
