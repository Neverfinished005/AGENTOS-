"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";

// ── Types ──────────────────────────────────────────────────
interface AgentEvent {
  id: number;
  agent_id: string;
  event_type: string;
  tool: string | null;
  cost_usd: number | null;
  total_usd: number | null;
  call_number: number | null;
  detail: string | null;
  ts: string;
}

type KillStatus =
  | "completed"
  | "killed-budget-enforce"
  | "killed-budget-shadow"
  | "killed-loop-enforce"
  | "killed-loop-shadow"
  | "running";

interface AgentSummary {
  agent_id: string;
  status: KillStatus;
  mode: "shadow" | "enforce" | "unknown";
  total_usd: number;
  call_count: number;
  last_event: string;
  last_ts: string;
}

// ── Status metadata (No Emojis) ────────────────────────────
const STATUS_META: Record<KillStatus, { label: string; badge: string; dot: string }> = {
  completed:               { label: "Completed",           badge: "badge-green", dot: "var(--green)" },
  "killed-budget-enforce": { label: "Budget Halted",       badge: "badge-red",   dot: "var(--red)" },
  "killed-budget-shadow":  { label: "Budget (Shadow)",     badge: "badge-amber", dot: "var(--amber)" },
  "killed-loop-enforce":   { label: "Loop Halted",         badge: "badge-red",   dot: "var(--red)" },
  "killed-loop-shadow":    { label: "Loop (Shadow)",       badge: "badge-amber", dot: "var(--amber)" },
  running:                 { label: "Active",              badge: "badge-blue",  dot: "var(--blue)" },
};

// ── Safe JSON parse ────────────────────────────────────────
function parseDetail(raw: string | null): Record<string, unknown> {
  if (!raw) return {};
  try { return JSON.parse(raw); } catch { return {}; }
}

// ── Status derivation ──────────────────────────────────────
function deriveStatus(sorted: AgentEvent[]): { status: KillStatus; mode: "shadow" | "enforce" | "unknown" } {
  const rev = [...sorted].reverse();
  for (const e of rev) {
    if (e.event_type === "agent_completed") {
      return { status: "completed", mode: "unknown" };
    }

    if (e.event_type === "agent_killed") {
      const det = parseDetail(e.detail);
      const isShadow = det.shadow === true;
      const killType = det.event_type as string | undefined;
      const isLoop = killType === "loop_kill";
      if (isShadow) {
        return { status: isLoop ? "killed-loop-shadow" : "killed-budget-shadow", mode: "shadow" };
      }
      return { status: isLoop ? "killed-loop-enforce" : "killed-budget-enforce", mode: "enforce" };
    }

    if (e.event_type === "loop_kill") {
      const det = parseDetail(e.detail);
      const isShadow = det.shadow === true;
      return {
        status: isShadow ? "killed-loop-shadow" : "killed-loop-enforce",
        mode: isShadow ? "shadow" : "enforce",
      };
    }
    if (e.event_type === "budget_kill") {
      const det = parseDetail(e.detail);
      const isShadow = det.shadow === true;
      return {
        status: isShadow ? "killed-budget-shadow" : "killed-budget-enforce",
        mode: isShadow ? "shadow" : "enforce",
      };
    }
  }
  return { status: "running", mode: "unknown" };
}

function deriveMode(sorted: AgentEvent[]): "shadow" | "enforce" | "unknown" {
  for (const e of [...sorted].reverse()) {
    const det = parseDetail(e.detail);
    if (det.shadow === true)  return "shadow";
    if (det.shadow === false) return "enforce";
  }
  return "unknown";
}

function summariseEvents(events: AgentEvent[]): AgentSummary[] {
  const map = new Map<string, AgentEvent[]>();
  for (const e of events) {
    if (!map.has(e.agent_id)) map.set(e.agent_id, []);
    map.get(e.agent_id)!.push(e);
  }

  return Array.from(map.entries()).map(([agent_id, evs]) => {
    const sorted = [...evs].sort((a, b) => a.id - b.id);
    const last = sorted[sorted.length - 1];
    const maxTotal = Math.max(0, ...sorted.map((e) => e.total_usd ?? 0));
    const calls = sorted.filter((e) => e.event_type === "tool_call").length;
    const { status, mode: statusMode } = deriveStatus(sorted);
    const mode = statusMode !== "unknown" ? statusMode : deriveMode(sorted);
    return {
      agent_id,
      status,
      mode,
      total_usd: maxTotal,
      call_count: calls,
      last_event: last.event_type,
      last_ts: last.ts,
    };
  });
}

function fmtTs(ts: string) {
  return ts.slice(0, 19).replace("T", " ");
}

