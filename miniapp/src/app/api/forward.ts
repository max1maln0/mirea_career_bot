import { NextRequest } from "next/server";

function reject(status: number, error: string) {
  return Response.json({ error }, { status, headers: { "Cache-Control": "private, no-store" } });
}

export async function forward(request: NextRequest, resource: "events" | "consultations" | "archive" | "profile" | "vacancies" | "resume" | "schedule") {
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
  const resumeLimit = 4 * Math.ceil(5 * 1024 * 1024 / 3) + 32768;
  const maxSize = resource === "resume" ? resumeLimit : resource === "events" ? 1450000 : 32768;
  if (Number(request.headers.get("content-length")) > maxSize) return reject(413, "Слишком большой запрос.");
  if (request.method === "POST" && request.headers.get("content-type")?.split(";")[0] !== "application/json") {
    return reject(415, "Ожидается JSON.");
  }
  const url = new URL("http://127.0.0.1:" + (demo ? "8011" : "8010") + "/" + resource);
  for (const key of ["id", "staff", "period", "revision"]) {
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
      signal: AbortSignal.timeout(resource === "consultations" ? 10000 : 35000),
    });
    const type = response.headers.get("content-type") ?? "";
    if (response.ok && ((resource === "archive" && type === "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet") ||
        (resource === "resume" && type === "application/pdf") ||
        (resource === "events" && type === "image/webp"))) {
      return new Response(response.body, { headers: {
        "Content-Type": type, "Cache-Control": "private, no-store",
        ...(resource === "resume" ? { "Content-Disposition": "attachment; filename=resume.pdf",
          "Content-Security-Policy": "sandbox", "X-Content-Type-Options": "nosniff" } : {}),
        ...(resource === "archive" ? { "Content-Disposition": "attachment; filename=consultations.xlsx" } : {}),
      } });
    }
    if (!type.includes("application/json")) throw new Error();
    return new Response(response.body, {
      status: response.status, headers: { "Content-Type": "application/json", "Cache-Control": "private, no-store" },
    });
  } catch {
    return reject(503, "Сервер недоступен. Попробуйте ещё раз.");
  }
}
