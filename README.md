# AgentOS — Runtime Governor for AI Agents

**AgentOS** is an open-source SDK that wraps any AI agent function with a real-time runtime governor.
It enforces budget caps and loop detection before runaway agents cost you money or spin forever.

---

## What It Does

| Capability | Detail |
|---|---|
| 💰 **Budget Guard** | Kills (or shadows) an agent the moment cumulative spend crosses a configurable cap |
| ♾️ **Loop Detector** | Kills (or shadows) an agent calling the same tool with identical args N times in a row |
| 👻 **Shadow Mode** | Detect and warn without stopping — perfect for new pilots to build trust |
| 📦 **Event Logger** | Persists every guard event to SQLite with Postgres-compatible schema |
| 🔔 **Slack Alerts** | Fires Slack Block Kit messages on budget/loop violations (zero-config if no webhook) |
| 🌐 **Intercept Proxy** | FastAPI server for multi-agent orchestrators (LangChain, CrewAI, AutoGen) |
| 📊 **Live Dashboard** | Next.js dashboard showing real-time agent runs, cost bars, and event timelines |

---

## Quick Start

### 1. Install dependencies

Needs Python 3.10+ and Node.js 18+.

```bash
pip install -e . pytest httpx
```

### 2. Start everything

```bash
bash run_all.sh        # macOS / Linux
```

```powershell
.\run_all.ps1          # Windows
```

On Windows this will:
- ✅ Run the full test suite
- 🚀 Start the intercept server on `http://localhost:8000`
- 🎬 Run the demo to seed events into `agentos.db`
- 📊 Start the dashboard on `http://localhost:3000`

On macOS and Linux it starts the server and the dashboard. Run `python demo.py` in a second
terminal to add events.

Press `Ctrl+C` to stop all services.

---

## LangChain Integration (drop-in, zero code changes)

```bash
pip install langchain langchain-core
```

```python
from langchain.agents import AgentType, initialize_agent
from agentos.integrations.langchain import AgentOSCallbackHandler

# One line — wraps any existing LangChain agent
handler = AgentOSCallbackHandler(
    agent_id="my_research_agent",
    budget_usd=5.0,           # hard cap: $5 per run
    loop_threshold=4,         # kill after 4 identical tool calls in a row
    # shadow=True by default — detects + warns, never kills on first pilot run
)

agent = initialize_agent(
    tools, llm,
    agent=AgentType.ZERO_SHOT_REACT_DESCRIPTION,
    callbacks=[handler],     # ← only change to existing code
)

agent.run("go research something")

# Results visible immediately at http://localhost:3000
print(f"Spent: ${handler.total_usd:.4f} across {handler.call_count} tool calls")
```

**Cost estimation options** (pick one):

```python
# A) Flat rate per tool call (default)
AgentOSCallbackHandler(cost_per_call=0.002)

# B) Per-tool table with wildcard fallback
AgentOSCallbackHandler(cost_table={"search_web": 0.005, "write_report": 0.01, "*": 0.001})

# C) Custom function (e.g. use token counts from LLM output)
AgentOSCallbackHandler(cost_estimator=lambda tool_name, tool_input: estimate(tool_name))
```

**Run the demo** (no API key needed):

```bash
python examples/langchain_demo.py
```

### 3. Open the dashboard

```
http://localhost:3000
```

---

## SDK Usage

### Decorator (simplest)

```python
from agentos import agent_guard

@agent_guard(budget_usd=5.00, loop_threshold=4, shadow=False)
def my_agent(_budget=None, _loop=None):
    for i, tool in enumerate(tools_to_call):
        result = call_tool(tool, args)
        _budget.charge(result.cost, call_number=i + 1, tool=tool.name)
        _loop.record(tool.name, args, call_number=i + 1)
    return "done"

my_agent()   # automatically guarded
```

### Policy file (recommended for production)

Edit `policy.yaml`:

```yaml
default:
  budget_usd: 5.00
  loop_threshold: 4
  shadow: true                             # warn-only for new agents
  slack_webhook_url: ""                    # paste your Slack webhook here

agents:
  my_production_agent:
    budget_usd: 25.00
    loop_threshold: 6
    shadow: false                          # enforce mode — hard kill
    slack_webhook_url: "https://hooks.slack.com/services/..."
```

### Intercept API (for orchestrators)

```bash
# Single tool-call decision
curl -X POST http://localhost:8000/intercept \
  -H "Content-Type: application/json" \
  -d '{"agent_id": "my_agent", "tool": "search_web", "args": {"q": "hello"}, "cost_usd": 0.003}'

# Response:
# {"allow": true,  "reason": null,          "total_usd": 0.003}
# {"allow": false, "reason": "BUDGET CAP…", "total_usd": 5.04}
```

---

## Architecture

```
agentos/
  guard.py       ← BudgetGuard + LoopDetector + @agent_guard decorator
  logger.py      ← SQLite event persistence (WAL mode)
  alerts.py      ← Slack Block Kit alerts (silently skipped if no webhook)
  policy.py      ← YAML policy loader with cascading resolution
  exceptions.py  ← AgentKilled exception

server/
  main.py        ← FastAPI intercept proxy + /events + /reset endpoints

dashboard/
  app/
    page.tsx          ← Live runs overview (polls every 5s)
    agent/[id]/page   ← Per-agent event timeline
    api/events/       ← Next.js API route → FastAPI proxy

tests/
  test_budget_guard.py    ← 9 unit tests
  test_loop_detector.py   ← 9 unit tests
  test_shadow_mode.py     ← 7 integration tests
  test_policy_loader.py   ← 8 unit tests
  test_api.py             ← 11 API endpoint tests
  test_pilot_leads.py     ← 3 API endpoint tests
  test_langchain_integration.py ← 20 tests (needs langchain-core)
```

---

## Running Tests

```bash
pip install -e ".[dev]"
python -m pytest tests/ -v
```

The LangChain tests are skipped if `langchain-core` is not installed.

---

## Configuration Reference

| Field | Default | Description |
|---|---|---|
| `budget_usd` | `5.00` | Dollar cap per agent run |
| `loop_threshold` | `4` | Identical consecutive calls before loop violation |
| `shadow` | `true` | `true` = warn only, `false` = hard kill |
| `slack_webhook_url` | `""` | Slack incoming webhook URL (empty = disabled) |

Resolution order: **inline decorator args > agents.name block > default block > hard-coded defaults**

---

## Slack Alerts

Paste your webhook URL in `policy.yaml`:

```yaml
default:
  slack_webhook_url: "https://hooks.slack.com/services/T.../B.../..."
```

Events that fire alerts: `budget_warning` · `budget_kill` · `loop_warning` · `loop_kill` · `agent_killed` · `agent_completed`

---

## Roadmap

| Phase | Status |
|---|---|
| Phase 1 — The Governor (guard, logger, alerts, server, dashboard, tests) | ✅ **Complete** |
| Phase 2 — Billing & Monetisation | 🔒 Locked |
| Phase 3 — Enterprise Trust | 🔒 Locked |
| Phase 4 — Funding / Seed Round | 🔒 Locked |

---

## License

[MIT](LICENSE)
