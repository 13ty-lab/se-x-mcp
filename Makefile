.PHONY: help install install-dev install-tui install-index compile test verify compose-config up down logs index-json

PYTHON ?= python3

help:
	@echo "Se-X MCP targets:"
	@echo "  install        Install MCP runtime deps"
	@echo "  install-dev    Install dev/test deps"
	@echo "  install-tui    Install TUI deps (experimental)"
	@echo "  install-index  Install index pipeline deps (optional)"
	@echo "  compile        Compile-check Python sources"
	@echo "  test           Run pytest"
	@echo "  verify         Run verify.py (requires running stack)"
	@echo "  compose-config Validate docker compose config"
	@echo "  up             Build and start docker services"
	@echo "  down           Stop docker services"
	@echo "  logs           Tail docker logs"
	@echo "  index-json     Run index pipeline in JSON mode (VAULT=...)"

install:
	$(PYTHON) -m pip install -r mcp-server/requirements.txt

install-dev:
	$(PYTHON) -m pip install -r requirements-dev.txt

install-tui:
	$(PYTHON) -m pip install -r requirements-top.txt

install-index:
	$(PYTHON) -m pip install -r requirements-index.txt

compile:
	$(PYTHON) -m py_compile mcp-server/*.py tools/*.py verify.py

test:
	$(PYTHON) -m pytest -q

verify:
	$(PYTHON) verify.py

compose-config:
	docker compose config --quiet

up:
	docker compose build mcp && docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f --tail=100

index-json:
	@test -n "$(VAULT)" || (echo "Usage: make index-json VAULT=<vault_dir>"; exit 1)
	$(PYTHON) tools/build_index.py --vault "$(VAULT)" --json
