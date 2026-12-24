import { cookies } from "next/headers";
import { NextResponse } from "next/server";

const API_BASE = (process.env.LETHEXA_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const COOKIE_NAME = "lethexa_access_token";

export async function GET() {
  const cookieStore = await cookies();
  const token = cookieStore.get(COOKIE_NAME)?.value;
  if (!token) return NextResponse.json({ detail: "Not authenticated." }, { status: 401 });

  try {
    const upstream = await fetch(`${API_BASE}/rag/seed-sql`, {
      method: "GET",
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    const data = await upstream.json().catch(() => ({}));
    return NextResponse.json(data, { status: upstream.status });
  } catch {
    return NextResponse.json({ detail: "Unable to reach the LETHEXA RAG service." }, { status: 503 });
  }
}

export async function POST(request: Request) {
  const cookieStore = await cookies();
  const token = cookieStore.get(COOKIE_NAME)?.value;
  if (!token) return NextResponse.json({ detail: "Not authenticated." }, { status: 401 });

  const body = await request.json().catch(() => ({}));
  const isErase = body?.action === "erase";
  const upstreamPath = isErase ? "/rag/erase" : "/rag/canary-probe";
  const payload = isErase ? { ...body } : body;
  if (isErase) delete payload.action;

  try {
    const upstream = await fetch(`${API_BASE}${upstreamPath}`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    const data = await upstream.json().catch(() => ({}));
    return NextResponse.json(data, { status: upstream.status });
  } catch {
    return NextResponse.json(
      { detail: isErase ? "Unable to reach the LETHEXA RAG erase service." : "Unable to reach the LETHEXA canary probe service." },
      { status: 503 }
    );
  }
}
