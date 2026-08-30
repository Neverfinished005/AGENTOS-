# -*- coding: utf-8 -*-
import os, sys
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

"""
AgentOS — Phase 1.1 Demo
--------------------------
Three agents that exercise the guard system. Policy is loaded from
policy.yaml — no hardcoded values in the agent code itself.

  Demo 1 : HEALTHY AGENT
      Does 3 different tasks and exits cleanly.
      AgentOS is completely invisible — this is the point.

  Demo 2 : BUDGET BLOWOUT
      Calls analyze_document ($0.42/call) forever.
      Policy: budget_usd=5.00, shadow=false → hard-killed at ~call 12.

  Demo 3 : INFINITE LOOP
      Calls search_web with the exact same args forever.
      Policy: loop_threshold=4, shadow=false → hard-killed at streak=4.

Run:  python demo.py
"""

import time
from agentos import agent_guard, AgentKilled


# ─────────────────────────────────────────────
#  Fake tool registry  (simulates LLM tool calls)
# ─────────────────────────────────────────────
TOOL_COSTS = {
    "search_web":        0.0035,   # cheap retrieval
    "analyze_document":  0.4200,   # heavy GPT-4o call
    "send_email":        0.0010,   # near-free
    "query_database":    0.0800,   # moderate
}

def call_tool(name: str, args: dict) -> dict:
    """Simulates a tool call — returns a fake result and its cost."""
    cost = TOOL_COSTS.get(name, 0.05)
    time.sleep(0.05)          # tiny pause so output is readable
    return {"result": f"[fake output from {name}]", "cost_usd": cost}


# ─────────────────────────────────────────────
#  Demo 1 — Healthy Agent
#  Loads policy from: agents.healthy_agent in policy.yaml
# ─────────────────────────────────────────────
@agent_guard(policy_name="healthy_agent")
def healthy_agent(_budget=None, _loop=None):
    """
    A well-written agent that does 3 different tasks and exits cleanly.
    Proves AgentOS is completely invisible when agents behave.
    """
    steps = [
        ("search_web",        {"query": "AgentOS documentation"}),
        ("analyze_document",  {"doc_id": "results.pdf", "mode": "summary"}),
        ("send_email",        {"to": "team@company.com", "subject": "Done"}),
    ]
    for i, (tool, args) in enumerate(steps, start=1):
        _loop.record(tool, args, i)
        response = call_tool(tool, args)
        _budget.charge(response["cost_usd"], i, tool=tool)

    return "Task complete."


# ─────────────────────────────────────────────
#  Demo 2 — Budget Blowout Agent
#  Loads policy from: agents.budget_blowout_agent in policy.yaml
# ─────────────────────────────────────────────
@agent_guard(policy_name="budget_blowout_agent")
def budget_blowout_agent(_budget=None, _loop=None):
    """
    A naive agent that keeps running a heavy analysis tool in a loop.
    It never converges — just burns money until AgentOS steps in.
    Bug: no exit condition.
    """
    call_n = 0
    while True:
        call_n += 1
        tool   = "analyze_document"
        args   = {"doc_id": "contract_v1.pdf", "mode": "full"}

        _loop.record(tool, args, call_n)
        response = call_tool(tool, args)
        _budget.charge(response["cost_usd"], call_n, tool=tool)


# ─────────────────────────────────────────────
#  Demo 3 — Infinite Loop Agent
#  Loads policy from: agents.infinite_loop_agent in policy.yaml
# ─────────────────────────────────────────────
@agent_guard(policy_name="infinite_loop_agent")
def infinite_loop_agent(_budget=None, _loop=None):
    """
    A buggy agent stuck searching the same query forever.
    It never updates its search terms — classic agent failure mode.
    """
    call_n = 0
    while True:
        call_n += 1
        tool = "search_web"
        args = {"query": "best way to fix null pointer exception java"}  # never changes

        _loop.record(tool, args, call_n)
        response = call_tool(tool, args)
        _budget.charge(response["cost_usd"], call_n, tool=tool)


# ─────────────────────────────────────────────
#  Runner
# ─────────────────────────────────────────────
DIVIDER = "\n" + "=" * 55 + "\n"

if __name__ == "__main__":
    print(DIVIDER)
    print("  🟢  DEMO 1: HEALTHY AGENT  (should complete cleanly)")
    print(DIVIDER)
    healthy_agent()

    print(DIVIDER)
    print("  🔴  DEMO 2: BUDGET BLOWOUT AGENT")
    print("       $0.42/call · cap $5.00 · expect kill ~call 12")
    print(DIVIDER)
    budget_blowout_agent()

    print(DIVIDER)
    print("  🔴  DEMO 3: INFINITE LOOP AGENT")
    print("       same tool, same args · expect kill at streak = 4")
    print(DIVIDER)
    infinite_loop_agent()

    print("\n✅  All demos complete. AgentOS protected every run.\n")
