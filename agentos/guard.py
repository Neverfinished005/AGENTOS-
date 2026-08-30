# -*- coding: utf-8 -*-
"""
agentos.guard
-------------
Core guard engine: BudgetGuard + LoopDetector + @agent_guard decorator.

Shadow mode behaviour
---------------------
  shadow=True  (default) → Detects violations, prints warnings, does NOT stop the agent.
               This is the trust-building mode for new pilots.
  shadow=False            → Raises AgentKilled immediately on violation.
               Flip this on only when the customer explicitly opts in.
"""

import json
import time
import functools
from dataclasses import dataclass, field
from typing import Optional

from .exceptions import AgentKilled
from .policy import AgentPolicy, load_policy
from .logger import get_logger, EventLogger
from .alerts import SlackAlerter


# ──────────────────────────────────────────────────────────
#  ANSI colour helpers
# ──────────────────────────────────────────────────────────
RED    = "\033[91m"
YELLOW = "\033[93m"
GREEN  = "\033[92m"
CYAN   = "\033[96m"
BOLD   = "\033[1m"
RESET  = "\033[0m"
DIM    = "\033[2m"
ORANGE = "\033[33m"


# ──────────────────────────────────────────────────────────
#  1. Budget Guard
# ──────────────────────────────────────────────────────────
@dataclass
class BudgetGuard:
    """
    Tracks cumulative dollar spend across tool calls.

    Call .charge(cost_usd, call_number) after every tool invocation.

    Behaviour depends on shadow flag:
      shadow=True  → prints ⚠️  warning at cap, does NOT raise
      shadow=False → raises AgentKilled the moment total >= cap
    """
    cap_usd: float
    shadow: bool = True
    agent_id: str = field(default="unknown", compare=False)
    logger: Optional[EventLogger] = field(default=None, compare=False, repr=False)
    alerter: Optional[SlackAlerter] = field(default=None, compare=False, repr=False)
    _total: float = field(default=0.0, init=False)

    @property
    def total(self) -> float:
        return self._total

    def charge(self, cost_usd: float, call_number: int, tool: str = None) -> None:
        self._total += cost_usd
        bar = self._spend_bar()
        pct = (self._total / self.cap_usd) * 100

        print(
            f"  {DIM}[call {call_number:>3}]{RESET} "
            f"tool cost {YELLOW}${cost_usd:.4f}{RESET}  │  "
            f"total {YELLOW}${self._total:.4f}{RESET}  {bar}  "
            f"{DIM}{pct:.0f}%{RESET}"
        )

        # Log tool_call event
        _log = self.logger or get_logger()
        _log.log(
            self.agent_id, "tool_call",
            tool=tool,
            cost_usd=cost_usd,
            total_usd=self._total,
            call_number=call_number,
        )

        # Warn at 80% budget
        if self._total >= self.cap_usd * 0.80 and self._total < self.cap_usd:
            _log.log(
                self.agent_id, "budget_warning",
                tool=tool,
                cost_usd=cost_usd,
                total_usd=self._total,
                call_number=call_number,
                detail={"cap_usd": self.cap_usd, "pct": round(pct, 1)},
            )
            if self.alerter:
                self.alerter.post(
                    self.agent_id, "budget_warning",
                    tool=tool, total_usd=self._total, call_number=call_number,
                    detail={"cap_usd": self.cap_usd, "pct": round(pct, 1)},
                    shadow=self.shadow,
                )

        if self._total >= self.cap_usd:
            self._trigger_budget_violation(call_number, tool)

    def _trigger_budget_violation(self, call_number: int, tool: str = None) -> None:
        reason = (
            f"BUDGET CAP ${self.cap_usd:.2f} HIT  │  "
            f"total spent ${self._total:.4f}  │  calls so far: {call_number}"
        )
        context = {
            "cap_usd": self.cap_usd,
            "total_spent": self._total,
            "call_number": call_number,
        }
        _log = self.logger or get_logger()

        if self.shadow:
            # Shadow mode: warn loudly but DO NOT stop the agent
            print(
                f"\n  {BOLD}{ORANGE}⚠️  [SHADOW] WOULD HAVE KILLED — {reason}{RESET}\n"
            )
            _log.log(
                self.agent_id, "budget_kill",
                tool=tool,
                cost_usd=None,
                total_usd=self._total,
                call_number=call_number,
                detail={**context, "shadow": True},
            )
            if self.alerter:
                self.alerter.post(
                    self.agent_id, "budget_kill",
                    tool=tool, total_usd=self._total, call_number=call_number,
                    detail=context, shadow=True,
                )
        else:
            # Enforce mode: log then hard kill
            _log.log(
                self.agent_id, "budget_kill",
                tool=tool,
                cost_usd=None,
                total_usd=self._total,
                call_number=call_number,
                detail={**context, "shadow": False},
            )
            if self.alerter:
                self.alerter.post(
                    self.agent_id, "budget_kill",
                    tool=tool, total_usd=self._total, call_number=call_number,
                    detail=context, shadow=False,
                )
            raise AgentKilled(
                reason=reason,
                event_type="budget_kill",
                context=context,
            )

    def _spend_bar(self) -> str:
        filled = min(int((self._total / self.cap_usd) * 20), 20)
        if filled >= 16:
            colour = RED
        elif filled >= 10:
            colour = YELLOW
        else:
            colour = GREEN
        return f"{colour}[{'█' * filled}{'░' * (20 - filled)}]{RESET}"


