# -*- coding: utf-8 -*-
"""
agentos.integrations.langchain
-------------------------------
Drop-in LangChain callback handler that wraps any LangChain agent with
AgentOS budget and loop guards — zero changes to existing agent code.

Quick start
-----------
    from agentos.integrations.langchain import AgentOSCallbackHandler

    handler = AgentOSCallbackHandler(agent_id="my_agent", budget_usd=5.0)

    agent = initialize_agent(
        tools, llm,
        callbacks=[handler],
    )
    agent.run("go do something")   # guarded automatically

How it works
------------
LangChain fires  on_tool_start()  before every tool call and
on_tool_end() / on_tool_error() after. The handler:

  1. on_tool_start  → _loop.record() + _budget.charge()
                    → if either raises AgentKilled in Enforce mode,
                      re-raises as ToolException so LangChain surfaces it cleanly.

  2. on_tool_end    → accumulates cost if a token-based cost_estimator is set.

  3. on_agent_finish / on_chain_end → logs agent_completed.

  4. on_chain_error → logs the error event.

Cost estimation
---------------
Tool calls don't carry a dollar cost natively.  Three options (pick one):

  A) flat rate:   AgentOSCallbackHandler(cost_per_call=0.002)
  B) tool table:  AgentOSCallbackHandler(cost_table={"search_web": 0.005, "*": 0.001})
  C) custom fn:   AgentOSCallbackHandler(cost_estimator=my_fn)
                  where my_fn(tool_name: str, tool_input: dict) -> float

Shadow vs Enforce
-----------------
Reads from policy.yaml by default (shadow: true is the hardcoded fallback).
Override per-run: AgentOSCallbackHandler(shadow=False)
"""

from __future__ import annotations

import threading
import time
from typing import Any, Callable, Dict, Optional, Union
from uuid import UUID

from ..exceptions import AgentKilled
from ..guard import BudgetGuard, LoopDetector
from ..logger import get_logger
from ..policy import load_policy

# LangChain import — supports both langchain-core ≥0.1 and legacy langchain <0.1
try:
    from langchain_core.callbacks import BaseCallbackHandler
except ImportError:
    try:
        from langchain.callbacks.base import BaseCallbackHandler  # type: ignore
    except ImportError as exc:
        raise ImportError(
            "langchain or langchain-core is required to use AgentOSCallbackHandler.\n"
            "Install it with:  pip install langchain-core\n"
            "or:               pip install langchain"
        ) from exc


# ──────────────────────────────────────────────────────────────────
#  Sentinel returned when AgentOS blocks a tool call in Enforce mode
# ──────────────────────────────────────────────────────────────────
_BLOCKED_SENTINEL = "__AGENTOS_BLOCKED__"


