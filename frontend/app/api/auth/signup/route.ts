import { NextResponse } from "next/server";

const API_BASE = (process.env.LETHEXA_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export async function POST(request: Request) {
  const body = await request.json().catch(() => ({}));
  const { action, ...payload } = body as { action?: string; [k: string]: unknown };
  const endpoint = action === "verify" ? "/auth/signup/verify" : "/auth/signup/start";

  try {
    const upstream = await fetch(`${API_BASE}${endpoint}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    const data = await upstream.json().catch(() => ({}));
    return NextResponse.json(data, { status: upstream.status });
  } catch {
    return NextResponse.json(
      { detail: "Unable to reach the LETHEXA authentication service." },
      { status: 503 }
    );
  }
}
