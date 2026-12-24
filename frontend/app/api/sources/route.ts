import { cookies } from "next/headers";
import { NextResponse } from "next/server";

const API_BASE = (process.env.LETHEXA_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const COOKIE_NAME = "lethexa_access_token";

export async function GET() {
  const cookieStore = await cookies();
  const token = cookieStore.get(COOKIE_NAME)?.value;
  if (!token) return NextResponse.json({ detail: "Not authenticated." }, { status: 401 });

  try {
    const upstream = await fetch(`${API_BASE}/sources/`, {
      method: "GET",
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    const data = await upstream.json().catch(() => ({}));
    return NextResponse.json(data, { status: upstream.status });
  } catch {
    return NextResponse.json({ detail: "Unable to reach the LETHEXA sources service." }, { status: 503 });
  }
}

export async function POST(request: Request) {
  const cookieStore = await cookies();
  const token = cookieStore.get(COOKIE_NAME)?.value;
  if (!token) return NextResponse.json({ detail: "Not authenticated." }, { status: 401 });

  const body = await request.json().catch(() => ({}));
  const { action, source_id, ...payload } = body as { action?: string; source_id?: string; [k: string]: unknown };

  const endpoint =
    action === "test" && source_id
      ? `/sources/${encodeURIComponent(source_id)}/test-connection`
      : action === "scan" && source_id
      ? `/sources/${encodeURIComponent(source_id)}/scan`
      : action === "locate" && source_id
      ? `/sources/${encodeURIComponent(source_id)}/locate`
      : "/sources/";

  try {
    const upstream = await fetch(`${API_BASE}${endpoint}`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: action === "test" || action === "scan" ? undefined : JSON.stringify(payload),
      cache: "no-store",
    });
    const data = await upstream.json().catch(() => ({}));
    return NextResponse.json(data, { status: upstream.status });
  } catch {
    return NextResponse.json({ detail: "Unable to reach the LETHEXA sources service." }, { status: 503 });
  }
}

export async function PATCH(request: Request) {
  const cookieStore = await cookies();
  const token = cookieStore.get(COOKIE_NAME)?.value;
  if (!token) return NextResponse.json({ detail: "Not authenticated." }, { status: 401 });

  const body = await request.json().catch(() => ({}));
  const { source_id, ...payload } = body as { source_id?: string; [k: string]: unknown };
  if (!source_id) {
    return NextResponse.json({ detail: "source_id is required." }, { status: 400 });
  }

  try {
    const upstream = await fetch(`${API_BASE}/sources/${encodeURIComponent(source_id)}`, {
      method: "PATCH",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    const data = await upstream.json().catch(() => ({}));
    return NextResponse.json(data, { status: upstream.status });
  } catch {
    return NextResponse.json({ detail: "Unable to reach the LETHEXA sources service." }, { status: 503 });
  }
}

export async function DELETE(request: Request) {
  const cookieStore = await cookies();
  const token = cookieStore.get(COOKIE_NAME)?.value;
  if (!token) return NextResponse.json({ detail: "Not authenticated." }, { status: 401 });

  const { searchParams } = new URL(request.url);
  const sourceId = searchParams.get("source_id") || "";
  try {
    const upstream = await fetch(`${API_BASE}/sources/${encodeURIComponent(sourceId)}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    const data = await upstream.json().catch(() => ({}));
    return NextResponse.json(data, { status: upstream.status });
  } catch {
    return NextResponse.json({ detail: "Unable to reach the LETHEXA sources service." }, { status: 503 });
  }
}
