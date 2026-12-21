# -*- coding: utf-8 -*-
"""
AgentOS — FastAPI Intercept Server  (Sub-Phase 1.3)
----------------------------------------------------
Acts as an HTTP guard proxy.  The SDK (or any agent framework) calls
POST /intercept before every tool invocation.  The server runs the
BudgetGuard + LoopDetector checks server-side and returns:

    {"allow": true}
    {"allow": false, "reason": "BUDGET CAP $5.00 HIT ..."}

State is kept in memory per agent_id (reset on server restart).
All decisions are written to the shared agentos.db SQLite log so the
same event stream feeds the future dashboard.

Endpoints
---------
POST /intercept          — main decision endpoint
GET  /health             — liveness probe
GET  /events             — tail recent log entries (for dashboard API)
GET  /events/{agent_id}  — full history for one agent
POST /reset/{agent_id}   — wipe in-memory state for an agent (testing)

Run
---
    cd server
    uvicorn main:app --reload --port 8000

Or from project root:
    uvicorn server.main:app --reload --port 8000
"""

import json
import os
import sys

# ── Make sure the project root is on sys.path so we can import agentos ──
_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from agentos.policy import load_policy, AgentPolicy
from agentos.logger import EventLogger, get_logger

# ──────────────────────────────────────────────────────────
#  App setup
# ──────────────────────────────────────────────────────────
app = FastAPI(
    title="AgentOS Guard Server",
    description="HTTP intercept proxy — decides allow/deny before every tool call.",
    version="0.2.0",
)

# Allow all origins in dev (lock this down for production)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Shared event logger (writes to agentos.db in the project root)
_DB_PATH = os.path.join(_ROOT, "agentos.db")
_logger: EventLogger = EventLogger(_DB_PATH)

