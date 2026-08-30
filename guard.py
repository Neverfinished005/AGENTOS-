# -*- coding: utf-8 -*-
import os as _os, sys as _sys
_os.environ.setdefault("PYTHONIOENCODING", "utf-8")
if _sys.stdout.encoding and _sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    _sys.stdout.reconfigure(encoding="utf-8", errors="replace")

"""
AgentOS — Core Guard Engine (MVP Demo)
---------------------------------------
Provides:
  1. BudgetGuard  — raises AgentKilled when cumulative cost crosses the cap
  2. LoopDetector — raises AgentKilled when the same tool+args repeat N times in a row
  3. @agent_guard  — decorator that wires both into any agent function

This file is the "money shot" — no external dependencies, pure stdlib.
"""

import time
import json
import functools
from dataclasses import dataclass, field
from typing import Any


# ─────────────────────────────────────────────
#  ANSI colours (works in any modern terminal)
# ─────────────────────────────────────────────
RED    = "\033[91m"
YELLOW = "\033[93m"
GREEN  = "\033[92m"
CYAN   = "\033[96m"
BOLD   = "\033[1m"
RESET  = "\033[0m"
DIM    = "\033[2m"


# ─────────────────────────────────────────────
#  Custom exception — the kill signal
# ─────────────────────────────────────────────
class AgentKilled(Exception):
    """Raised by AgentOS when a guard policy is violated."""
    pass


# ─────────────────────────────────────────────
#  1. Budget Guard
# ─────────────────────────────────────────────
@dataclass
class BudgetGuard:
    """
    Tracks cumulative dollar spend across tool calls.
    Call .charge(cost, call_number) after every LLM / tool invocation.
    Raises AgentKilled the moment the total crosses the cap.
    """
    cap_usd: float
    _total: float = field(default=0.0, init=False)

    @property
    def total(self) -> float:
        return self._total

    def charge(self, cost_usd: float, call_number: int) -> None:
        self._total += cost_usd
        bar = self._spend_bar()
        print(
            f"  {DIM}[call {call_number:>3}]{RESET} "
            f"tool cost {YELLOW}${cost_usd:.4f}{RESET}  │  "
            f"total {YELLOW}${self._total:.4f}{RESET}  {bar}"
        )
        if self._total >= self.cap_usd:
            raise AgentKilled(
                f"BUDGET CAP ${self.cap_usd:.2f} HIT  │  "
                f"total spent ${self._total:.4f}  │  calls so far: {call_number}"
            )

    def _spend_bar(self) -> str:
        filled = min(int((self._total / self.cap_usd) * 20), 20)
        colour = RED if filled >= 16 else YELLOW if filled >= 10 else GREEN
        return f"{colour}[{'█' * filled}{'░' * (20 - filled)}]{RESET}"


# ─────────────────────────────────────────────
#  2. Loop Detector
# ─────────────────────────────────────────────
@dataclass
class LoopDetector:
    """
    Tracks consecutive identical tool invocations.
    Call .record(tool_name, args) before/after every tool call.
    Raises AgentKilled when the same tool+args repeat ≥ threshold times in a row.
    """
    threshold: int = 3
    _streak: int   = field(default=0, init=False)
    _last_key: str = field(default="", init=False)

    def record(self, tool_name: str, args: dict, call_number: int) -> None:
        key = f"{tool_name}::{json.dumps(args, sort_keys=True)}"
        if key == self._last_key:
            self._streak += 1
            print(
                f"  {DIM}[call {call_number:>3}]{RESET} "
                f"{YELLOW}⚠  loop streak {self._streak}/{self.threshold}{RESET}  "
                f"— tool={CYAN}{tool_name}{RESET}"
            )
            if self._streak >= self.threshold:
                raise AgentKilled(
                    f"LOOP DETECTED  │  "
                    f"'{tool_name}' called {self._streak} times in a row with identical args"
                )
        else:
            self._streak = 1
            self._last_key = key


# ─────────────────────────────────────────────
#  3. @agent_guard decorator
# ─────────────────────────────────────────────
def agent_guard(budget_usd: float = 5.0, loop_threshold: int = 4):
    """
    Decorator factory.

    Usage:
        @agent_guard(budget_usd=5.0, loop_threshold=4)
        def my_agent(tool_call_fn, ...):
            ...

    The decorated function receives two extra kwargs injected by the wrapper:
        _budget  : BudgetGuard  — call _budget.charge(cost, n) per LLM step
        _loop    : LoopDetector — call _loop.record(name, args, n) per tool call
    """
    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            budget  = BudgetGuard(cap_usd=budget_usd)
            loop    = LoopDetector(threshold=loop_threshold)
            kwargs["_budget"] = budget
            kwargs["_loop"]   = loop

            print(f"\n{BOLD}{GREEN}━━━  AgentOS Guard ACTIVE  ━━━{RESET}")
            print(f"  budget cap : {BOLD}${budget_usd:.2f}{RESET}")
            print(f"  loop limit : {BOLD}{loop_threshold} identical calls{RESET}")
            print(f"{DIM}{'─' * 55}{RESET}\n")

            start = time.perf_counter()
            try:
                result = fn(*args, **kwargs)
                elapsed = time.perf_counter() - start
                print(
                    f"\n{GREEN}✓  Agent completed normally "
                    f"(${budget.total:.4f} spent, {elapsed:.2f}s){RESET}"
                )
                return result

            except AgentKilled as e:
                elapsed = time.perf_counter() - start
                print(f"\n{BOLD}{RED}{'━' * 55}{RESET}")
                print(f"{BOLD}{RED}🛑  AGENT KILLED BY AgentOS{RESET}")
                print(f"{BOLD}{RED}{'━' * 55}{RESET}")
                print(f"   Reason  : {RED}{e}{RESET}")
                print(f"   Runtime : {elapsed:.2f}s")
                print(f"   Spent   : ${budget.total:.4f}")
                print(f"{BOLD}{RED}{'━' * 55}{RESET}\n")
                # Don't re-raise — guard swallowed it cleanly.
                # In production you'd emit a webhook/alert here.

        return wrapper
    return decorator
