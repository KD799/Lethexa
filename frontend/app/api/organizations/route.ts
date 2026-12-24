import { cookies } from "next/headers";
import { NextResponse } from "next/server";

const API_BASE = (process.env.LETHEXA_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const COOKIE_NAME = "lethexa_access_token";

export async function GET(request: Request) {
  const { searchParams } = new URL(request.url);
  const path = searchParams.get("path") === "plans" ? "/organizations/plans" : "/organizations/me";

  const headers: Record<string, string> = {};
  if (path === "/organizations/me") {
    const cookieStore = await cookies();
    const token = cookieStore.get(COOKIE_NAME)?.value;
    if (!token) return NextResponse.json({ detail: "Not authenticated." }, { status: 401 });
    headers.Authorization = `Bearer ${token}`;
  }

  try {
    const upstream = await fetch(`${API_BASE}${path}`, { method: "GET", headers, cache: "no-store" });
    const data = await upstream.json().catch(() => ({}));
    return NextResponse.json(data, { status: upstream.status });
  } catch {
    return NextResponse.json({ detail: "Unable to reach the LETHEXA organizations service." }, { status: 503 });
  }
}

export async function POST(request: Request) {
  const body = await request.json().catch(() => ({}));
  const { action, ...payload } = body as { action?: string; [k: string]: unknown };

  if (action === "onboard") {
    try {
      const upstream = await fetch(`${API_BASE}/organizations/onboard`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        cache: "no-store",
      });
      const data = await upstream.json().catch(() => ({}));
      const res = NextResponse.json(data, { status: upstream.status });
      if (upstream.ok && typeof data.access_token === "string") {
        res.cookies.set(COOKIE_NAME, data.access_token, {
          httpOnly: true,
          secure: process.env.NODE_ENV === "production",
          sameSite: "lax",
          path: "/",
          maxAge: 30 * 60,
        });
      }
      return res;
    } catch {
      return NextResponse.json({ detail: "Unable to reach the LETHEXA onboarding service." }, { status: 503 });
    }
  }

  const cookieStore = await cookies();
  const token = cookieStore.get(COOKIE_NAME)?.value;
  if (!token) return NextResponse.json({ detail: "Not authenticated." }, { status: 401 });

  const endpoint = action === "member" ? "/organizations/members" : "/organizations/subscribe";
  try {
    const upstream = await fetch(`${API_BASE}${endpoint}`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
    const data = await upstream.json().catch(() => ({}));
    return NextResponse.json(data, { status: upstream.status });
  } catch {
    return NextResponse.json({ detail: "Unable to reach the LETHEXA organizations service." }, { status: 503 });
  }
}

export async function PATCH(request: Request) {
  const cookieStore = await cookies();
  const token = cookieStore.get(COOKIE_NAME)?.value;
  if (!token) return NextResponse.json({ detail: "Not authenticated." }, { status: 401 });

  const { action, user_id, role, is_active } = await request.json().catch(() => ({}));
  const endpoint =
    action === "status"
      ? `/organizations/members/${encodeURIComponent(user_id)}/status`
      : `/organizations/members/${encodeURIComponent(user_id)}/role`;
  const body = action === "status" ? { is_active: Boolean(is_active) } : { role };
  try {
    const upstream = await fetch(`${API_BASE}${endpoint}`, {
      method: "PATCH",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify(body),
      cache: "no-store",
    });
    const data = await upstream.json().catch(() => ({}));
    return NextResponse.json(data, { status: upstream.status });
  } catch {
    return NextResponse.json({ detail: "Unable to reach the LETHEXA RBAC service." }, { status: 503 });
  }
}

export async function DELETE(request: Request) {
  const cookieStore = await cookies();
  const token = cookieStore.get(COOKIE_NAME)?.value;
  if (!token) return NextResponse.json({ detail: "Not authenticated." }, { status: 401 });

  const { searchParams } = new URL(request.url);
  const userId = searchParams.get("user_id") || "";
  try {
    const upstream = await fetch(`${API_BASE}/organizations/members/${encodeURIComponent(userId)}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    const data = await upstream.json().catch(() => ({}));
    return NextResponse.json(data, { status: upstream.status });
  } catch {
    return NextResponse.json({ detail: "Unable to reach the LETHEXA RBAC service." }, { status: 503 });
  }
}
