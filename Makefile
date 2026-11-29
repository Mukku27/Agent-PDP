.PHONY: install test lint

PYTHON ?= python3

install:
	$(PYTHON) -m pip install -e "./agent-backend[dev]"
	$(PYTHON) -m pip install -e ./custom-mcp-server
	cd dashboard && npm install

test:
	cd agent-backend && $(PYTHON) -m pytest tests -q

lint:
	$(PYTHON) -m ruff check agent-backend custom-mcp-server
	cd dashboard && npx tsc --noEmit