# ──────────────────────────────────────────────────────────
#  2. Loop Detector
# ──────────────────────────────────────────────────────────
@dataclass
class LoopDetector:
    """
    Tracks consecutive identical tool invocations.

    Call .record(tool_name, args, call_number) before every tool call.

    Behaviour depends on shadow flag:
      shadow=True  → prints ⚠️  streak warning, does NOT raise
      shadow=False → raises AgentKilled when streak >= threshold
    """
    threshold: int = 4
    shadow: bool = True
    agent_id: str = field(default="unknown", compare=False)
    logger: Optional[EventLogger] = field(default=None, compare=False, repr=False)
    alerter: Optional[SlackAlerter] = field(default=None, compare=False, repr=False)
    _streak: int   = field(default=0, init=False)
    _last_key: str = field(default="", init=False)

    def record(self, tool_name: str, args: dict, call_number: int) -> None:
        key = f"{tool_name}::{json.dumps(args, sort_keys=True)}"
        _log = self.logger or get_logger()

        if key == self._last_key:
            self._streak += 1
            streak_display = f"{self._streak}/{self.threshold}"
            print(
                f"  {DIM}[call {call_number:>3}]{RESET} "
                f"{YELLOW}⚠  loop streak {streak_display}{RESET}  "
                f"— tool={CYAN}{tool_name}{RESET}"
            )
            # Log loop_warning on every streak increment
            _log.log(
                self.agent_id, "loop_warning",
                tool=tool_name,
                call_number=call_number,
                detail={"streak": self._streak, "threshold": self.threshold},
            )
            if self._streak >= self.threshold:
                self._trigger_loop_violation(tool_name, call_number)
        else:
            self._streak = 1
            self._last_key = key

    def _trigger_loop_violation(self, tool_name: str, call_number: int) -> None:
        reason = (
            f"LOOP DETECTED  │  "
            f"'{tool_name}' called {self._streak}x in a row with identical args"
        )
        context = {
            "tool_name": tool_name,
            "streak": self._streak,
            "threshold": self.threshold,
            "call_number": call_number,
        }
        _log = self.logger or get_logger()

        if self.shadow:
            print(
                f"\n  {BOLD}{ORANGE}⚠️  [SHADOW] WOULD HAVE KILLED — {reason}{RESET}\n"
            )
            _log.log(
                self.agent_id, "loop_kill",
                tool=tool_name,
                call_number=call_number,
                detail={**context, "shadow": True},
            )
            if self.alerter:
                self.alerter.post(
                    self.agent_id, "loop_kill",
                    tool=tool_name, call_number=call_number,
                    detail=context, shadow=True,
                )
        else:
            _log.log(
                self.agent_id, "loop_kill",
                tool=tool_name,
                call_number=call_number,
                detail={**context, "shadow": False},
            )
            if self.alerter:
                self.alerter.post(
                    self.agent_id, "loop_kill",
                    tool=tool_name, call_number=call_number,
                    detail=context, shadow=False,
                )
            raise AgentKilled(
                reason=reason,
                event_type="loop_kill",
                context=context,
            )


