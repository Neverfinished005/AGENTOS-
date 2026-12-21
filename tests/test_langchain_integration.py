# -*- coding: utf-8 -*-
"""
tests/test_langchain_integration.py
------------------------------------
Tests for AgentOSCallbackHandler — verifies guard behaviour hooks
correctly into the LangChain callback system.

Does NOT require a real LLM or API key.
"""
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import pytest
from uuid import uuid4

# LangChain is an optional extra: skip this file, not the whole run, without it
pytest.importorskip("langchain_core")

from agentos.integrations.langchain import AgentOSCallbackHandler
from agentos.exceptions import AgentKilled


# ── Helpers ────────────────────────────────────────────────

def make_handler(**kwargs) -> AgentOSCallbackHandler:
    """Create a handler with sensible test defaults."""
    defaults = {
        "agent_id": "test_agent",
        "budget_usd": 1.00,
        "loop_threshold": 3,
        "shadow": True,
        "cost_per_call": 0.10,
        "policy_file": "/nonexistent/policy.yaml",  # force hard-coded defaults
    }
    defaults.update(kwargs)
    return AgentOSCallbackHandler(**defaults)


def tool_start(handler: AgentOSCallbackHandler, tool_name: str, input_str: str = "test"):
    """Fire on_tool_start for a given tool."""
    handler.on_tool_start(
        serialized={"name": tool_name},
        input_str=input_str,
        run_id=uuid4(),
    )


# ── Cost estimation ────────────────────────────────────────

class TestCostEstimation:
    def test_flat_cost_per_call(self):
        h = make_handler(cost_per_call=0.25)
        tool_start(h, "search_web")
        assert h.total_usd == pytest.approx(0.25)

    def test_cost_table_lookup(self):
        h = make_handler(
            cost_per_call=0.001,
            cost_table={"search_web": 0.50, "*": 0.005},
        )
        tool_start(h, "search_web")
        assert h.total_usd == pytest.approx(0.50)

    def test_cost_table_wildcard_fallback(self):
        h = make_handler(cost_table={"*": 0.07})
        tool_start(h, "unknown_tool")
        assert h.total_usd == pytest.approx(0.07)

    def test_cost_estimator_fn(self):
        h = make_handler(cost_estimator=lambda name, inp: 0.999)
        tool_start(h, "any_tool")
        assert h.total_usd == pytest.approx(0.999)

    def test_cost_accumulates_across_calls(self):
        h = make_handler(cost_per_call=0.10)
        tool_start(h, "t1")
        tool_start(h, "t2", "different")
        tool_start(h, "t3", "also different")
        assert h.total_usd == pytest.approx(0.30)

    def test_call_counter_increments(self):
        h = make_handler(cost_per_call=0.01)
        tool_start(h, "t", "a")
        tool_start(h, "t", "b")
        tool_start(h, "t", "c")
        assert h.call_count == 3


# ── Shadow mode ────────────────────────────────────────────

class TestShadowMode:
    def test_shadow_does_not_raise_on_budget(self):
        h = make_handler(budget_usd=0.05, cost_per_call=0.10, shadow=True)
        # First call: $0.10 exceeds $0.05 cap — shadow should NOT raise
        tool_start(h, "search", "q")
        assert h.was_killed is False

    def test_shadow_does_not_raise_on_loop(self):
        h = make_handler(loop_threshold=2, shadow=True, cost_per_call=0.001)
        tool_start(h, "search", "same_query")
        tool_start(h, "search", "same_query")
        # 3rd call exceeds loop_threshold=2 — shadow, no raise
        tool_start(h, "search", "same_query")
        assert h.was_killed is False

    def test_shadow_continues_accumulating_after_cap(self):
        h = make_handler(budget_usd=0.05, cost_per_call=0.10, shadow=True)
        for _ in range(5):
            tool_start(h, "t", "x")
        assert h.total_usd == pytest.approx(0.50)
        assert h.call_count == 5

    def test_shadow_is_default_when_not_specified(self):
        # No shadow kwarg → reads policy → policy missing → _DEFAULTS → True
        h = make_handler()
        assert h._budget.shadow is True
        assert h._loop.shadow is True


# ── Enforce mode ───────────────────────────────────────────

