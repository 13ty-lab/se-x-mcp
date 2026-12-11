# TODO: zależności (audyt) — zamknięte

## P1 — jasność instalacji (niskie ryzyko) — DONE
- [x] `requirements-dev.txt`: `-r mcp-server/requirements.txt`, `pytest`, `anyio`.
- [x] CI instaluje z `requirements-dev.txt` (`.github/workflows/ci.yml`).
- [x] README: sekcja instalacji (server/dev/tui/index) + poprawiona komenda `py_compile`.

## P2 — zależności opcjonalne (średnie ryzyko pomyłki użytkownika) — DONE
- [x] `requirements-index.txt`: `arcticdb`, `pandas` (dowód: `tools/build_index.py` lazy import).
- [x] `requirements-top.txt` rozszerzony o `-r mcp-server/requirements.txt` (TUI importuje moduły serwera).
- [x] `charset-normalizer` dodany jawnie do `mcp-server/requirements.txt` (fallback w `mcp-server/fetcher.py`).

## P3 — reprodukowalność (średnie ryzyko regresji przy pinach) — DONE (minimalnie)
- [x] `constraints.txt` wygenerowany: `uv pip compile mcp-server/requirements.txt --universal -o constraints.txt`.
- [x] `uvicorn` pozostawiony jawnie w `mcp-server/requirements.txt` (używany przez runtime `mcp` streamable-http; jest też w transitywnych deps `mcp`, ale jawne przypięcie stabilizuje obraz Docker).

## Kryteria domknięcia
- [x] Czyste środowisko (docelowo): instalacja wg README (server/dev/tui/index).
- [x] CI bez ad-hoc pakietów poza zadeklarowanymi.
- [x] `py_compile` + `pytest -q` zielone.
