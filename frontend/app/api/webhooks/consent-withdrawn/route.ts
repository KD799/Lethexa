import { cookies } from "next/headers";
import { NextResponse } from "next/server";

const API_BASE = (process.env.LETHEXA_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const COOKIE_NAME = "lethexa_access_token";

export async function POST(request: Request) {
  const cookieStore = await cookies();
  const token = cookieStore.get(COOKIE_NAME)?.value;
  if (!token) {
    return NextResponse.json({ detail: "Not authenticated." }, { status: 401 });
  }

  const body = await request.json().catch(() => ({}));
  const webhookKey = process.env.CONSENT_WEBHOOK_KEY || "lethexa-dev-webhook-key";

  try {
    const upstream = await fetch(`${API_BASE}/webhooks/consent-withdrawn`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Lethexa-Webhook-Key": webhookKey,
      },
      body: JSON.stringify(body),
      cache: "no-store",
    });
    const result = await upstream.json().catch(() => ({}));
    return NextResponse.json(result, { status: upstream.status });
  } catch {
    return NextResponse.json({ detail: "Unable to reach the LETHEXA webhook service." }, { status: 503 });
  }
}
