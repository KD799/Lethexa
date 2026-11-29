import { NextResponse } from "next/server";

const COOKIE_NAME = "lethexa_access_token";

export async function POST() {
  const response = NextResponse.json({ message: "Logged out." });

  response.cookies.set(COOKIE_NAME, "", {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: 0,
  });

  return response;
}
