# -*- coding: utf-8 -*-
import os, sys
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

"""
Shadow mode verification — runs silently, asserts outcomes, exits 0 on pass.
"""

import time
from agentos import agent_guard, AgentKilled

TOOL_COSTS = {"analyze_document": 0.42, "search_web": 0.0035}

def call_tool(name, args):
    time.sleep(0.02)
    return {"result": "fake", "cost_usd": TOOL_COSTS.get(name, 0.05)}


# ── Shadow budget: should WARN but NOT kill ──────────────
@agent_guard(shadow=True, budget_usd=1.00, loop_threshold=99)
def shadow_budget_test(_budget=None, _loop=None):
    for i in range(1, 5):   # 4 * $0.42 = $1.68 → over budget but shadow
        _loop.record("analyze_document", {"doc": "x"}, i)
        r = call_tool("analyze_document", {})
        _budget.charge(r["cost_usd"], i)
    return "completed"

result = shadow_budget_test()
assert result == "completed", f"Expected 'completed', got {result!r}"
print("PASS: shadow budget — agent ran past cap, was NOT killed")


# ── Shadow loop: should WARN but NOT kill ────────────────
@agent_guard(shadow=True, budget_usd=999.0, loop_threshold=2)
def shadow_loop_test(_budget=None, _loop=None):
    for i in range(1, 6):   # 5 identical calls → over threshold but shadow
        _loop.record("search_web", {"q": "same"}, i)
        r = call_tool("search_web", {})
        _budget.charge(r["cost_usd"], i)
    return "completed"

result = shadow_loop_test()
assert result == "completed", f"Expected 'completed', got {result!r}"
print("PASS: shadow loop   — agent ran past streak, was NOT killed")


# ── Enforce budget: MUST kill ─────────────────────────────
@agent_guard(shadow=False, budget_usd=1.00, loop_threshold=99)
def enforce_budget_test(_budget=None, _loop=None):
    for i in range(1, 10):
        _loop.record("analyze_document", {"doc": "x"}, i)
        r = call_tool("analyze_document", {})
        _budget.charge(r["cost_usd"], i)
    return "should_not_reach"

result = enforce_budget_test()   # guard swallows AgentKilled, returns None
assert result is None, f"Expected None (killed), got {result!r}"
print("PASS: enforce budget — agent was killed, returned None")


# ── Enforce loop: MUST kill ───────────────────────────────
@agent_guard(shadow=False, budget_usd=999.0, loop_threshold=3)
def enforce_loop_test(_budget=None, _loop=None):
    for i in range(1, 10):
        _loop.record("search_web", {"q": "same"}, i)
        r = call_tool("search_web", {})
        _budget.charge(r["cost_usd"], i)
    return "should_not_reach"

result = enforce_loop_test()     # guard swallows AgentKilled, returns None
assert result is None, f"Expected None (killed), got {result!r}"
print("PASS: enforce loop  — agent was killed, returned None")


print("\nAll shadow/enforce assertions passed.")
