import { NextRequest } from "next/server";

async function proxy(request: NextRequest) {
  const host = request.headers.get("host") ?? "";
  const init = request.headers.get("x-telegram-init-data") ?? "";
  const demo = process.env.NODE_ENV === "development" && !init &&
    /^(localhost|127\.0\.0\.1)(:\d+)?$/.test(host);
  const site = request.headers.get("sec-fetch-site");
  if ((site && site !== "same-origin") || request.headers.get("x-mini-app") !== "1" ||
      (demo && site !== "same-origin")) {
    return Response.json({ error: "Нет доступа." }, { status: 403 });
  }
  if (!demo && !init) {
    return Response.json({ error: "Откройте приложение через Telegram." }, { status: 401 });
  }
  if (request.method === "POST" && request.headers.get("content-type")?.split(";")[0] !== "application/json") {
    return Response.json({ error: "Ожидается JSON." }, { status: 415 });
  }
  const url = new URL("http://127.0.0.1:" + (demo ? "8011" : "8010") + "/consultations");
  for (const key of ["id", "staff"]) {
    const value = request.nextUrl.searchParams.get(key);
    if (value) url.searchParams.set(key, value);
  }
  try {
    const response = await fetch(url, {
      method: request.method,
      headers: { "Content-Type": "application/json", "X-Mini-App": "1", "X-Telegram-Init-Data": init },
      body: request.method === "POST" ? request.body : undefined,
      ...{ duplex: "half" },
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    });
    if (!response.headers.get("content-type")?.includes("application/json")) throw new Error();
    return Response.json(await response.json(), {
      status: response.status, headers: { "Cache-Control": "private, no-store" },
    });
  } catch {
    return Response.json({ error: "Сервер недоступен. Попробуйте ещё раз." }, { status: 503 });
  }
}

export { proxy as GET, proxy as POST };
