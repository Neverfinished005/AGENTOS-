"use client";

import { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import { use } from "react";

interface Event {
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

function parseDetail(raw: string | null): Record<string, unknown> {
  if (!raw) return {};
  try { return JSON.parse(raw); } catch { return {}; }
}

function eventColor(event_type: string, detail: Record<string, unknown>): string {
  const isShadow = detail.shadow === true;
  if (event_type === "loop_kill" || event_type === "budget_kill" || event_type === "agent_killed") {
    return isShadow ? "var(--amber)" : "var(--red)";
  }
  if (event_type === "agent_completed") return "var(--green)";
  if (event_type === "budget_warning" || event_type === "loop_warning") return "var(--amber)";
  if (event_type === "tool_call") return "var(--sumi)";
  return "var(--dim)";
}

function fmtTs(ts: string) {
  return ts.slice(0, 19).replace("T", " ");
}

function DetailTag({ label, value }: { label: string; value: string | number }) {
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 4, background: "var(--surface2)", padding: "2px 8px", borderRadius: 3, border: "1px solid var(--border)" }}>
      <span style={{ color: "var(--dim)", fontSize: 11, fontFamily: "'Inter', sans-serif" }}>{label}:</span>{" "}
      <span style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: 11, color: "var(--sumi)" }}>{value}</span>
    </span>
  );
}

