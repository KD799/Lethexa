import { NextResponse } from "next/server";

const API_BASE = (process.env.LETHEXA_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export async function POST(
  request: Request,
  context: { params: Promise<{ requestId: string }> }
) {
  const { requestId } = await context.params;
  const body = await request.json().catch(() => ({}));
  const code = String(body?.code || "").trim();

  if (!/^\d{6}$/.test(code)) {
    return NextResponse.json(
      { detail: "Enter the 6-digit numeric verification code." },
      { status: 400 }
    );
  }

  try {
    const upstream = await fetch(
      `${API_BASE}/verification/${encodeURIComponent(requestId)}/verify`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code }),
        cache: "no-store",
      }
    );
    const data = await upstream.json().catch(() => ({}));
    return NextResponse.json(data, { status: upstream.status });
  } catch {
    return NextResponse.json(
      { detail: "Unable to reach the LETHEXA verification service." },
      { status: 503 }
    );
  }
}
