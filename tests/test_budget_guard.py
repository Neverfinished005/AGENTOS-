# -*- coding: utf-8 -*-
"""
tests/test_budget_guard.py
--------------------------
Unit tests for BudgetGuard.
"""
import pytest
from agentos.guard import BudgetGuard
from agentos.exceptions import AgentKilled


# ── Helpers ────────────────────────────────────────────────
def make_guard(cap=5.0, shadow=False) -> BudgetGuard:
    return BudgetGuard(cap_usd=cap, shadow=shadow, agent_id="test")


# ── Tests ──────────────────────────────────────────────────

class TestBudgetGuardEnforce:
    def test_single_charge_under_cap(self):
        g = make_guard(cap=5.0)
        g.charge(1.00, 1, tool="search_web")
        assert g.total == pytest.approx(1.00)

    def test_multiple_charges_accumulate(self):
        g = make_guard(cap=10.0)
        g.charge(1.0, 1); g.charge(2.0, 2); g.charge(3.0, 3)
        assert g.total == pytest.approx(6.0)

    def test_raises_when_cap_hit_exactly(self):
        g = make_guard(cap=5.0)
        g.charge(4.0, 1)
        with pytest.raises(AgentKilled) as exc_info:
            g.charge(1.0, 2)
        assert "BUDGET CAP" in str(exc_info.value)
        assert exc_info.value.event_type == "budget_kill"

    def test_raises_when_cap_exceeded(self):
        g = make_guard(cap=5.0)
        with pytest.raises(AgentKilled):
            g.charge(6.0, 1)

    def test_context_contains_correct_data(self):
        g = make_guard(cap=5.0)
        g.charge(3.0, 1)
        with pytest.raises(AgentKilled) as exc_info:
            g.charge(3.0, 2)
        ctx = exc_info.value.context
        assert ctx["cap_usd"] == 5.0
        assert ctx["total_spent"] == pytest.approx(6.0)
        assert ctx["call_number"] == 2

    def test_total_property_reflects_all_charges(self):
        g = make_guard(cap=100.0)
        for i in range(10):
            g.charge(0.5, i + 1)
        assert g.total == pytest.approx(5.0)

    def test_zero_cost_charge_does_not_raise(self):
        g = make_guard(cap=1.0)
        for _ in range(100):
            g.charge(0.0, 1)
        assert g.total == pytest.approx(0.0)


class TestBudgetGuardShadow:
    def test_shadow_does_not_raise_on_cap(self):
        g = make_guard(cap=5.0, shadow=True)
        g.charge(4.0, 1)
        g.charge(2.0, 2)          # would have been killed — shadow keeps going
        assert g.total == pytest.approx(6.0)

    def test_shadow_continues_past_cap(self):
        g = make_guard(cap=5.0, shadow=True)
        for i in range(20):
            g.charge(1.0, i + 1)  # 20× $1 — no exception
        assert g.total == pytest.approx(20.0)
