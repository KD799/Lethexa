import { cookies } from "next/headers";
import { NextResponse } from "next/server";

const API_BASE = (process.env.LETHEXA_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const COOKIE_NAME = "lethexa_access_token";

export async function GET(
  _req: Request,
  context: { params: Promise<{ requestId: string }> }
) {
  const cookieStore = await cookies();
  const token = cookieStore.get(COOKIE_NAME)?.value;

  if (!token) {
    return NextResponse.json(
      { detail: "Not authenticated." },
      { status: 401 }
    );
  }

  const { requestId } = await context.params;

  try {
    const upstream = await fetch(
      `${API_BASE}/reports/${encodeURIComponent(requestId)}/pdf`,
      {
        method: "GET",
        headers: {
          Authorization: `Bearer ${token}`,
        },
        cache: "no-store",
      }
    );

    if (!upstream.ok) {
      const errorBody = await upstream.json().catch(() => ({
        detail: "Failed to generate PDF evidence report.",
      }));
      return NextResponse.json(errorBody, { status: upstream.status });
    }

    const pdfBuffer = await upstream.arrayBuffer();
    return new NextResponse(pdfBuffer, {
      status: 200,
      headers: {
        "Content-Type": "application/pdf",
        "Content-Disposition": `attachment; filename="lethexa-evidence-${requestId}.pdf"`,
      },
    });
  } catch {
    return NextResponse.json(
      { detail: "Unable to reach the LETHEXA reports service." },
      { status: 503 }
    );
  }
}
