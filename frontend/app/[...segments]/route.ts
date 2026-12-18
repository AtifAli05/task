import type { NextRequest } from "next/server";

export const dynamic = "force-dynamic";

async function forward(req: NextRequest) {
  const { pathname, searchParams } = req.nextUrl;
  if (
    !/^\/(?:health\/(live|ready)|api\/(me|extract|knowledge|assessments(?:\/[a-f0-9-]{36}(?:\/(?:events|review|pdf|answers|override|reassess))?)?))$/.test(
      pathname,
    )
  )
    return new Response(null, { status: 404 });
  const url = new URL(
    pathname,
    process.env.INTERNAL_API ?? "http://127.0.0.1:8000",
  );
  const after = searchParams.get("after");
  if (after && /^\d{1,9}$/.test(after)) url.searchParams.set("after", after);
  const headers = new Headers({
    authorization: req.headers.get("authorization") ?? "",
  });
  let body: string | undefined;
  if (req.method === "POST") {
    const size = Number(req.headers.get("content-length") ?? Infinity);
    if (
      !Number.isFinite(size) ||
      size >
        (["/api/knowledge", "/api/extract"].includes(pathname)
          ? 4100000
          : 100000)
    )
      return Response.json({ detail: "body_limit" }, { status: 413 });
    headers.set("content-type", "application/json");
    body = await req.text();
  }
  try {
    const upstream = await fetch(url, {
      method: req.method,
      headers,
      body,
      cache: "no-store",
      redirect: "error",
      signal: req.signal,
    });
    return new Response(upstream.body, {
      status: upstream.status,
      headers: {
        "Content-Type":
          upstream.headers.get("content-type") ?? "application/json",
        "Cache-Control": "no-store",
        "X-Accel-Buffering": "no",
        "X-Request-ID": upstream.headers.get("x-request-id") ?? "",
      },
    });
  } catch {
    return Response.json({ detail: "service_unavailable" }, { status: 503 });
  }
}
export { forward as GET, forward as POST };
