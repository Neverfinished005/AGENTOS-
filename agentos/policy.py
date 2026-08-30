# -*- coding: utf-8 -*-
"""
agentos.policy
--------------
Loads and validates guard policy from a YAML file.

Policy file structure (policy.yaml):
-------------------------------------
default:
  budget_usd: 5.00
  loop_threshold: 4
  shadow: true           # true = warn only | false = hard kill
  slack_webhook_url: ""  # leave blank to disable

agents:
  my_expensive_agent:
    budget_usd: 25.00
    loop_threshold: 6
    shadow: false        # this specific agent gets hard kills
"""

import os
import yaml
from dataclasses import dataclass, field
from typing import Optional


# ──────────────────────────────────────────────────────────
#  Defaults — used when a field is missing from the YAML
# ──────────────────────────────────────────────────────────
_DEFAULTS = {
    "budget_usd": 5.00,
    "loop_threshold": 4,
    "shadow": True,
    "slack_webhook_url": "",
}


@dataclass
class AgentPolicy:
    """
    Resolved policy for a single agent.

    All fields have sane defaults so the guard never crashes
    even if the YAML file is missing or partially filled.
    """
    budget_usd: float = 5.00
    loop_threshold: int = 4
    shadow: bool = True                      # True = warn only, False = hard kill
    slack_webhook_url: str = ""

    def is_shadow(self) -> bool:
        return self.shadow

    def __repr__(self) -> str:
        mode = "SHADOW" if self.shadow else "ENFORCE"
        return (
            f"AgentPolicy(mode={mode}, budget=${self.budget_usd:.2f}, "
            f"loop={self.loop_threshold}x, slack={'yes' if self.slack_webhook_url else 'no'})"
        )


def load_policy(agent_name: str = "default", policy_file: str = "policy.yaml") -> AgentPolicy:
    """
    Load and resolve a policy for the given agent name.

    Resolution order (most specific wins):
      1. agents.<agent_name> block in policy.yaml
      2. default block in policy.yaml
      3. Hard-coded _DEFAULTS above

    Parameters
    ----------
    agent_name : str
        Name of the agent. Looks for a matching key under `agents:` in YAML.
    policy_file : str
        Path to the YAML policy file. Searched relative to cwd, then
        relative to the agentos package directory.

    Returns
    -------
    AgentPolicy
        Resolved policy with all fields populated.
    """
    raw = _load_yaml(policy_file)

    # Start from hard-coded defaults
    resolved = dict(_DEFAULTS)

    # Layer in the `default:` block
    default_block = raw.get("default", {}) or {}
    resolved.update({k: v for k, v in default_block.items() if k in _DEFAULTS})

    # Layer in the agent-specific block (most specific wins)
    agents_block = raw.get("agents", {}) or {}
    agent_block = agents_block.get(agent_name, {}) or {}
    resolved.update({k: v for k, v in agent_block.items() if k in _DEFAULTS})

    return AgentPolicy(
        budget_usd=float(resolved["budget_usd"]),
        loop_threshold=int(resolved["loop_threshold"]),
        shadow=bool(resolved["shadow"]),
        slack_webhook_url=str(resolved["slack_webhook_url"]),
    )


# ──────────────────────────────────────────────────────────
#  Internal helpers
# ──────────────────────────────────────────────────────────

def _load_yaml(policy_file: str) -> dict:
    """Try multiple locations for the policy file; return empty dict on failure."""
    search_paths = [
        policy_file,                                              # as-given (cwd relative)
        os.path.join(os.path.dirname(__file__), "..", policy_file),  # one level up (project root)
    ]
    for path in search_paths:
        path = os.path.normpath(path)
        if os.path.isfile(path):
            with open(path, "r", encoding="utf-8") as fh:
                return yaml.safe_load(fh) or {}

    # File not found — silently use defaults (don't crash a production agent)
    return {}