# ──────────────────────────────────────────────────────────
#  3. @agent_guard decorator
# ──────────────────────────────────────────────────────────
def agent_guard(
    budget_usd: float = None,
    loop_threshold: int = None,
    shadow: bool = None,
    policy_name: str = "default",
    policy_file: str = "policy.yaml",
):
    """
    Decorator factory that wraps an agent function with budget + loop guards.

    Parameters
    ----------
    budget_usd : float, optional
        Hard dollar cap. Overrides policy file if provided.
    loop_threshold : int, optional
        Number of identical consecutive calls before triggering.
        Overrides policy file if provided.
    shadow : bool, optional
        True = warn only (default). False = hard kill.
        Overrides policy file if provided.
    policy_name : str
        Which agent block to load from policy.yaml (default: "default").
    policy_file : str
        Path to the YAML policy file.

    Usage
    -----
    # Load entirely from policy.yaml:
    @agent_guard(policy_name="my_agent")
    def my_agent(_budget, _loop): ...

    # Or override specific values inline:
    @agent_guard(budget_usd=10.0, shadow=False)
    def my_agent(_budget, _loop): ...
    """
    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            # Load base policy from YAML, then apply any inline overrides
            policy: AgentPolicy = load_policy(policy_name, policy_file)
            effective_budget    = budget_usd      if budget_usd      is not None else policy.budget_usd
            effective_threshold = loop_threshold  if loop_threshold  is not None else policy.loop_threshold
            effective_shadow    = shadow          if shadow          is not None else policy.shadow

            _logger = get_logger()
            agent_id = fn.__name__
            _alerter = SlackAlerter(webhook_url=policy.slack_webhook_url)

            budget = BudgetGuard(
                cap_usd=effective_budget,
                shadow=effective_shadow,
                agent_id=agent_id,
                logger=_logger,
                alerter=_alerter,
            )
            loop = LoopDetector(
                threshold=effective_threshold,
                shadow=effective_shadow,
                agent_id=agent_id,
                logger=_logger,
                alerter=_alerter,
            )

            kwargs["_budget"] = budget
            kwargs["_loop"]   = loop

            mode_label = f"{ORANGE}SHADOW{RESET}" if effective_shadow else f"{RED}ENFORCE{RESET}"

            print(f"\n{BOLD}{GREEN}━━━  AgentOS Guard ACTIVE  ━━━{RESET}")
            print(f"  agent      : {CYAN}{fn.__name__}{RESET}")
            print(f"  mode       : {BOLD}{mode_label}{RESET}")
            print(f"  budget cap : {BOLD}${effective_budget:.2f}{RESET}")
            print(f"  loop limit : {BOLD}{effective_threshold} identical calls{RESET}")
            print(f"{DIM}{'─' * 55}{RESET}\n")

            start = time.perf_counter()
            try:
                result  = fn(*args, **kwargs)
                elapsed = time.perf_counter() - start
                print(
                    f"\n{GREEN}✓  Agent completed normally  "
                    f"(${budget.total:.4f} spent, {elapsed:.2f}s){RESET}"
                )
                _logger.log(
                    agent_id, "agent_completed",
                    total_usd=budget.total,
                    detail={"elapsed_s": round(elapsed, 3)},
                )
                if _alerter.enabled:
                    _alerter.post(
                        agent_id, "agent_completed",
                        total_usd=budget.total,
                        detail={"elapsed_s": round(elapsed, 3)},
                    )
                return result

            except AgentKilled as exc:
                elapsed = time.perf_counter() - start
                print(f"\n{BOLD}{RED}{'━' * 55}{RESET}")
                print(f"{BOLD}{RED}🛑  AGENT KILLED BY AgentOS{RESET}")
                print(f"{BOLD}{RED}{'━' * 55}{RESET}")
                print(f"   Reason  : {RED}{exc.reason}{RESET}")
                print(f"   Runtime : {elapsed:.2f}s")
                print(f"   Spent   : ${budget.total:.4f}")
                print(f"{BOLD}{RED}{'━' * 55}{RESET}\n")
                _logger.log(
                    agent_id, "agent_killed",
                    total_usd=budget.total,
                    detail={
                        "reason": exc.reason,
                        "event_type": exc.event_type,
                        "elapsed_s": round(elapsed, 3),
                        **exc.context,
                    },
                )
                if _alerter.enabled:
                    _alerter.post(
                        agent_id, "agent_killed",
                        total_usd=budget.total,
                        detail={
                            "reason": exc.reason,
                            "event_type": exc.event_type,
                            "elapsed_s": round(elapsed, 3),
                        },
                        shadow=effective_shadow,
                    )
                # Swallowed cleanly — in production a webhook/alert fires here.
                # Re-raising would crash the caller; guard handles it silently.

        return wrapper
    return decorator
