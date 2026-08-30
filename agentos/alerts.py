# -*- coding: utf-8 -*-
"""
agentos.alerts
--------------
Slack alerter for AgentOS guard events.

Fires an incoming-webhook POST when a guard event crosses a threshold.

Events that trigger alerts
--------------------------
  budget_warning  — spend crossed 80% of cap
  budget_kill     — spend >= cap (shadow or enforce)
  loop_warning    — loop streak started (first warning)
  loop_kill       — loop threshold hit (shadow or enforce)
  agent_killed    — agent was terminated by the guard

Configuration
-------------
Set  slack_webhook_url  in policy.yaml (per-agent or in default block):

    default:
      slack_webhook_url: "https://hooks.slack.com/services/T.../B.../..."

If the URL is empty or missing → silently skip. Never crash.

Usage
-----
    from agentos.alerts import SlackAlerter
    alerter = SlackAlerter(webhook_url="https://hooks.slack.com/...")
    alerter.post(
        agent_id   = "my_agent",
        event_type = "budget_warning",
        detail     = {"pct": 82.0, "cap_usd": 5.0, "total_usd": 4.1},
    )
"""

import json
import urllib.error
import urllib.request
from datetime import datetime, timezone
from typing import Optional


# ──────────────────────────────────────────────────────────
#  Emoji + colour map per event type
# ──────────────────────────────────────────────────────────
_EVENT_META = {
    "budget_warning": {"emoji": ":warning:",  "color": "#FFA500", "label": "Budget Warning"},
    "budget_kill":    {"emoji": ":money_with_wings:", "color": "#FF4444", "label": "Budget Cap Hit"},
    "loop_warning":   {"emoji": ":repeat:",   "color": "#FFA500", "label": "Loop Warning"},
    "loop_kill":      {"emoji": ":loop:",     "color": "#FF4444", "label": "Loop Kill"},
    "agent_killed":   {"emoji": ":octagonal_sign:", "color": "#CC0000", "label": "Agent Killed"},
    "agent_completed":{"emoji": ":white_check_mark:", "color": "#36A64F", "label": "Agent Completed"},
}

_DEFAULT_META = {"emoji": ":bell:", "color": "#888888", "label": "AgentOS Event"}


# ──────────────────────────────────────────────────────────
#  SlackAlerter
# ──────────────────────────────────────────────────────────
class SlackAlerter:
    """
    Sends Slack Block Kit messages via an incoming webhook URL.

    Parameters
    ----------
    webhook_url : str
        Slack incoming webhook URL.  If empty or None, all calls are no-ops.
    timeout_s : float
        HTTP request timeout in seconds (default 5).
    """

    def __init__(self, webhook_url: str = "", timeout_s: float = 5.0):
        self.webhook_url = (webhook_url or "").strip()
        self.timeout_s = timeout_s
        self._enabled = bool(self.webhook_url)

    @property
    def enabled(self) -> bool:
        return self._enabled

    def post(
        self,
        agent_id: str,
        event_type: str,
        *,
        tool: Optional[str] = None,
        total_usd: Optional[float] = None,
        call_number: Optional[int] = None,
        detail: Optional[dict] = None,
        shadow: bool = False,
    ) -> bool:
        """
        Send a Slack alert for a guard event.

        Returns True if the message was sent, False if skipped or failed.
        Never raises — all errors are swallowed silently.
        """
        if not self._enabled:
            return False

        try:
            payload = self._build_payload(
                agent_id=agent_id,
                event_type=event_type,
                tool=tool,
                total_usd=total_usd,
                call_number=call_number,
                detail=detail or {},
                shadow=shadow,
            )
            self._send(payload)
            return True
        except Exception:
            # Never crash the agent over a Slack alert failure
            return False

    # ── Internal ──────────────────────────────────────────

    def _build_payload(
        self,
        agent_id: str,
        event_type: str,
        tool: Optional[str],
        total_usd: Optional[float],
        call_number: Optional[int],
        detail: dict,
        shadow: bool,
    ) -> dict:
        meta = _EVENT_META.get(event_type, _DEFAULT_META)
        ts   = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        mode = "SHADOW" if shadow else "ENFORCE"

        # Header text
        header = f"{meta['emoji']}  *AgentOS — {meta['label']}*"

        # Body fields
        fields = [
            {"type": "mrkdwn", "text": f"*Agent*\n`{agent_id}`"},
            {"type": "mrkdwn", "text": f"*Mode*\n`{mode}`"},
        ]
        if tool:
            fields.append({"type": "mrkdwn", "text": f"*Tool*\n`{tool}`"})
        if total_usd is not None:
            fields.append({"type": "mrkdwn", "text": f"*Total Spent*\n`${total_usd:.4f}`"})
        if call_number is not None:
            fields.append({"type": "mrkdwn", "text": f"*Call #*\n`{call_number}`"})

        # Extra context from detail dict
        extra_lines = []
        for k, v in detail.items():
            if k not in ("shadow",):
                extra_lines.append(f"• *{k}*: `{v}`")

        blocks = [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": f"AgentOS — {meta['label']}", "emoji": True},
            },
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": header},
            },
            {
                "type": "section",
                "fields": fields,
            },
        ]

        if extra_lines:
            blocks.append({
                "type": "section",
                "text": {"type": "mrkdwn", "text": "\n".join(extra_lines)},
            })

        blocks.append({
            "type": "context",
            "elements": [{"type": "mrkdwn", "text": f"_AgentOS Guard  •  {ts}_"}],
        })

        # Fallback attachment for older Slack clients
        attachments = [{
            "color": meta["color"],
            "fallback": f"[AgentOS] {event_type} for agent '{agent_id}'"
                        + (f" — spent ${total_usd:.4f}" if total_usd is not None else ""),
            "blocks": blocks,
        }]

        return {"attachments": attachments}

    def _send(self, payload: dict) -> None:
        data = json.dumps(payload).encode("utf-8")
        req  = urllib.request.Request(
            self.webhook_url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
            body = resp.read()
            if body != b"ok":
                raise RuntimeError(f"Slack returned non-ok: {body!r}")


# ──────────────────────────────────────────────────────────
#  Module-level helper
# ──────────────────────────────────────────────────────────
def post_alert(
    agent_id: str,
    event_type: str,
    webhook_url: str = "",
    **kwargs,
) -> bool:
    """
    One-shot convenience function — creates a SlackAlerter and posts.

    Returns True if sent, False if skipped/failed.
    """
    return SlackAlerter(webhook_url=webhook_url).post(
        agent_id=agent_id,
        event_type=event_type,
        **kwargs,
    )