// ── Clean Mode Pill (No Emojis) ────────────────────────────
function ModePill({ mode }: { mode: AgentSummary["mode"] }) {
  if (mode === "shadow") {
    return (
      <span
        className="badge badge-amber"
        title="Shadow Mode — violations logged without halting the agent"
        style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: 10 }}
      >
        SHADOW
      </span>
    );
  }
  if (mode === "enforce") {
    return (
      <span
        className="badge badge-red"
        title="Enforce Mode — violations immediately halt execution"
        style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: 10 }}
      >
        ENFORCE
      </span>
    );
  }
  return (
    <span
      className="badge badge-dim"
      style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: 10 }}
    >
      —
    </span>
  );
}

// ── Clean Cost Progress Bar ────────────────────────────────
function CostBar({ value, cap = 5 }: { value: number; cap?: number }) {
  const pct = Math.min((value / cap) * 100, 100);
  const color =
    pct >= 100 ? "var(--red)" : pct >= 80 ? "var(--amber)" : "var(--sumi)";
  return (
    <div className="cost-bar-wrap">
      <span className="mono" style={{ color, minWidth: 60, fontWeight: 500 }}>
        ${value.toFixed(4)}
      </span>
      <div className="cost-bar">
        <div
          className="cost-bar-fill"
          style={{ width: `${pct}%`, background: color }}
        />
      </div>
    </div>
  );
}

// ── Minimalist Mode Legend ────────────────────────────────
function ModeLegend() {
  return (
    <div
      style={{
        display: "flex",
        gap: 16,
        alignItems: "center",
        flexWrap: "wrap",
        padding: "12px 18px",
        background: "rgba(255, 255, 255, 0.48)",
        backdropFilter: "blur(14px)",
        WebkitBackdropFilter: "blur(14px)",
        border: "1px solid rgba(255, 255, 255, 0.85)",
        borderRadius: "var(--radius)",
        boxShadow: "0 4px 20px rgba(28, 27, 26, 0.02)",
        fontSize: 12,
        color: "var(--muted)",
        marginBottom: 16,
      }}
    >
      <span style={{ fontWeight: 600, color: "var(--dim)", fontSize: 11, textTransform: "uppercase", letterSpacing: "0.06em" }}>
        Modes:
      </span>
      <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
        <span className="badge badge-amber" style={{ fontSize: 9 }}>SHADOW</span>
        <span>Detect & log only — agent continues</span>
      </span>
      <span style={{ color: "var(--border2)" }}>·</span>
      <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
        <span className="badge badge-red" style={{ fontSize: 9 }}>ENFORCE</span>
        <span>Runtime halt — stopped at limit</span>
      </span>
      <span style={{ color: "var(--border2)" }}>·</span>
      <span style={{ color: "var(--dim)", fontSize: 11, fontFamily: "'JetBrains Mono', monospace" }}>
        policy.yaml → shadow: true / false
      </span>
    </div>
  );
}

