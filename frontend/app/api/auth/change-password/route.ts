import { cookies } from "next/headers";
import { NextResponse } from "next/server";

const API_BASE = (process.env.LETHEXA_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const COOKIE_NAME = "lethexa_access_token";

export async function POST(request: Request) {
  const cookieStore = await cookies();
  const token = cookieStore.get(COOKIE_NAME)?.value;
  if (!token) return NextResponse.json({ detail: "Not authenticated." }, { status: 401 });

  const body = await request.json().catch(() => ({}));
  try {
    const upstream = await fetch(`${API_BASE}/auth/change-password`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify(body),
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
    return NextResponse.json({ detail: "Unable to reach the LETHEXA auth service." }, { status: 503 });
  }
}
