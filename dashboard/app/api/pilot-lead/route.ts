import { NextResponse } from "next/server";

const API_BASE = process.env.AGENTOS_API ?? "http://localhost:8000";

export async function POST(req: Request) {
  try {
    const body = await req.json();
    const res = await fetch(`${API_BASE}/pilot-lead`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      next: { revalidate: 0 },
    });

    const data = await res.json();
    if (!res.ok) {
      return NextResponse.json(
        { error: data.detail ?? "Failed to save pilot lead" },
        { status: res.status }
      );
    }
    return NextResponse.json(data);
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : String(err);
    return NextResponse.json(
      { error: "Cannot connect to AgentOS backend service", detail: message },
      { status: 502 }
    );
  }
}

export async function GET() {
  try {
    const res = await fetch(`${API_BASE}/pilot-leads`, {
      headers: { "Content-Type": "application/json" },
      next: { revalidate: 0 },
    });
    const data = await res.json();
    return NextResponse.json(data);
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : String(err);
    return NextResponse.json(
      { error: "Cannot connect to AgentOS backend service", detail: message },
      { status: 502 }
    );
  }
}