export default function AgentPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const agentId = decodeURIComponent(id);

  const [events, setEvents] = useState<Event[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastRefresh, setLastRefresh] = useState<Date | null>(null);

  const fetchData = useCallback(async () => {
    try {
      const res = await fetch(`/api/events?agent_id=${encodeURIComponent(agentId)}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      if (data.error) throw new Error(data.detail ?? data.error);
      setEvents((data.events ?? []).sort((a: Event, b: Event) => a.id - b.id));
      setLastRefresh(new Date());
      setError(null);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [agentId]);

  useEffect(() => {
    fetchData();
    const timer = setInterval(fetchData, 5000);
    return () => clearInterval(timer);
  }, [fetchData]);

  const deriveMode = (evs: Event[]): "shadow" | "enforce" | "unknown" => {
    for (const e of [...evs].reverse()) {
      const det = parseDetail(e.detail);
      if (det.shadow === true)  return "shadow";
      if (det.shadow === false) return "enforce";
    }
    return "unknown";
  };

  const killed    = events.some((e) => e.event_type === "agent_killed" || e.event_type === "loop_kill" || e.event_type === "budget_kill");
  const completed = events.some((e) => e.event_type === "agent_completed");
  const isShadowKill = events.some((e) =>
    (e.event_type === "loop_kill" || e.event_type === "budget_kill") &&
    parseDetail(e.detail).shadow === true
  );
  const mode = deriveMode(events);
  const maxSpend  = Math.max(0, ...events.map((e) => e.total_usd ?? 0));
  const toolCalls = events.filter((e) => e.event_type === "tool_call").length;

  const statusLabel = killed
    ? isShadowKill
      ? "Shadow Detected"
      : "Halted by Policy"
    : completed
    ? "Completed"
    : "Active";

  const statusBadgeClass = killed
    ? isShadowKill ? "badge-amber" : "badge-red"
    : completed
    ? "badge-green"
    : "badge-blue";

  return (
    <>
      <Link href="/dashboard" className="back-btn">
        ← Back to all agent runs
      </Link>

      <div className="agent-header fade-in">
        <div className="agent-title">
          {agentId}
        </div>
        <div className="agent-subtitle">
          <span className={`badge ${statusBadgeClass}`}>
            {statusLabel}
          </span>

          {mode === "shadow" && (
            <span className="badge badge-amber">
              SHADOW
            </span>
          )}
          {mode === "enforce" && (
            <span className="badge badge-red">
              ENFORCE
            </span>
          )}

          <span>
            <strong style={{ color: "var(--sumi)", fontWeight: 500 }}>{toolCalls}</strong> tool calls
          </span>
          <span>
            <strong style={{ color: maxSpend >= 5 ? "var(--red)" : "var(--sumi)", fontWeight: 500 }}>
              ${maxSpend.toFixed(4)}
            </strong> total spend
          </span>
          {lastRefresh && (
            <span style={{ color: "var(--dim)", fontSize: 12 }}>
              Updated {lastRefresh.toLocaleTimeString()}
            </span>
          )}
        </div>
      </div>

      {/* ── Executive Plain-English Summary ──────────────────── */}
      {!loading && events.length > 0 && (() => {
        const killEvent = events.find(
          (e) => e.event_type === "budget_kill" || e.event_type === "loop_kill" || e.event_type === "agent_killed"
        );
        if (!killEvent) return null;

        const isLoop   = killEvent.event_type === "loop_kill";
        const isBudget = killEvent.event_type === "budget_kill";
        const isShadow = parseDetail(killEvent.detail).shadow === true;
        const spend    = maxSpend;
        const calls    = toolCalls;

        const toolFreq: Record<string, number> = {};
        events.filter((e) => e.event_type === "tool_call" && e.tool).forEach((e) => {
          toolFreq[e.tool!] = (toolFreq[e.tool!] ?? 0) + 1;
        });
        const topTool = Object.entries(toolFreq).sort((a, b) => b[1] - a[1])[0]?.[0];

        let summary = "";
        if (isBudget) {
          summary = isShadow
            ? `AgentOS observed that this agent would have spent $${spend.toFixed(2)} across ${calls} tool call${calls !== 1 ? "s" : ""}${topTool ? ` to ${topTool}` : ""} — exceeding the configured budget cap. Running in Shadow mode, execution was permitted to continue.`
            : `AgentOS intercepted this agent after spending $${spend.toFixed(2)} across ${calls} tool call${calls !== 1 ? "s" : ""}${topTool ? ` to ${topTool}` : ""}. Execution was halted at the hard budget ceiling.`;
        } else if (isLoop) {
          summary = isShadow
            ? `AgentOS detected repetitive invocation patterns with ${topTool ? `"${topTool}"` : "the same tool"} across ${calls} calls without progress. Shadow mode recorded the loop anomaly.`
            : `AgentOS detected an infinite execution loop repeating ${topTool ? `"${topTool}"` : "identical calls"} without state progression. Execution was halted safely after call ${calls}.`;
        } else {
          summary = `Agent execution was halted following ${calls} tool calls with total accumulated spend of $${spend.toFixed(2)}.`;
        }

        const borderAccent = isShadow ? "var(--amber)" : "var(--red)";
        const bgAccent     = isShadow ? "var(--amber-dim)" : "var(--red-dim)";

        return (
          <div
            style={{
              marginBottom: 24,
              padding: "20px 26px",
              background: isShadow ? "rgba(255, 248, 235, 0.65)" : "rgba(255, 245, 246, 0.65)",
              backdropFilter: "blur(14px)",
              WebkitBackdropFilter: "blur(14px)",
              borderLeft: `3px solid ${borderAccent}`,
              borderTop: "1px solid rgba(255, 255, 255, 0.85)",
              borderRight: "1px solid rgba(255, 255, 255, 0.85)",
              borderBottom: "1px solid rgba(255, 255, 255, 0.85)",
              borderRadius: "0 var(--radius) var(--radius) 0",
              boxShadow: "0 6px 24px rgba(28, 27, 26, 0.03)",
              fontSize: 14,
              lineHeight: 1.7,
            }}
          >
            <div style={{ fontFamily: "'Inter', sans-serif", fontWeight: 600, fontSize: 12, textTransform: "uppercase", letterSpacing: "0.06em", color: borderAccent, marginBottom: 6 }}>
              {isShadow ? "Shadow Mode Diagnostic" : isLoop ? "Loop Detector Enforcement" : "Budget Guard Enforcement"}
            </div>
            <div style={{ color: "var(--text)" }}>{summary}</div>
          </div>
        );
      })()}

      {error && (
        <div style={{ marginBottom: 20, padding: "14px 18px", background: "var(--red-dim)", border: "1px solid rgba(184,32,48,.2)", borderRadius: "var(--radius)", color: "var(--red)", fontSize: 13 }}>
          {error}
        </div>
      )}

      {loading ? (
        <div style={{ paddingLeft: 28 }}>
          {[...Array(5)].map((_, i) => (
            <div key={i} className="skeleton" style={{ height: 56, marginBottom: 10 }} />
          ))}
        </div>
      ) : events.length === 0 ? (
        <div className="empty">
          <div className="empty-title">No Telemetry Events</div>
          <div className="empty-text">No recorded events found for identifier <code>{agentId}</code></div>
        </div>
      ) : (
        <div className="timeline fade-in">
          {events.map((e) => {
            const detail = parseDetail(e.detail);
            const color  = eventColor(e.event_type, detail);
            const isShadowEvent = detail.shadow === true;

            return (
              <div key={e.id} className="timeline-item">
                <div
                  className="timeline-dot"
                  style={{ borderColor: color }}
                />
                <div className="timeline-card">
                  <div className="timeline-top">
                    <span className="timeline-event" style={{ color }}>
                      {e.event_type}
                      {isShadowEvent && (
                        <span
                          className="badge badge-amber"
                          style={{ marginLeft: 8, fontSize: 9 }}
                        >
                          SHADOW
                        </span>
                      )}
                    </span>
                    <span className="timeline-ts">{fmtTs(e.ts)}</span>
                  </div>
                  <div className="timeline-detail">
                    {e.tool && <DetailTag label="tool" value={e.tool} />}
                    {e.call_number != null && <DetailTag label="call#" value={e.call_number} />}
                    {e.cost_usd != null && <DetailTag label="cost" value={`$${e.cost_usd.toFixed(4)}`} />}
                    {e.total_usd != null && <DetailTag label="accumulated" value={`$${e.total_usd.toFixed(4)}`} />}
                    {Object.entries(detail).slice(0, 4).map(([k, v]) => (
                      <DetailTag key={k} label={k} value={String(v)} />
                    ))}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </>
  );
}
