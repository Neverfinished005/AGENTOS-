# -*- coding: utf-8 -*-
"""
agentos
-------
Runtime Governor for AI Agents.

Public surface — everything a user needs is importable from here:

    from agentos import agent_guard, AgentKilled
    from agentos.policy import load_policy, AgentPolicy
"""

from .guard import agent_guard, BudgetGuard, LoopDetector
from .exceptions import AgentKilled
from .policy import load_policy, AgentPolicy
from .logger import EventLogger, get_logger
from .alerts import SlackAlerter, post_alert

# Optional framework integrations (only imported if the framework is installed)
try:
    from .integrations.langchain import AgentOSCallbackHandler
except ImportError:
    pass   # langchain not installed — that's fine

__version__ = "0.4.0"

__all__ = [
    "agent_guard",
    "BudgetGuard",
    "LoopDetector",
    "AgentKilled",
    "load_policy",
    "AgentPolicy",
    "EventLogger",
    "get_logger",
    "SlackAlerter",
    "post_alert",
    "AgentOSCallbackHandler",   # langchain integration (optional)
]
