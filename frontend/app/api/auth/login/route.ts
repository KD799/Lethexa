import { NextResponse } from "next/server";

const API_BASE = (process.env.LETHEXA_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const COOKIE_NAME = "lethexa_access_token";

export async function POST(request: Request) {
  const input = await request.json().catch(() => null);

  const email =
    typeof input?.email === "string" ? input.email.trim().toLowerCase() : "";
  const password =
    typeof input?.password === "string" ? input.password : "";

  if (!email || !password) {
    return NextResponse.json(
      { detail: "Email and password are required." },
      { status: 400 }
    );
  }

  let upstream: Response;

  try {
    const form = new URLSearchParams({ username: email, password });

    upstream = await fetch(`${API_BASE}/auth/login`, {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: form.toString(),
      cache: "no-store",
    });
  } catch {
    return NextResponse.json(
      { detail: "Unable to reach the LETHEXA authentication service." },
      { status: 503 }
    );
  }

  const result = await upstream.json().catch(() => ({}));

  if (!upstream.ok) {
    return NextResponse.json(
      { detail: result.detail || "Login failed." },
      { status: upstream.status }
    );
  }

  if (typeof result.access_token !== "string" || !result.access_token) {
    return NextResponse.json(
      { detail: "Authentication service returned an invalid response." },
      { status: 502 }
    );
  }

  const response = NextResponse.json({ message: "Login successful." });

  response.cookies.set(COOKIE_NAME, result.access_token, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: 30 * 60,
  });

  return response;
}
