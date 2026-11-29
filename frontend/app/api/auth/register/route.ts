import { NextResponse } from "next/server";

const API_BASE = (process.env.LETHEXA_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export async function POST(request: Request) {
  const input = await request.json().catch(() => null);

  const email =
    typeof input?.email === "string" ? input.email.trim().toLowerCase() : "";
  const password =
    typeof input?.password === "string" ? input.password : "";

  if (!email || password.length < 12 || password.length > 128) {
    return NextResponse.json(
      { detail: "Enter a valid email and a password between 12 and 128 characters." },
      { status: 400 }
    );
  }

  try {
    const upstream = await fetch(`${API_BASE}/auth/register`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
      cache: "no-store",
    });

    const result = await upstream.json().catch(() => ({}));

    return NextResponse.json(
      result,
      { status: upstream.status }
    );
  } catch {
    return NextResponse.json(
      { detail: "Unable to reach the LETHEXA registration service." },
      { status: 503 }
    );
  }
}
