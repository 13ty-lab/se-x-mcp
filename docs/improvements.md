# Lista 35 potencjalnych usprawnień dla projektu Se-X MCP

## TUI (se_x_top.py)

1. Podgląd treści wybranego pliku (nowy panel/pasek pod wynikami).
2. Podświetlanie dopasowania (highlight) w wynikach wyszukiwania.
3. Sortowanie listy wyników (top tags, topic, data modyfikacji).
4. Debounce (np. 200 ms) przy wyszukiwaniu „search-as-you-type”.
5. Przycisk „Force refresh” (odświeżenie bez czekania na timer).
6. Motyw ciemny/jasny (toggle).
7. Komunikaty o błędach IO (odczyt/zapis plików) w TUI.
8. Konfiguracja domyślna (ścieżka vault, timeouty) w pliku konfiguracyjnym.
9. Wywołanie narzędzi MCP z TUI (z listy plików na pełny wynik serwera).
10. Eksport wyników (JSON/text) z TUI.

## Narzędzia MCP

11. Narzędzie `get_file` — odczyt pojedynczego pliku.
12. Narzędzie `list_topics` (jeden wpis na topic).
13. Narzędzie `list_tags` (zliczanie tagów).
14. Narzędzie `get_stats` (liczba plików, topiców, tagów).
15. Paginacja wyników wyszukiwania.
16. Walidacja danych wejściowych (schemat frontmatter).
17. Endpoint zdrowia indeksu (jeśli ArcticDB włączony; odwołania do ADR-002).
18. Narzędzie `rebuild_index` (odbudowa indeksu z vault).
19. Wyszukiwanie pełnotekstowe (dopasowanie w treści .md, nie tylko frontmatter/tags).

## Warstwa danych (ADR-002/ADR-003)

20. Zintegrowany pipeline jako jeden skrypt (prep_data → arb_proto → zapis ArcticDB).
21. Dedupe plików (spójne relpath/identyfikatory, niezależnie od nazwy).
22. Normalizacja frontmatter (slug tematów, case tagów, standardowe klucze).
23. Testy danych przykładowych (fixture vault) dla całego pipeline'u indeksacji.
24. Backup/zbior zrzutu indeksu (snapshot).
25. Reindex delta — tylko zmienione pliki przy kolejnym uruchomieniu.
26. CLI do narzędzia indeksacyjnego (bez MCP).

## Jakość i proces

27. Konfiguracja CI (pytest, py_compile, lint).
28. Gate na pokrycie kodu (coverage minimum).
29. Pełny kontrakt statusów (zgodny z istniejącymi prefiksami statusowymi).
30. Aktualizacja README (architektura, lista ADR-001…003, instrukcje).

## Pozyskiwanie danych i wyszkukiwanie (core)

31. Obsługa plików bez frontmatter (fallback: topic z katalogu, title z nazwy pliku).
32. Cache wyszukiwania (unikanie ponownego odczytu plików przy kolejnych zapytaniach).
33. Detekcja duplikatów treści (ten sam tekst w wielu plikach → flaga duplikatu).
34. Snapshot metadanych plików (hash + mtime, do raportu zmian/staleness).
35. Import danych z formatów zewnętrznych (np. OKF) do vault.
