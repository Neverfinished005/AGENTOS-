# AgentOS — Makefile
# Works on Mac and Linux. Windows: use run_all.ps1 instead.
#
# Usage:
#   make dev          start server + dashboard (most common)
#   make demo         run the demo agents (generates sample events)
#   make test         run the full test suite
#   make install      pip install -e . (first time setup)
#   make init         generate policy.yaml interactively
#   make status       check server + DB health
#   make lint         run pyright / ruff (if installed)
#   make clean        remove __pycache__, .pytest_cache

.PHONY: dev demo test install init status lint clean help

# ── Setup ──────────────────────────────────────────────────────────────────
install:
	@echo "Installing Python package..."
	pip install -e .
	@echo "Installing dashboard dependencies..."
	cd dashboard && npm install
	@echo ""
	@echo "✓  Done. Run: make dev"

init:
	agentos init

# ── Development ────────────────────────────────────────────────────────────
dev:
	@bash run_all.sh

demo:
	@python demo.py

# ── Testing ────────────────────────────────────────────────────────────────
test:
	python -m pytest tests/ -v

test-integration:
	python -m pytest tests/test_langchain_integration.py -v

# ── Health ─────────────────────────────────────────────────────────────────
status:
	agentos status

# ── Lint ───────────────────────────────────────────────────────────────────
lint:
	@command -v ruff >/dev/null 2>&1 && ruff check agentos/ || echo "ruff not installed (pip install ruff)"

# ── Clean ──────────────────────────────────────────────────────────────────
clean:
	find . -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name ".pytest_cache" -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
	@echo "✓  Cleaned"

# ── Help ───────────────────────────────────────────────────────────────────
help:
	@echo ""
	@echo "  AgentOS — Available commands"
	@echo ""
	@echo "  make install   →  pip install -e . + npm install"
	@echo "  make init      →  generate policy.yaml"
	@echo "  make dev       →  start server + dashboard"
	@echo "  make demo      →  run demo agents (generates events)"
	@echo "  make test      →  run full test suite"
	@echo "  make status    →  check server + DB health"
	@echo "  make clean     →  remove __pycache__ etc."
	@echo ""

.DEFAULT_GOAL := help
