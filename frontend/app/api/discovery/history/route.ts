import { cookies } from "next/headers";
import { NextResponse } from "next/server";

const API_BASE = (process.env.LETHEXA_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const COOKIE_NAME = "lethexa_access_token";

export async function GET(req: Request) {
  const cookieStore = await cookies();
  const token = cookieStore.get(COOKIE_NAME)?.value;

  if (!token) {
    return NextResponse.json({ detail: "Not authenticated." }, { status: 401 });
  }

  const { searchParams } = new URL(req.url);
  const view = searchParams.get("view") === "runs" ? "runs" : "latest";
  const sourceId = searchParams.get("source_id");
  const limit = searchParams.get("limit");

  const path =
    view === "runs" ? "/discovery/scan-history" : "/discovery/findings/latest";
  const query = new URLSearchParams();
  if (sourceId) query.set("source_id", sourceId);
  if (view === "runs" && limit) query.set("limit", limit);
  const qs = query.toString();

  try {
    const upstream = await fetch(`${API_BASE}${path}${qs ? `?${qs}` : ""}`, {
      method: "GET",
      headers: {
        Authorization: `Bearer ${token}`,
      },
      cache: "no-store",
    });

    const result = await upstream.json().catch(() => ({}));
    return NextResponse.json(result, { status: upstream.status });
  } catch {
    return NextResponse.json(
      { detail: "Unable to reach the LETHEXA discovery service." },
      { status: 503 }
    );
  }
}

export async function POST(req: Request) {
  const cookieStore = await cookies();
  const token = cookieStore.get(COOKIE_NAME)?.value;

  if (!token) {
    return NextResponse.json({ detail: "Not authenticated." }, { status: 401 });
  }

  try {
    const body = await req.json();
    const upstream = await fetch(`${API_BASE}/discovery/unstructured-scan`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(body),
      cache: "no-store",
    });

    const result = await upstream.json().catch(() => ({}));
    return NextResponse.json(result, { status: upstream.status });
  } catch {
    return NextResponse.json(
      { detail: "Unable to reach the LETHEXA discovery service." },
      { status: 503 }
    );
  }
}
