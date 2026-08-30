# -*- coding: utf-8 -*-
"""
tests/test_api.py
-----------------
FastAPI endpoint tests using httpx TestClient (no live server needed).
"""
import os, sys
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient
from agentos.policy import AgentPolicy


# ── Fixtures ───────────────────────────────────────────────

def _make_client(tmp_path, monkeypatch, shadow: bool = False):
    """
    Returns a fresh TestClient wired to an isolated temp DB.
    Patches the server's _logger and _agent_states without touching
    the real load_policy call chain.
    """
    import server.main as m

    # Patch DB
    from agentos.logger import EventLogger
    tmp_db = str(tmp_path / "test.db")
    new_logger = EventLogger(tmp_db)
    monkeypatch.setattr(m, "_logger", new_logger)

    # Clear states
    m._agent_states.clear()

    # Patch _get_state to always use tmp policy
    policy = AgentPolicy(budget_usd=5.0, loop_threshold=4, shadow=shadow)

    def fake_get_state(agent_id: str):
        if agent_id not in m._agent_states:
            m._agent_states[agent_id] = m.AgentState(
                policy=policy, agent_id=agent_id
            )
        return m._agent_states[agent_id]

    monkeypatch.setattr(m, "_get_state", fake_get_state)

    from server.main import app
    return TestClient(app)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    return _make_client(tmp_path, monkeypatch, shadow=False)


@pytest.fixture()
def shadow_client(tmp_path, monkeypatch):
    return _make_client(tmp_path, monkeypatch, shadow=True)


# ── Health ─────────────────────────────────────────────────

def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


# ── /intercept budget ──────────────────────────────────────

def test_first_call_allowed(client):
    r = client.post("/intercept", json={
        "agent_id": "test_agent", "tool": "search_web",
        "args": {}, "cost_usd": 0.50,
    })
    assert r.status_code == 200
    assert r.json()["allow"] is True


def test_budget_kill_at_cap(client):
    # Use unique args each call so loop detector is never triggered
    for i in range(11):
        client.post("/intercept", json={
            "agent_id": "budget_test", "tool": "analyze_doc",
            "args": {"id": str(i)}, "cost_usd": 0.42,
        })
    # 12th call → total $5.04 → deny
    r = client.post("/intercept", json={
        "agent_id": "budget_test", "tool": "analyze_doc",
        "args": {"id": "12"}, "cost_usd": 0.42,
    })
    body = r.json()
    assert body["allow"] is False
    assert "BUDGET CAP" in body["reason"]


def test_budget_accumulates_correctly(client):
    resp = None
    for i in range(3):
        resp = client.post("/intercept", json={
            "agent_id": "acc_test", "tool": "t",
            "args": {}, "cost_usd": 1.0,
        })
    # 3 × $1.0 = $3.0 (under $5 cap) → still allowed
    assert resp.json()["allow"] is True
    assert resp.json()["total_usd"] == pytest.approx(3.0)


# ── /intercept loop ────────────────────────────────────────

def test_loop_kill_at_threshold(client):
    payload = {"agent_id": "loop_test", "tool": "search_web",
               "args": {"q": "same query"}, "cost_usd": 0.003}
    for _ in range(3):
        client.post("/intercept", json=payload)
    # 4th call → loop kill
    r = client.post("/intercept", json=payload)
    body = r.json()
    assert body["allow"] is False
    assert "LOOP DETECTED" in body["reason"]


def test_different_args_resets_loop(client):
    base = {"agent_id": "loop_reset", "tool": "t", "cost_usd": 0.001}
    for _ in range(3):
        client.post("/intercept", json={**base, "args": {"q": "same"}})
    # Different args → streak resets → allowed
    r = client.post("/intercept", json={**base, "args": {"q": "different"}})
    assert r.json()["allow"] is True


# ── Shadow mode ────────────────────────────────────────────

def test_shadow_allows_over_budget(shadow_client):
    payload = {"agent_id": "shadow_agent", "tool": "t",
               "args": {}, "cost_usd": 2.0}
    # 3 calls × $2.0 = $6.0 (over $5 cap) — shadow → still allowed
    for _ in range(3):
        r = shadow_client.post("/intercept", json=payload)
    assert r.json()["allow"] is True


def test_shadow_loop_allows(shadow_client):
    payload = {"agent_id": "shadow_loop", "tool": "search_web",
               "args": {"q": "same"}, "cost_usd": 0.001}
    # 5 calls past threshold — shadow keeps allowing
    for _ in range(5):
        r = shadow_client.post("/intercept", json=payload)
    assert r.json()["allow"] is True


# ── /reset ─────────────────────────────────────────────────

def test_reset_clears_state(client):
    payload = {"agent_id": "reset_test", "tool": "t", "args": {}, "cost_usd": 2.5}
    client.post("/intercept", json=payload)   # $2.5
    client.post("/intercept", json=payload)   # $5.0 → next kills

    r = client.post("/reset/reset_test")
    assert r.json()["reset"] is True

    # After reset, first call is allowed again
    r = client.post("/intercept", json=payload)
    assert r.json()["allow"] is True
    assert r.json()["total_usd"] == pytest.approx(2.5)


# ── /events ────────────────────────────────────────────────

def test_events_endpoint_returns_list(client):
    client.post("/intercept", json={
        "agent_id": "ev_test", "tool": "t", "args": {}, "cost_usd": 0.1,
    })
    r = client.get("/events?limit=10")
    assert r.status_code == 200
    body = r.json()
    assert "events" in body
    assert body["count"] >= 1


def test_agent_events_endpoint(client):
    client.post("/intercept", json={
        "agent_id": "specific_agent", "tool": "t", "args": {}, "cost_usd": 0.1,
    })
    r = client.get("/events/specific_agent")
    assert r.status_code == 200
    body = r.json()
    assert body["agent_id"] == "specific_agent"
    assert body["count"] >= 1
    assert all(e["agent_id"] == "specific_agent" for e in body["events"])
