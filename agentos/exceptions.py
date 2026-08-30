# -*- coding: utf-8 -*-
"""
agentos.exceptions
------------------
All custom exceptions raised by the AgentOS guard system.
"""


class AgentKilled(Exception):
    """
    Raised by AgentOS when a guard policy is violated and shadow mode is OFF.

    Attributes
    ----------
    reason : str
        Human-readable explanation of why the agent was killed.
    event_type : str
        Machine-readable event type: 'budget_kill' | 'loop_kill'
    context : dict
        Extra data (total_spent, streak, call_number, etc.)
    """

    def __init__(self, reason: str, event_type: str = "kill", context: dict = None):
        super().__init__(reason)
        self.reason = reason
        self.event_type = event_type
        self.context = context or {}

    def __str__(self) -> str:
        return self.reason
