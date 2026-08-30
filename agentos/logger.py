# -*- coding: utf-8 -*-
"""
agentos.logger
--------------
Event Logger for AgentOS guard events.

Writes every tool call, cost charge, warning, and kill event to a
SQLite database.  The schema is intentionally Postgres-compatible
so the only change for production is swapping the connection string.

Schema
------
Table: events
  id          INTEGER  PRIMARY KEY AUTOINCREMENT
  agent_id    TEXT     NOT NULL   — agent function name
  event_type  TEXT     NOT NULL   — see EVENT_TYPES below
  tool        TEXT               — tool name (null for lifecycle events)
  cost_usd    REAL               — marginal cost of this call (null if N/A)
  total_usd   REAL               — cumulative cost at time of event
  call_number INTEGER            — which call in the agent's run
  detail      TEXT               — JSON blob with extra context
  ts          TEXT     NOT NULL   — ISO-8601 UTC timestamp

EVENT_TYPES
-----------
  tool_call        — every individual tool invocation (always logged)
  budget_warning   — spend crossed 80 % of cap (shadow=True)
  budget_kill      — spend >= cap (shadow=False → AgentKilled raised)
  loop_warning     — streak >= threshold (shadow=True)
  loop_kill        — streak >= threshold (shadow=False → AgentKilled raised)
  agent_completed  — agent function returned normally
  agent_killed     — AgentKilled was caught by the decorator
"""

import json
import os
import sqlite3
import sys
from datetime import datetime, timezone
from typing import Optional


# Ensure stdout can handle any character on Windows terminals
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


# ──────────────────────────────────────────────────────────
#  Constants
# ──────────────────────────────────────────────────────────
DEFAULT_DB_PATH = "agentos.db"

EVENT_TYPES = frozenset(
    [
        "tool_call",
        "budget_warning",
        "budget_kill",
        "loop_warning",
        "loop_kill",
        "agent_completed",
        "agent_killed",
    ]
)

_CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id    TEXT    NOT NULL,
    event_type  TEXT    NOT NULL,
    tool        TEXT,
    cost_usd    REAL,
    total_usd   REAL,
    call_number INTEGER,
    detail      TEXT,
    ts          TEXT    NOT NULL
);
"""

_INSERT_SQL = """
INSERT INTO events
    (agent_id, event_type, tool, cost_usd, total_usd, call_number, detail, ts)
VALUES
    (?, ?, ?, ?, ?, ?, ?, ?);
"""

_TAIL_SQL = """
SELECT id, agent_id, event_type, tool, cost_usd, total_usd, call_number, detail, ts
FROM   events
ORDER  BY id DESC
LIMIT  ?;
"""

_AGENT_HISTORY_SQL = """
SELECT id, agent_id, event_type, tool, cost_usd, total_usd, call_number, detail, ts
FROM   events
WHERE  agent_id = ?
ORDER  BY id ASC;
"""


# ──────────────────────────────────────────────────────────
#  EventLogger
# ──────────────────────────────────────────────────────────
class EventLogger:
    """
    Thread-safe SQLite event logger for AgentOS guard events.

    Usage
    -----
    logger = EventLogger()                    # uses default agentos.db
    logger = EventLogger("my_custom.db")      # custom path

    # Log manually:
    logger.log("my_agent", "tool_call", tool="search_web", cost_usd=0.003, total_usd=0.42, call_number=5)

    # Tail the last N events (prints to terminal):
    logger.tail(10)

    # Retrieve events for one agent (returns list of dicts):
    rows = logger.history("my_agent")
    """

    def __init__(self, db_path: str = DEFAULT_DB_PATH):
        self.db_path = db_path
        self._init_db()

    # ── Public API ────────────────────────────────────────

    def log(
        self,
        agent_id: str,
        event_type: str,
        *,
        tool: Optional[str] = None,
        cost_usd: Optional[float] = None,
        total_usd: Optional[float] = None,
        call_number: Optional[int] = None,
        detail: Optional[dict] = None,
    ) -> int:
        """
        Write one event row to the database.

        Returns the rowid of the inserted row.
        """
        if event_type not in EVENT_TYPES:
            raise ValueError(
                f"Unknown event_type={event_type!r}. "
                f"Valid types: {sorted(EVENT_TYPES)}"
            )

        ts = datetime.now(timezone.utc).isoformat()
        detail_json = json.dumps(detail) if detail else None

        with self._connect() as conn:
            cur = conn.execute(
                _INSERT_SQL,
                (
                    agent_id,
                    event_type,
                    tool,
                    cost_usd,
                    total_usd,
                    call_number,
                    detail_json,
                    ts,
                ),
            )
            return cur.lastrowid

    def tail(self, n: int = 10) -> None:
        """
        Print the last *n* events to stdout in a readable table.
        """
        rows = self._fetch_tail(n)
        if not rows:
            print("  (no events logged yet)")
            return

        sep = "-" * 90
        # Header
        print(f"\n{sep}")
        print(
            f"  {'ID':>4}  {'AGENT':<22} {'EVENT':<18} {'TOOL':<22} "
            f"{'COST':>8}  {'TOTAL':>8}  TIMESTAMP"
        )
        print(sep)

        for row in reversed(rows):          # show oldest-first for readability
            (
                rid, agent_id, event_type, tool, cost_usd,
                total_usd, call_number, detail, ts
            ) = row

            cost_str  = f"${cost_usd:.4f}"  if cost_usd  is not None else "-"
            total_str = f"${total_usd:.4f}" if total_usd is not None else "-"
            tool_str  = (tool or "-")[:22]
            ts_short  = ts[:19].replace("T", " ")          # "YYYY-MM-DD HH:MM:SS"

            print(
                f"  {rid:>4}  {agent_id:<22} {event_type:<18} {tool_str:<22} "
                f"{cost_str:>8}  {total_str:>8}  {ts_short}"
            )

        print(f"{sep}\n")

    def history(self, agent_id: str) -> list:
        """
        Return all events for *agent_id* as a list of dicts, oldest first.
        """
        with self._connect() as conn:
            cur = conn.execute(_AGENT_HISTORY_SQL, (agent_id,))
            cols = [d[0] for d in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]

    def clear(self) -> int:
        """
        Delete all rows from the events table.
        Returns the number of rows deleted.
        """
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM events;")
            return cur.rowcount

    # ── Internal helpers ──────────────────────────────────

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(_CREATE_TABLE_SQL)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.execute("PRAGMA journal_mode=WAL;")   # safe for concurrent reads
        return conn

    def _fetch_tail(self, n: int) -> list:
        with self._connect() as conn:
            cur = conn.execute(_TAIL_SQL, (n,))
            return cur.fetchall()


# ──────────────────────────────────────────────────────────
#  Module-level singleton  (optional convenience)
# ──────────────────────────────────────────────────────────
_default_logger: Optional[EventLogger] = None


def get_logger(db_path: str = DEFAULT_DB_PATH) -> EventLogger:
    """
    Return the module-level singleton EventLogger, creating it on first call.

    This is the recommended way to access the logger inside guard.py so
    every guard shares the same DB connection without callers needing to
    pass a logger object around.
    """
    global _default_logger
    if _default_logger is None or _default_logger.db_path != db_path:
        _default_logger = EventLogger(db_path)
    return _default_logger
