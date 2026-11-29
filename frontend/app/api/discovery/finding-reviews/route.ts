import { NextRequest, NextResponse } from "next/server";
import { cookies } from "next/headers";

const BACKEND_URL = process.env.LETHEXA_API_URL ?? "http://127.0.0.1:8000";
const ACCESS_COOKIE = "lethexa_access_token";

async function proxy(request: NextRequest, method: "GET" | "POST") {
  const token = (await cookies()).get(ACCESS_COOKIE)?.value;
  if (!token) {
    return NextResponse.json({ detail: "Administrator sign-in is required." }, { status: 401 });
  }

  let body: string | undefined;
  if (method === "POST") body = await request.text();

  try {
    const upstream = await fetch(`${BACKEND_URL}/discovery/finding-reviews`, {
      method,
      headers: {
        Authorization: `Bearer ${token}`,
        ...(body ? { "Content-Type": "application/json" } : {}),
      },
      body,
      cache: "no-store",
    });
    const data = await upstream.json().catch(() => ({ detail: "Invalid response from LETHEXA backend." }));
    return NextResponse.json(data, { status: upstream.status });
  } catch {
    return NextResponse.json({ detail: "LETHEXA backend is unavailable." }, { status: 503 });
  }
}

export async function GET(request: NextRequest) {
  return proxy(request, "GET");
}

export async function POST(request: NextRequest) {
  return proxy(request, "POST");
}