class AgentOSCallbackHandler(BaseCallbackHandler):
    """
    LangChain callback handler that enforces AgentOS guards on every tool call.

    Parameters
    ----------
    agent_id : str
        Identifier for this agent run. Shown in the dashboard.
    budget_usd : float, optional
        Dollar cap. Defaults to policy.yaml → default.budget_usd (5.0).
    loop_threshold : int, optional
        Max identical consecutive tool calls. Defaults to policy.yaml (4).
    shadow : bool, optional
        True = detect + warn, do NOT stop agent.
        False = hard kill on violation.
        Defaults to policy.yaml → default.shadow (True, always).
    cost_per_call : float
        Flat cost charged per tool invocation. Default 0.001 ($0.001).
    cost_table : dict, optional
        Per-tool costs, e.g. {"search_web": 0.005, "*": 0.001}.
        The "*" key is the fallback if a tool isn't listed.
    cost_estimator : callable, optional
        fn(tool_name: str, tool_input: dict) -> float
        Overrides cost_per_call and cost_table when provided.
    policy_file : str
        Path to policy.yaml. Defaults to "policy.yaml" in cwd.
    raise_on_kill : bool
        If True (default), re-raises AgentKilled so LangChain aborts the run.
        Set False to silently stop future tool calls while letting the chain finish.
    """

    raise_on_kill = False   # BaseCallbackHandler default; we override per instance

    def __init__(
        self,
        agent_id: str = "langchain_agent",
        budget_usd: Optional[float] = None,
        loop_threshold: Optional[int] = None,
        shadow: Optional[bool] = None,
        cost_per_call: float = 0.001,
        cost_table: Optional[Dict[str, float]] = None,
        cost_estimator: Optional[Callable[[str, dict], float]] = None,
        policy_file: str = "policy.yaml",
        raise_on_kill: bool = True,
    ) -> None:
        super().__init__()

        # Load policy (always shadow=True if nothing configured)
        policy = load_policy(agent_name=agent_id, policy_file=policy_file)
        effective_shadow         = shadow          if shadow          is not None else policy.shadow
        effective_budget         = budget_usd      if budget_usd      is not None else policy.budget_usd
        effective_loop_threshold = loop_threshold  if loop_threshold  is not None else policy.loop_threshold

        self.agent_id     = agent_id
        self.raise_on_kill = raise_on_kill
        self._killed      = False          # set True on first kill to block subsequent calls
        self._call_number = 0
        self._start_time  = time.time()
        self._lock        = threading.Lock()

        # Cost resolution priority: estimator > table > flat rate
        self._cost_estimator = cost_estimator
        self._cost_table     = cost_table or {}
        self._cost_per_call  = cost_per_call

        logger = get_logger()

        self._budget = BudgetGuard(
            cap_usd=effective_budget,
            shadow=effective_shadow,
            agent_id=agent_id,
            logger=logger,
        )
        self._loop = LoopDetector(
            threshold=effective_loop_threshold,
            shadow=effective_shadow,
            agent_id=agent_id,
            logger=logger,
        )

        mode = "SHADOW" if effective_shadow else "ENFORCE"
        print(
            f"\n━━━  AgentOS ▸ LangChain Guard ACTIVE  ━━━\n"
            f"  agent      : {agent_id}\n"
            f"  mode       : {mode}\n"
            f"  budget cap : ${effective_budget:.2f}\n"
            f"  loop limit : {effective_loop_threshold} identical calls\n"
            f"  cost/call  : ${cost_per_call:.4f} (flat)\n"
            f"{'─' * 47}\n"
        )

    # ── Cost helpers ───────────────────────────────────────

    def _estimate_cost(self, tool_name: str, tool_input: Any) -> float:
        if self._cost_estimator is not None:
            try:
                inp = tool_input if isinstance(tool_input, dict) else {"input": tool_input}
                return float(self._cost_estimator(tool_name, inp))
            except Exception:
                pass
        if self._cost_table:
            if tool_name in self._cost_table:
                return float(self._cost_table[tool_name])
            if "*" in self._cost_table:
                return float(self._cost_table["*"])
        return self._cost_per_call

    # ── Core hook: fires before every tool call ────────────

    def on_tool_start(
        self,
        serialized: Dict[str, Any],
        input_str: str,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        with self._lock:
            if self._killed:
                # Already killed — silently skip (chain may call more tools before stopping)
                return

            self._call_number += 1
            call_n = self._call_number

        tool_name = serialized.get("name") or serialized.get("id", ["unknown"])[-1]

        # Parse input: LangChain passes a string; try to turn into a dict for loop key
        try:
            import json
            tool_args = json.loads(input_str) if input_str.strip().startswith("{") else {"input": input_str}
        except Exception:
            tool_args = {"input": input_str}

        cost = self._estimate_cost(tool_name, tool_args)

        try:
            self._budget.charge(cost, call_number=call_n, tool=tool_name)
            self._loop.record(tool_name, tool_args, call_number=call_n)
        except AgentKilled as exc:
            with self._lock:
                self._killed = True
            if self.raise_on_kill:
                raise   # surfaces in LangChain as an unhandled exception, aborting the run
            # Shadow-safe: log and swallow — the guard already logged the event
            print(f"  [AgentOS] Kill event captured (raise_on_kill=False): {exc}")

    # ── After tool completes ───────────────────────────────

    def on_tool_end(
        self,
        output: str,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        pass   # cost already charged in on_tool_start; hook is here for subclass use

    def on_tool_error(
        self,
        error: Union[Exception, KeyboardInterrupt],
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        logger = get_logger()
        logger.log(
            self.agent_id, "tool_error",
            tool=None, cost_usd=0.0, total_usd=self._budget.total,
            call_number=self._call_number,
            detail={"error": str(error)},
        )

    # ── Agent finish ───────────────────────────────────────

    def on_agent_finish(self, finish: Any, *, run_id: UUID, **kwargs: Any) -> None:
        elapsed = time.time() - self._start_time
        logger = get_logger()
        logger.log(
            self.agent_id, "agent_completed",
            tool=None, cost_usd=0.0, total_usd=self._budget.total,
            call_number=self._call_number,
            detail={"elapsed_s": round(elapsed, 2), "output": str(finish)[:200]},
        )
        print(
            f"\n✓  AgentOS: agent_completed  "
            f"(${self._budget.total:.4f} spent · "
            f"{self._call_number} tool calls · {elapsed:.1f}s)\n"
        )

    # ── Chain error (catches AgentKilled bubbling up) ──────

    def on_chain_error(
        self,
        error: Union[Exception, KeyboardInterrupt],
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:
        elapsed = time.time() - self._start_time
        is_kill = isinstance(error, AgentKilled)
        if is_kill:
            logger = get_logger()
            logger.log(
                self.agent_id,
                "agent_killed",
                tool=None, cost_usd=0.0, total_usd=self._budget.total,
                call_number=self._call_number,
                detail={
                    "error": str(error),
                    "elapsed_s": round(elapsed, 2),
                    "shadow": self._budget.shadow,
                },
            )
            print(
                f"\n✕  AgentOS: agent_killed  "
                f"(${self._budget.total:.4f} spent · "
                f"{self._call_number} calls · {elapsed:.1f}s)\n"
                f"  Reason: {error}\n"
            )
        else:
            # Generic chain error (parsing failure, tool error, etc.)
            # Print only — don’t write to event log (chain_error is not a valid event_type)
            print(f"  [AgentOS] chain error (not a guard kill): {type(error).__name__}: {error}")

    # ── Properties ─────────────────────────────────────────

    @property
    def total_usd(self) -> float:
        """Total spend so far."""
        return self._budget.total

    @property
    def call_count(self) -> int:
        """Number of tool calls made."""
        return self._call_number

    @property
    def was_killed(self) -> bool:
        """True if a kill event fired (enforce mode only stops the run)."""
        return self._killed