class TestEnforceMode:
    def test_enforce_raises_on_budget(self):
        h = make_handler(budget_usd=0.05, cost_per_call=0.10, shadow=False)
        with pytest.raises(AgentKilled, match="BUDGET"):
            tool_start(h, "search", "q")

    def test_enforce_raises_on_loop(self):
        # threshold=3: kill fires when streak reaches 3 (on the 3rd identical call)
        h = make_handler(loop_threshold=3, shadow=False, cost_per_call=0.001)
        tool_start(h, "search", "same")   # streak=1
        tool_start(h, "search", "same")   # streak=2, warning
        with pytest.raises(AgentKilled, match="LOOP"):
            tool_start(h, "search", "same")   # streak=3 → kill

    def test_killed_flag_set_in_enforce(self):
        h = make_handler(budget_usd=0.05, cost_per_call=0.10, shadow=False)
        with pytest.raises(AgentKilled):
            tool_start(h, "search", "q")
        assert h.was_killed is True

    def test_killed_blocks_subsequent_calls(self):
        """After enforce kill, further on_tool_start calls are silently skipped."""
        h = make_handler(budget_usd=0.05, cost_per_call=0.10, shadow=False)
        try:
            tool_start(h, "t", "a")   # kills here
        except AgentKilled:
            pass
        # Subsequent call — already killed, should NOT raise again
        tool_start(h, "t", "b")   # no raise expected
        assert h.call_count == 1   # second call didn't actually run


# ── on_agent_finish ────────────────────────────────────────

class TestAgentFinish:
    def test_finish_does_not_raise(self):
        h = make_handler()
        # on_agent_finish accepts Any — use a plain namespace so tests have zero extra imports
        import types
        finish = types.SimpleNamespace(return_values={"output": "done"}, log="done")
        h.on_agent_finish(finish, run_id=uuid4())   # no exception

    def test_finish_after_tool_calls(self):
        h = make_handler(cost_per_call=0.10)
        tool_start(h, "t", "a")
        tool_start(h, "t", "b")

        import types
        h.on_agent_finish(
            types.SimpleNamespace(return_values={"output": "done"}, log="done"),
            run_id=uuid4(),
        )
        assert h.total_usd == pytest.approx(0.20)
        assert h.call_count == 2


# ── on_chain_error ─────────────────────────────────────────

class TestChainError:
    def test_chain_error_logs_without_crashing(self):
        h = make_handler()
        # Should not raise — just log
        h.on_chain_error(ValueError("boom"), run_id=uuid4())

    def test_chain_error_with_agent_killed(self):
        h = make_handler()
        exc = AgentKilled("BUDGET CAP", context={})
        h.on_chain_error(exc, run_id=uuid4())   # no raise expected


# ── Integration: simulate a full LangChain run manually ───

class TestFullRunSimulation:
    """
    Simulates the callback sequence LangChain fires during a real agent run:
      on_tool_start × N → on_agent_finish (happy path)
      on_tool_start × N → on_chain_error (kill path)
    """
    def test_happy_path_three_different_tools(self):
        h = make_handler(budget_usd=5.0, cost_per_call=0.10, shadow=False)
        tool_start(h, "search_web", "AI safety")
        tool_start(h, "summarise_page", "https://example.com")
        tool_start(h, "write_report", "AI safety")

        import types
        h.on_agent_finish(
            types.SimpleNamespace(return_values={"output": "report written"}, log="done"),
            run_id=uuid4(),
        )
        assert h.was_killed is False
        assert h.total_usd == pytest.approx(0.30)
        assert h.call_count == 3

    def test_enforce_loop_kill_mid_run(self):
        # threshold=3: kill fires on the 3rd identical consecutive call
        h = make_handler(loop_threshold=3, shadow=False, cost_per_call=0.001)

        tool_start(h, "search_web", '{"query": "same"}')   # streak=1
        tool_start(h, "search_web", '{"query": "same"}')   # streak=2, warning

        with pytest.raises(AgentKilled):
            tool_start(h, "search_web", '{"query": "same"}')   # streak=3 → kill

        # Simulate LangChain catching the exception and calling on_chain_error
        exc = AgentKilled("LOOP DETECTED", context={})
        h.on_chain_error(exc, run_id=uuid4())   # should not raise

        assert h.was_killed is True
