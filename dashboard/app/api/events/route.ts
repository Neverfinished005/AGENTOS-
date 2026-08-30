import { NextRequest, NextResponse } from "next/server";

const API_BASE = process.env.AGENTOS_API ?? "http://localhost:8000";

export async function GET(req: NextRequest) {
  const { searchParams } = new URL(req.url);
  const limit = searchParams.get("limit") ?? "50";
  const agentId = searchParams.get("agent_id");

  try {
    const url = agentId
      ? `${API_BASE}/events/${encodeURIComponent(agentId)}`
      : `${API_BASE}/events?limit=${limit}`;

    const res = await fetch(url, { next: { revalidate: 0 } });
    if (!res.ok) throw new Error(`FastAPI returned ${res.status}`);
    const data = await res.json();
    return NextResponse.json(data);
  } catch (err: any) {
    return NextResponse.json(
      { error: "Cannot reach AgentOS server", detail: err?.message },
      { status: 502 }
    );
  }
}
