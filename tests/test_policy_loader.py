# -*- coding: utf-8 -*-
"""
tests/test_policy_loader.py
---------------------------
Unit tests for the YAML policy loader.
"""
import pytest
from agentos.policy import load_policy, AgentPolicy


# ── From tmp YAML files ────────────────────────────────────

def test_loads_defaults_when_file_missing():
    p = load_policy("anything", policy_file="nonexistent_file.yaml")
    assert p.budget_usd     == 5.00
    assert p.loop_threshold == 4
    assert p.shadow         is True
    assert p.slack_webhook_url == ""


def test_loads_default_block(tmp_path):
    f = tmp_path / "policy.yaml"
    f.write_text("default:\n  budget_usd: 20.0\n  loop_threshold: 6\n  shadow: false\n")
    p = load_policy("default", str(f))
    assert p.budget_usd     == pytest.approx(20.0)
    assert p.loop_threshold == 6
    assert p.shadow         is False


def test_agent_block_overrides_default(tmp_path):
    f = tmp_path / "policy.yaml"
    f.write_text(
        "default:\n  budget_usd: 5.0\n  loop_threshold: 4\n  shadow: true\n"
        "agents:\n  my_agent:\n    budget_usd: 25.0\n    shadow: false\n"
    )
    p = load_policy("my_agent", str(f))
    assert p.budget_usd     == pytest.approx(25.0)
    assert p.loop_threshold == 4           # inherited from default
    assert p.shadow         is False       # overridden


def test_missing_agent_falls_back_to_default(tmp_path):
    f = tmp_path / "policy.yaml"
    f.write_text("default:\n  budget_usd: 10.0\n  loop_threshold: 8\n  shadow: true\n")
    p = load_policy("nonexistent_agent", str(f))
    assert p.budget_usd     == pytest.approx(10.0)
    assert p.loop_threshold == 8


def test_partial_agent_block_inherits_rest(tmp_path):
    f = tmp_path / "policy.yaml"
    f.write_text(
        "default:\n  budget_usd: 5.0\n  loop_threshold: 4\n  shadow: true\n"
        "agents:\n  partial:\n    loop_threshold: 10\n"
    )
    p = load_policy("partial", str(f))
    assert p.budget_usd     == pytest.approx(5.0)   # from default
    assert p.loop_threshold == 10                    # from agent block
    assert p.shadow         is True                  # from default


def test_slack_webhook_url_loaded(tmp_path):
    f = tmp_path / "policy.yaml"
    f.write_text(
        "default:\n  budget_usd: 5.0\n  loop_threshold: 4\n  shadow: true\n"
        "  slack_webhook_url: \"https://hooks.slack.com/test\"\n"
    )
    p = load_policy("default", str(f))
    assert p.slack_webhook_url == "https://hooks.slack.com/test"


def test_agent_policy_repr():
    p = AgentPolicy(budget_usd=10.0, loop_threshold=5, shadow=True)
    r = repr(p)
    assert "SHADOW" in r
    assert "10.00" in r
    assert "5x" in r


def test_hardcoded_defaults_never_crash():
    """load_policy falls back to hard-coded defaults if the file is missing."""
    # Missing file -> defaults, no crash
    p = load_policy("x", "/nonexistent/path/policy.yaml")
    assert isinstance(p, AgentPolicy)
    assert p.budget_usd == 5.0
    assert p.loop_threshold == 4
