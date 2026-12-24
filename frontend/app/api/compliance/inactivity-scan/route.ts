import { cookies } from "next/headers";
import { NextResponse } from "next/server";

const API_BASE = (process.env.LETHEXA_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const COOKIE_NAME = "lethexa_access_token";

export async function GET(request: Request) {
  const cookieStore = await cookies();
  const token = cookieStore.get(COOKIE_NAME)?.value;

  if (!token) {
    return NextResponse.json({ detail: "Not authenticated." }, { status: 401 });
  }

  const { search } = new URL(request.url);
  try {
    const upstream = await fetch(`${API_BASE}/compliance/inactivity-scan${search}`, {
      method: "GET",
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    const result = await upstream.json().catch(() => ({}));
    return NextResponse.json(result, { status: upstream.status });
  } catch {
    return NextResponse.json({ detail: "Unable to reach the LETHEXA compliance service." }, { status: 503 });
  }
}
