import { NextRequest } from "next/server";

function reject(status: number, error: string) {
  return Response.json({ error }, { status, headers: { "Cache-Control": "private, no-store" } });
}

async function proxy(request: NextRequest) {
  const host = request.headers.get("host") ?? "";
  const init = request.headers.get("x-telegram-init-data") ?? "";
  const demo = process.env.NODE_ENV === "development" && !init &&
    /^(localhost|127\.0\.0\.1)(:\d+)?$/.test(host);
  const site = request.headers.get("sec-fetch-site");
  if ((site && site !== "same-origin") || request.headers.get("x-mini-app") !== "1" ||
      (demo && site !== "same-origin")) {
    return reject(403, "Нет доступа.");
  }
  if (init.length > 8192 || (process.env.NODE_ENV === "development" && !demo)) {
    return reject(403, "Нет доступа.");
  }
  if (!demo && !init) {
    return reject(401, "Откройте приложение через Telegram.");
  }
  if (request.headers.has("content-encoding")) return reject(415, "Сжатие запросов не поддерживается.");
  if (Number(request.headers.get("content-length")) > 32768) return reject(413, "Слишком большой запрос.");
  if (request.method === "POST" && request.headers.get("content-type")?.split(";")[0] !== "application/json") {
    return reject(415, "Ожидается JSON.");
  }
  const url = new URL("http://127.0.0.1:" + (demo ? "8011" : "8010") + "/consultations");
  for (const key of ["id", "staff"]) {
    const values = request.nextUrl.searchParams.getAll(key);
    if (values.length > 1 || values[0] === "") return reject(400, "Некорректный параметр запроса.");
    if (values.length) url.searchParams.set(key, values[0]);
  }
  try {
    const response = await fetch(url, {
      method: request.method,
      redirect: "error",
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
    return reject(503, "Сервер недоступен. Попробуйте ещё раз.");
  }
}

export { proxy as GET, proxy as POST };
