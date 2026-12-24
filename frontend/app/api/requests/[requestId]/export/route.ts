import { cookies } from "next/headers";
import { NextResponse } from "next/server";

const API_BASE = (process.env.LETHEXA_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const COOKIE_NAME = "lethexa_access_token";

export async function GET(
  _request: Request,
  context: { params: Promise<{ requestId: string }> }
) {
  const cookieStore = await cookies();
  const token = cookieStore.get(COOKIE_NAME)?.value;
  if (!token) {
    return NextResponse.json({ detail: "Not authenticated." }, { status: 401 });
  }

  const { requestId } = await context.params;
  try {
    const upstream = await fetch(`${API_BASE}/requests/${encodeURIComponent(requestId)}/export`, {
      method: "GET",
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    const result = await upstream.json().catch(() => ({}));
    if (!upstream.ok) {
      return NextResponse.json(result, { status: upstream.status });
    }
    return new NextResponse(JSON.stringify(result, null, 2), {
      status: 200,
      headers: {
        "Content-Type": "application/json",
        "Content-Disposition": `attachment; filename="lethexa-access-export-${requestId}.json"`,
      },
    });
  } catch {
    return NextResponse.json({ detail: "Unable to reach the LETHEXA export service." }, { status: 503 });
  }
}
