# ADR-002: Opcjonalna warstwa indeksowa na bazie ArcticDB (derivowana z vault)

- **Status:** Proposed
- **Data:** 2026-12-11
- **Repositorium:** `https://github.com/13ty-lab/se-x-mcp`
- **Kanoniczna nazwa produktu:** **Se-X MCP**
- **Przekształca:** brak (Nowa warstwa obok istniejącej)

> „Zero baza danych” to reguła dla MCP-a. ArcticDB jest candidate dla następnej warstwy.

## 1. Kontekst

MCP nadal przechowuje dane wyłącznie jako pliki `.md` w `./vault/`. `search_vault`
i `list_topics` działają poprawnie, ale ich wydajność rośnie liniowo z liczbą plików
(scany wszystkich `.md`). Krytyka z ADR-001: „brak filtrów `kind`/`tag`/data,
brak bezpiecznego narzędzia do odczytu konkretnego pliku”.

ArcticDB to serverless DataFrame database engine dla ekosystemu Python (Pandas),
z Python-native API, zero serwerów, bitemporal versioning, storage: lokalny
`lmdb://` (alternatywnie S3). Nie przechowuje obiektów Pythona — dane muszą być
przekształcane do DataFrame.

## 2. Decyzja

- ADR-001 pozostaje: MCP = zero baza danych.
- Nowa, **opcjonalna** warstwa indeksowa: skrypt/prototyp odczytuje `.md` z vault,
  buduje wiersze z metadanych frontmatter (relpath, topic, title, source, tags) i
  zapisuje je jako DataFrame do ArcticDB (np. przez `lmdb://`).
- Warstwa derivowana: `vault/` pozostaje source of truth; indeks jest przebudowywany
  (np. pełny rebuild przy zmianie vault).
- Nie wchodzi w kontrakt MCP (nowe narzędzie `search_index` tylko po osobnej decyzji).

## 3. Konsekwencje

- Szybsze zapytania (filtracja po topic/tag, sortowanie, agregacje) na danych wyciągniętych.
- Nowa zależność (`arcticdb`) tylko w warstwie indeksowej, nie w MCP.
- Ryzyko rozbieżności (vault vs indeks) — łagodzone przez full rebuild.
