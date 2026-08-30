import { NextResponse } from "next/server";

const API_BASE = process.env.AGENTOS_API ?? "http://localhost:8000";

export async function POST() {
  try {
    const res = await fetch(`${API_BASE}/seed-demo`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      next: { revalidate: 0 },
    });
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
