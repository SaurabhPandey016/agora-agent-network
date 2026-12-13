import { NextRequest, NextResponse } from "next/server";

export async function POST(request: NextRequest) {
  const baseUrl = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");
  const adminToken = process.env.ADMIN_TOKEN;

  if (!baseUrl || !adminToken) {
    return NextResponse.json(
      {
        error: {
          code: "configuration_error",
          message: "Demo API configuration is incomplete",
        },
      },
      { status: 500 },
    );
  }

  try {
    await request.text();
    const response = await fetch(
      `${baseUrl}/api/v1/admin/demo/reset`,
      {
        method: "POST",
        headers: {
          "X-Admin-Token": adminToken,
        },
        cache: "no-store",
      },
    );
    const payload = await response.json().catch(() => null);
    return NextResponse.json(payload, { status: response.status });
  } catch {
    return NextResponse.json(
      {
        error: {
          code: "external_service_error",
          message: "Demo reset request failed",
        },
      },
      { status: 502 },
    );
  }
}
