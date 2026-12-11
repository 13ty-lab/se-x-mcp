# ADR-003: Przetwarzanie danych wejściowych do warstwy indeksowej (ADR-002)

- **Status:** Proposed
- **Data:** 2026-12-11
- **Repositorium:** `https://github.com/13ty-lab/se-x-mcp`
- **Kanoniczna nazwa produktu:** **Se-X MCP**
- **Przekształca:** ADR-002 (opcjonalna warstwa indeksowa na bazie ArcticDB)

> „Zero baza danych” to reguła dla MCP-a. Przetwarzanie danych wejściowych do
> warstwy indeksowej jest osobny, jawny krok.

## 1. Kontekst

ADR-002 zakłada, że dane z `vault/` (pliki `.md`) są przekształcane do
DataFrame (kolumny: `relpath`, `topic`, `title`, `source`, `tags`). Ale surowo
odczyt plików nie wystarczy: potrzebne jest uporządkowanie — filtracja
niepoprawnych plików, normalizacja tagów, walidacja minimalna.

Stan: `.md` w `vault/` mają frontmatter (`title`, `source`, `tags` itd.),
ale nie ma jednej, wspólnej konwencji oczekiwania od kroków przetwarzania.

## 2. Decyzja

- Przetowanie (clean step) jest **oddzielnym, jawnym krokiem** przed indeksacją.
- Zasady: pomijaj katalogi zaczynające się od `_`; pomijaj pliki bez
  poprawnego frontmatter; normalizuj tagi (dedup + sort, separator `", "`);
  emituj wiersze gotowe do DataFrame (kolumny: `relpath`, `topic`, `title`,
  `source`, `tags`).
- Wynik: lista wierszy (np. JSON do stdout) — deterministyczny i testowalny.
- ADR-002 odnosi się do niego: prototyp `arb_proto.py` używa tej przetworzenia
  (zamiast oryginalnego odczytu).

## 3. Konsekwencje

- Dane indeksowane są spójne (brak duplikatów, tagi ujednolicone).
- Proces jest testowalny (test na danych przykładowych).
- Nie modyfikuje plików w `vault/` — czysta funkcja odczytu.
