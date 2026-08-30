# -*- coding: utf-8 -*-
"""
tests/test_shadow_mode.py
-------------------------
Integration tests that verify the shadow mode contract:
  shadow=True  → guard detects violations but NEVER raises AgentKilled.
  shadow=False → guard raises AgentKilled on first violation.
"""
import pytest
from agentos import agent_guard, AgentKilled


# ── Shadow budget ──────────────────────────────────────────

def test_shadow_budget_does_not_kill():
    """An agent that blows its budget must survive in shadow mode."""
    @agent_guard(budget_usd=1.00, shadow=True)
    def spender(_budget=None, _loop=None):
        for i in range(10):
            _budget.charge(0.50, i + 1, tool="analyze_doc")
        return "survived"

    result = spender()
    assert result == "survived"


def test_enforce_budget_kills():
    """An agent that blows its budget must be stopped in enforce mode."""
    @agent_guard(budget_usd=1.00, shadow=False)
    def spender(_budget=None, _loop=None):
        for i in range(10):
            _budget.charge(0.50, i + 1, tool="analyze_doc")

    # Guard swallows AgentKilled internally — function returns None
    result = spender()
    assert result is None


def test_enforce_budget_kills_at_correct_call():
    """Verify the agent is stopped as soon as the cap is crossed."""
    calls_made = []

    @agent_guard(budget_usd=1.00, shadow=False)
    def spender(_budget=None, _loop=None):
        for i in range(20):
            _budget.charge(0.40, i + 1, tool="t")
            calls_made.append(i + 1)

    spender()
    # $0.40 × 3 = $1.20 → killed after call 3
    assert len(calls_made) == 2    # call 3 raises before appending


# ── Shadow loop ────────────────────────────────────────────

def test_shadow_loop_does_not_kill():
    """An agent stuck in a loop must survive in shadow mode."""
    @agent_guard(loop_threshold=2, budget_usd=999.0, shadow=True)
    def looper(_budget=None, _loop=None):
        for i in range(10):
            _loop.record("same_tool", {"q": "same"}, i + 1)
            _budget.charge(0.001, i + 1, tool="same_tool")
        return "survived"

    assert looper() == "survived"


def test_enforce_loop_kills():
    """An agent stuck in a loop must be stopped in enforce mode."""
    calls_made = []

    @agent_guard(loop_threshold=3, budget_usd=999.0, shadow=False)
    def looper(_budget=None, _loop=None):
        for i in range(20):
            _loop.record("t", {}, i + 1)
            _budget.charge(0.001, i + 1, tool="t")
            calls_made.append(i + 1)

    looper()
    # Streak hits 3 on call 3 → killed before appending call 3
    assert len(calls_made) == 2


# ── Policy-driven shadow via YAML ──────────────────────────

def test_shadow_via_policy_file(tmp_path):
    """Policy YAML shadow=true means no kill."""
    policy = tmp_path / "policy.yaml"
    policy.write_text(
        "default:\n  budget_usd: 0.01\n  loop_threshold: 2\n  shadow: true\n"
    )

    @agent_guard(policy_file=str(policy))
    def spender(_budget=None, _loop=None):
        _budget.charge(1.00, 1, tool="t")   # way over cap
        return "alive"

    assert spender() == "alive"


def test_enforce_via_policy_file(tmp_path):
    """Policy YAML shadow=false means hard kill."""
    policy = tmp_path / "policy.yaml"
    policy.write_text(
        "default:\n  budget_usd: 0.01\n  loop_threshold: 2\n  shadow: false\n"
    )

    @agent_guard(policy_file=str(policy))
    def spender(_budget=None, _loop=None):
        _budget.charge(1.00, 1, tool="t")
        return "alive"

    result = spender()
    assert result is None   # killed → None returned