// ── Main Dashboard Page ───────────────────────────────────
export default function DashboardPage() {
  const [agents, setAgents]           = useState<AgentSummary[]>([]);
  const [lastRefresh, setLastRefresh] = useState<Date | null>(null);
  const [loading, setLoading]         = useState(true);
  const [error, setError]             = useState<string | null>(null);
  const [totalEvents, setTotalEvents] = useState(0);
  const [seeding, setSeeding]         = useState(false);
  const [seedMsg, setSeedMsg]         = useState<string | null>(null);

  const fetchData = useCallback(async () => {
    try {
      const res = await fetch("/api/events?limit=500");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      if (data.error) throw new Error(data.detail ?? data.error);

      const events: AgentEvent[] = data.events ?? [];
      setAgents(summariseEvents(events));
      setTotalEvents(events.length);
      setLastRefresh(new Date());
      setError(null);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchData();
    const id = setInterval(fetchData, 5000);
    return () => clearInterval(id);
  }, [fetchData]);

  // Stats calculation
  const enforcedKills = agents.filter(
    (a) => a.status === "killed-budget-enforce" || a.status === "killed-loop-enforce"
  ).length;
  const shadowedKills = agents.filter(
    (a) => a.status === "killed-budget-shadow" || a.status === "killed-loop-shadow"
  ).length;
  const done = agents.filter((a) => a.status === "completed").length;

  const runDemo = useCallback(async () => {
    setSeeding(true);
    setSeedMsg(null);
    try {
      const res = await fetch("/api/seed-demo", { method: "POST" });
      const data = await res.json();
      if (data.error) throw new Error(data.detail ?? data.error);
      setSeedMsg(`✓ Seeded ${data.agents?.length ?? 3} demo agents. Refreshing…`);
      setTimeout(() => { fetchData(); setSeedMsg(null); }, 1000);
    } catch (e: unknown) {
      setSeedMsg(`✕ ${e instanceof Error ? e.message : "Seed failed"}`);
    } finally {
      setSeeding(false);
    }
  }, [fetchData]);

  return (
    <>
      {/* Metrics Row */}
      <div className="stats-row fade-in">
        <div className="stat-card">
          <div className="stat-label">Total Agents</div>
          <div className="stat-value">{agents.length}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Completed</div>
          <div className="stat-value green">{done}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Enforce Halts</div>
          <div className="stat-value red">{enforcedKills}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Shadow Detections</div>
          <div className="stat-value amber">{shadowedKills}</div>
        </div>
      </div>

      {/* Section Header */}
      <div className="section-header">
        <span className="section-title">Agent Execution Runs</span>
        <span className="refresh-info">
          <span className="refresh-dot" />
          {lastRefresh
            ? `Live · Updated ${lastRefresh.toLocaleTimeString()}`
            : "Connecting…"}
          &nbsp;·&nbsp;{totalEvents} events
        </span>
      </div>

      {/* Mode key */}
      <ModeLegend />

      {/* Server Offline State */}
      {error && (
        <div
          style={{
            marginBottom: 20,
            padding: "18px 22px",
            background: "var(--red-dim)",
            border: "1px solid rgba(184, 32, 48, 0.2)",
            borderRadius: "var(--radius)",
            color: "var(--red)",
            fontSize: 13,
          }}
        >
          <div style={{ fontWeight: 600, marginBottom: 6 }}>
            Server connection unavailable
          </div>
          <div style={{ color: "var(--muted)", lineHeight: 1.7 }}>
            Start the intercept proxy to resume real-time metrics:
            <div style={{ marginTop: 8 }}>
              <code style={{ background: "var(--surface)", padding: "4px 10px", borderRadius: 4, fontSize: 12, border: "1px solid var(--border)", fontFamily: "'JetBrains Mono', monospace" }}>
                uvicorn server.main:app --port 8000
              </code>
            </div>
          </div>
        </div>
      )}

      {/* Main Table Card */}
      <div className="table-card fade-in">
        {loading ? (
          <div style={{ padding: 24 }}>
            {[...Array(4)].map((_, i) => (
              <div
                key={i}
                className="skeleton"
                style={{ height: 44, marginBottom: 8, opacity: 1 - i * 0.2 }}
              />
            ))}
          </div>
        ) : agents.length === 0 ? (
          <div className="empty">
            <div className="empty-title">No Active Agent Runs</div>
            <div className="empty-text" style={{ marginBottom: 20 }}>
              No runs recorded in local telemetry database yet.
            </div>
            <button
              onClick={runDemo}
              disabled={seeding}
              className="btn-hover"
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 8,
                padding: "10px 24px",
                background: seeding ? "var(--surface2)" : "#1C1B1A",
                color: seeding ? "var(--dim)" : "#fcf9f7",
                border: "none",
                borderRadius: "var(--radius-sm)",
                fontFamily: "'Inter', sans-serif",
                fontWeight: 500,
                fontSize: 13,
                letterSpacing: "0.04em",
                cursor: seeding ? "not-allowed" : "pointer",
              }}
            >
              {seeding ? "Generating test scenarios…" : "Seed Demo Runs"}
            </button>
            {seedMsg && (
              <div style={{ marginTop: 12, fontSize: 12, color: seedMsg.startsWith("✕") ? "var(--red)" : "var(--green)" }}>
                {seedMsg}
              </div>
            )}
          </div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Agent Identifier</th>
                <th>Mode</th>
                <th>Status</th>
                <th>Spend ($5 Cap)</th>
                <th>Calls</th>
                <th>Last Event</th>
                <th>Timestamp</th>
              </tr>
            </thead>
            <tbody>
              {agents.map((a) => {
                const meta = STATUS_META[a.status] ?? STATUS_META.running;
                return (
                  <tr key={a.agent_id}>
                    <td>
                      <Link href={`/dashboard/agent/${encodeURIComponent(a.agent_id)}`}>
                        <div className="agent-name">
                          <span
                            className="status-dot"
                            style={{ backgroundColor: meta.dot }}
                          />
                          <span className="mono" style={{ color: "var(--sumi)", fontWeight: 500 }}>
                            {a.agent_id}
                          </span>
                        </div>
                      </Link>
                    </td>
                    <td>
                      <ModePill mode={a.mode} />
                    </td>
                    <td>
                      <span className={`badge ${meta.badge}`}>
                        {meta.label}
                      </span>
                    </td>
                    <td>
                      <CostBar value={a.total_usd} />
                    </td>
                    <td>
                      <span className="mono" style={{ color: "var(--muted)" }}>
                        {a.call_count}
                      </span>
                    </td>
                    <td>
                      <span
                        className="badge badge-dim"
                        style={{
                          fontFamily: "'JetBrains Mono', monospace",
                          fontSize: 11,
                        }}
                      >
                        {a.last_event}
                      </span>
                    </td>
                    <td>
                      <span className="mono" style={{ color: "var(--dim)", fontSize: 11 }}>
                        {fmtTs(a.last_ts)}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}