def _init_leads_table() -> None:
    import sqlite3
    try:
        conn = sqlite3.connect(_DB_PATH)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pilot_leads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                email TEXT NOT NULL,
                name TEXT,
                company TEXT,
                use_case TEXT,
                created_at TEXT NOT NULL
            )
        """)
        conn.commit()
        conn.close()
    except Exception as exc:
        print(f"[AgentOS] Warning: could not init pilot_leads table: {exc}")

_init_leads_table()


# ──────────────────────────────────────────────────────────
#  In-memory agent state
#  { agent_id: AgentState }
# ──────────────────────────────────────────────────────────
class AgentState:
    """
    Tracks per-agent budget spend and loop detection entirely in memory.
    Created on first intercept call for that agent_id.
    """

    def __init__(self, policy: AgentPolicy, agent_id: str):
        self.policy = policy
        self.agent_id = agent_id
        self.total_spent: float = 0.0
        self.call_count: int = 0
        self._last_key: str = ""
        self._streak: int = 0

    # ── Budget ──────────────────────────────────────────

    def charge(self, cost_usd: float, tool: str) -> Optional[str]:
        """
        Accumulate cost.  Returns a denial reason string if cap is hit,
        or None if the call is allowed.
        """
        self.call_count += 1
        self.total_spent += cost_usd
        pct = (self.total_spent / self.policy.budget_usd) * 100

        # Log every tool_call
        _logger.log(
            self.agent_id, "tool_call",
            tool=tool,
            cost_usd=cost_usd,
            total_usd=self.total_spent,
            call_number=self.call_count,
        )

        # 80% warning
        prev_total = self.total_spent - cost_usd
        prev_pct = (prev_total / self.policy.budget_usd) * 100
        if prev_pct < 80.0 and pct >= 80.0:
            _logger.log(
                self.agent_id, "budget_warning",
                tool=tool,
                cost_usd=cost_usd,
                total_usd=self.total_spent,
                call_number=self.call_count,
                detail={"cap_usd": self.policy.budget_usd, "pct": round(pct, 1)},
            )

        # Cap hit
        if self.total_spent >= self.policy.budget_usd:
            reason = (
                f"BUDGET CAP ${self.policy.budget_usd:.2f} HIT  |  "
                f"total spent ${self.total_spent:.4f}  |  "
                f"calls so far: {self.call_count}"
            )
            _logger.log(
                self.agent_id, "budget_kill",
                tool=tool,
                total_usd=self.total_spent,
                call_number=self.call_count,
                detail={
                    "cap_usd": self.policy.budget_usd,
                    "total_spent": self.total_spent,
                    "call_number": self.call_count,
                    "shadow": self.policy.shadow,
                },
            )
            return reason

        return None

    # ── Loop detector ────────────────────────────────────

    def check_loop(self, tool: str, args: dict) -> Optional[str]:
        """
        Check for identical repeated calls.
        Returns a denial reason string if loop threshold is hit, else None.
        """
        key = f"{tool}::{json.dumps(args, sort_keys=True)}"

        if key == self._last_key:
            self._streak += 1
        else:
            self._streak = 1
            self._last_key = key

        if self._streak > 1:
            # Log every loop_warning starting at streak=2
            _logger.log(
                self.agent_id, "loop_warning",
                tool=tool,
                call_number=self.call_count + 1,   # +1 because charge() hasn't run yet
                detail={"streak": self._streak, "threshold": self.policy.loop_threshold},
            )

        if self._streak >= self.policy.loop_threshold:
            reason = (
                f"LOOP DETECTED  |  "
                f"'{tool}' called {self._streak}x in a row with identical args"
            )
            _logger.log(
                self.agent_id, "loop_kill",
                tool=tool,
                call_number=self.call_count + 1,
                detail={
                    "streak": self._streak,
                    "threshold": self.policy.loop_threshold,
                    "shadow": self.policy.shadow,
                },
            )
            return reason

        return None


# In-memory state registry
_agent_states: Dict[str, AgentState] = {}


def _get_state(agent_id: str) -> AgentState:
    """Return existing state for agent, or create it from policy.yaml."""
    if agent_id not in _agent_states:
        policy = load_policy(
            agent_name=agent_id,
            policy_file=os.path.join(_ROOT, "policy.yaml"),
        )
        _agent_states[agent_id] = AgentState(policy=policy, agent_id=agent_id)
    return _agent_states[agent_id]


# ──────────────────────────────────────────────────────────
#  Request / Response schemas
# ──────────────────────────────────────────────────────────
class InterceptRequest(BaseModel):
    agent_id: str = Field(..., description="Unique identifier for the agent run")
    tool: str = Field(..., description="Name of the tool being called")
    args: Dict[str, Any] = Field(default_factory=dict, description="Tool arguments")
    cost_usd: float = Field(
        ..., ge=0.0, description="Estimated cost of this tool call in USD"
    )


class InterceptResponse(BaseModel):
    allow: bool
    reason: Optional[str] = None
    total_usd: float = 0.0
    call_number: int = 0


# ──────────────────────────────────────────────────────────
#  Endpoints
# ──────────────────────────────────────────────────────────

@app.get("/health", tags=["system"])
def health():
    """Liveness probe — always returns 200 OK if the server is up."""
    return {"status": "ok", "version": "0.2.0"}


@app.post("/intercept", response_model=InterceptResponse, tags=["guard"])
def intercept(req: InterceptRequest):
    """
    Main decision endpoint.  Called before every tool invocation.

    Runs loop detection FIRST (cheap), then budget check.
    Returns allow=false + reason if either guard triggers.

    In shadow mode (policy.shadow=True):
      - Returns allow=true even when a guard would have fired.
      - The violation IS logged to the event DB either way.

    In enforce mode (policy.shadow=False):
      - Returns allow=false immediately on violation.
    """
    state = _get_state(req.agent_id)

    # 1. Loop check (runs before charge so call_count is still pre-increment)
    loop_reason = state.check_loop(req.tool, req.args)

    # 2. Budget check (increments call_count + total_spent)
    budget_reason = state.charge(req.cost_usd, req.tool)

    # Determine final verdict
    denial_reason = loop_reason or budget_reason

    if denial_reason and not state.policy.shadow:
        # Enforce mode — hard deny
        return InterceptResponse(
            allow=False,
            reason=denial_reason,
            total_usd=state.total_spent,
            call_number=state.call_count,
        )

    # Shadow mode OR no violation — allow
    return InterceptResponse(
        allow=True,
        reason=f"[SHADOW] WOULD HAVE DENIED: {denial_reason}" if denial_reason else None,
        total_usd=state.total_spent,
        call_number=state.call_count,
    )


@app.get("/events", tags=["observability"])
def get_events(limit: int = 20):
    """
    Return the last *limit* events from the event log (newest first).
    Used by the dashboard API route.
    """
    import sqlite3
    try:
        conn = sqlite3.connect(_logger.db_path)
        conn.row_factory = sqlite3.Row
        cur = conn.execute(
            "SELECT * FROM events ORDER BY id DESC LIMIT ?", (limit,)
        )
        rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        return {"events": rows, "count": len(rows)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/events/{agent_id}", tags=["observability"])
def get_agent_events(agent_id: str):
    """Return all events for one agent, oldest first."""
    rows = _logger.history(agent_id)
    return {"agent_id": agent_id, "events": rows, "count": len(rows)}


@app.post("/reset/{agent_id}", tags=["system"])
def reset_agent(agent_id: str):
    """
    Wipe in-memory state for *agent_id*.
    Useful for testing — does NOT delete DB rows.
    """
    if agent_id in _agent_states:
        del _agent_states[agent_id]
        return {"reset": True, "agent_id": agent_id}
    return {"reset": False, "agent_id": agent_id, "detail": "agent not found in state"}


@app.post("/seed-demo", tags=["system"])
def seed_demo():
    """
    Populate the DB with three canned demo scenarios so the dashboard
    has something to show without running Python locally.

    Scenario A: healthy_agent   — completes inside budget, no loops.
    Scenario B: budget_blowout  — hits $5 cap, killed by BudgetGuard.
    Scenario C: loop_agent      — repeats the same call, killed by LoopDetector.

    Safe to call multiple times (each call creates a fresh set of agents with
    a timestamp suffix so previous runs are preserved).
    """
    import time as _time
    suffix = str(int(_time.time()))[-5:]   # 5-digit suffix keeps IDs unique

    # Pre-built scenarios: list of (agent_id, tool, args_key, cost_usd)
    scenarios: list[dict] = [
        # A — healthy: 5 cheap, varied calls
        *[{"agent_id": f"healthy_agent_{suffix}", "tool": t, "args": {}, "cost_usd": 0.20}
          for t in ["read_doc", "summarise", "search_web", "format_output", "write_file"]],
        # B — budget blowout: 15 expensive calls → hits $5 cap
        *[{"agent_id": f"budget_blowout_{suffix}", "tool": "analyze_document",
           "args": {"doc": str(i)}, "cost_usd": 0.40}
          for i in range(15)],
        # C — loop: same call repeated → triggers loop detector
        *[{"agent_id": f"loop_agent_{suffix}", "tool": "search_web",
           "args": {"q": "latest news"}, "cost_usd": 0.10}
          for _ in range(8)],
    ]

    results = []
    for call in scenarios:
        req = InterceptRequest(**call)
        try:
            resp = intercept(req)
            results.append({"agent_id": call["agent_id"], "allow": resp.allow})
        except Exception as exc:
            results.append({"agent_id": call["agent_id"], "error": str(exc)})

    agents_seeded = list({r["agent_id"] for r in results})
    return {
        "seeded": True,
        "agents": agents_seeded,
        "calls": len(results),
        "suffix": suffix,
        "tip": "Refresh the dashboard to see the new runs.",
    }


# ──────────────────────────────────────────────────────────
#  Pilot Access Leads (CRM Storage in SQLite + Slack Notification)
# ──────────────────────────────────────────────────────────
class PilotLeadRequest(BaseModel):
    email: str = Field(..., description="Lead contact email")
    name: Optional[str] = Field(None, description="Contact name")
    company: Optional[str] = Field(None, description="Company or project name")
    use_case: Optional[str] = Field(None, description="Agent framework or use case")


@app.post("/pilot-lead", tags=["pilots"])
def create_pilot_lead(lead: PilotLeadRequest):
    """
    Capture a pilot access lead from the landing page modal,
    store it in agentos.db (pilot_leads table), and alert via Slack if configured.
    """
    import datetime
    import sqlite3

    email = lead.email.strip()
    if not email or "@" not in email:
        raise HTTPException(status_code=422, detail="Valid email address is required.")

    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    try:
        conn = sqlite3.connect(_DB_PATH)
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO pilot_leads (email, name, company, use_case, created_at) VALUES (?, ?, ?, ?, ?)",
            (email, lead.name or "", lead.company or "", lead.use_case or "", now),
        )
        lead_id = cur.lastrowid
        conn.commit()
        conn.close()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Database write failed: {exc}")

    # Audit log
    try:
        _logger.log(
            agent_id=f"lead_{lead_id}",
            event_type="pilot_lead_received",
            detail=json.dumps({"email": email, "company": lead.company or "", "name": lead.name or ""}),
        )
    except Exception:
        pass

    # Slack notification if webhook configured
    try:
        policy = load_policy()
        if policy.slack_webhook_url:
            from agentos.alerts import SlackAlerter
            alerter = SlackAlerter(policy.slack_webhook_url)
            alerter.send({
                "text": (
                    f"🚀 *New Pilot Lead Request!*\n"
                    f"• *Email:* `{email}`\n"
                    f"• *Company:* {lead.company or 'N/A'}\n"
                    f"• *Name:* {lead.name or 'N/A'}\n"
                    f"• *Use case:* {lead.use_case or 'N/A'}"
                )
            })
    except Exception:
        pass

    return {
        "success": True,
        "id": lead_id,
        "email": email,
        "message": "Pilot request received and recorded",
        "created_at": now,
    }


@app.get("/pilot-leads", tags=["pilots"])
def get_pilot_leads(limit: int = 50):
    """
    Return all submitted pilot leads ordered newest first.
    """
    import sqlite3
    try:
        conn = sqlite3.connect(_DB_PATH)
        conn.row_factory = sqlite3.Row
        cur = conn.execute("SELECT * FROM pilot_leads ORDER BY id DESC LIMIT ?", (limit,))
        rows = [dict(r) for r in cur.fetchall()]
        conn.close()
        return {"leads": rows, "count": len(rows)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))
