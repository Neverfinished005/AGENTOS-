#!/usr/bin/env bash
# run_all.sh — AgentOS one-command startup (Mac / Linux)
# Usage: bash run_all.sh
set -euo pipefail

RESET="\033[0m"; BOLD="\033[1m"; GREEN="\033[92m"; CYAN="\033[96m"; YELLOW="\033[93m"

echo -e "\n${BOLD}  AgentOS — Starting up${RESET}\n"

# ── Pre-flight checks ──────────────────────────────────────────────────────
check_cmd() {
  if ! command -v "$1" &>/dev/null; then
    echo -e "  ${YELLOW}✕  '$1' not found.${RESET} $2"
    exit 1
  fi
}
check_cmd python3  "Install Python 3.10+ from https://python.org"
check_cmd node     "Install Node.js 18+ from https://nodejs.org"
check_cmd npm      "Install Node.js 18+ from https://nodejs.org"

# ── 1. Python package ─────────────────────────────────────────────────────
if ! python3 -c "import agentos" &>/dev/null; then
  echo -e "  ${CYAN}→  Installing Python dependencies...${RESET}"
  pip install -e . --quiet
fi
echo -e "  ${GREEN}✓${RESET}  Python package ready"

# ── 2. Create policy.yaml if missing ──────────────────────────────────────
if [ ! -f policy.yaml ]; then
  echo -e "  ${CYAN}→  Creating default policy.yaml...${RESET}"
  agentos init -y
fi
echo -e "  ${GREEN}✓${RESET}  policy.yaml found"

# ── 3. Dashboard deps ─────────────────────────────────────────────────────
if [ ! -d dashboard/node_modules ]; then
  echo -e "  ${CYAN}→  Installing dashboard dependencies (npm install)...${RESET}"
  npm install --prefix dashboard --silent
fi
echo -e "  ${GREEN}✓${RESET}  Dashboard dependencies ready"

# ── 4. Start FastAPI server ───────────────────────────────────────────────
echo -e "\n  ${CYAN}→  Starting FastAPI server on http://localhost:8000${RESET}"
uvicorn server.main:app --port 8000 --log-level warning &
SERVER_PID=$!

# Give server a moment to start
sleep 2
if ! curl -s http://localhost:8000/health >/dev/null 2>&1; then
  echo -e "  ${YELLOW}⚠  Server didn't start cleanly — check logs above${RESET}"
else
  echo -e "  ${GREEN}✓${RESET}  Server is UP  (http://localhost:8000)"
fi

# ── 5. Start Next.js dashboard ───────────────────────────────────────────
echo -e "  ${CYAN}→  Starting dashboard on http://localhost:3000${RESET}"
npm run dev --prefix dashboard -- --port 3000 &
DASHBOARD_PID=$!

sleep 3
echo -e "\n  ${GREEN}${BOLD}✓  AgentOS is running${RESET}"
echo -e "  ${CYAN}  Dashboard  → http://localhost:3000${RESET}"
echo -e "  ${CYAN}  API        → http://localhost:8000/docs${RESET}"
echo -e "  ${CYAN}  Run demo   → python demo.py${RESET}"
echo -e "\n  Press Ctrl+C to stop all services.\n"

# ── Cleanup on exit ───────────────────────────────────────────────────────
trap "echo -e '\n  Stopping services...'; kill $SERVER_PID $DASHBOARD_PID 2>/dev/null; exit 0" INT TERM
wait
