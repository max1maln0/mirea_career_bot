import { NextRequest } from "next/server";

function reject(status: number, error: string) {
  return Response.json({ error }, { status, headers: { "Cache-Control": "private, no-store" } });
}

export async function forward(request: NextRequest, resource: "events" | "consultations" | "archive" | "profile" | "vacancies" | "resume" | "schedule" | "letters") {
  const init = request.headers.get("x-telegram-init-data") ?? "";
  const site = request.headers.get("sec-fetch-site");
  if ((site && site !== "same-origin") || request.headers.get("x-mini-app") !== "1" || init.length > 8192) {
    return reject(403, "Нет доступа.");
  }
  if (!init) {
    return reject(401, "Откройте приложение через Telegram.");
  }
  if (request.headers.has("content-encoding")) return reject(415, "Сжатие запросов не поддерживается.");
  const resumeLimit = 4 * Math.ceil(5 * 1024 * 1024 / 3) + 32768;
  const maxSize = resource === "resume" ? resumeLimit : resource === "events" ? 1450000 : 32768;
  const tooLarge = () => reject(413, "Слишком большой запрос.");
  if (Number(request.headers.get("content-length")) > maxSize) return tooLarge();
  if (request.method === "POST" && request.headers.get("content-type")?.split(";")[0] !== "application/json") {
    return reject(415, "Ожидается JSON.");
  }
  const server = process.env.API_HOST === "api" ? "api:8010" : "127.0.0.1:8010";
  const url = new URL("http://" + server + "/" + resource);
  for (const key of ["id", "staff", "period", "revision"]) {
    const values = request.nextUrl.searchParams.getAll(key);
    if (values.length > 1 || values[0] === "") return reject(400, "Некорректный параметр запроса.");
    if (values.length) url.searchParams.set(key, values[0]);
  }
  if (resource === "letters" && request.nextUrl.searchParams.get("section") === "profile") {
    url.searchParams.set("section", "profile");
  }
  // Enforce the same byte budget while streaming, without a second full copy in Node.
  let received = 0;
  try {
    const body = request.method === "POST" ? request.body?.pipeThrough(
      new TransformStream<Uint8Array, Uint8Array>({
        transform(chunk, controller) {
          received += chunk.byteLength;
          if (received > maxSize) {
            controller.error(new RangeError("Request body too large"));
            return;
          }
          controller.enqueue(chunk);
        },
      }),
    ) : undefined;
    const response = await fetch(url, {
      method: request.method,
      redirect: "error",
      headers: { "Content-Type": "application/json", "X-Mini-App": "1", "X-Telegram-Init-Data": init },
      body,
      ...{ duplex: "half" },
      cache: "no-store",
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(resource === "consultations" ? 10000 : 35000)]),
    });
    if (received > maxSize) return tooLarge();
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
    const requestId = response.headers.get("x-request-id") ?? "";
    return new Response(response.body, {
      status: response.status,
      headers: {
        "Content-Type": "application/json",
        "Cache-Control": "private, no-store",
        ...(/^[a-f0-9]{32}$/.test(requestId) ? { "X-Request-ID": requestId } : {}),
      },
    });
  } catch {
    if (received > maxSize) return tooLarge();
    return reject(503, "Сервер недоступен. Попробуйте ещё раз.");
  }
}
