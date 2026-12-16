import { randomBytes } from "node:crypto";
import type { NextRequest } from "next/server";
import { forward } from "../forward";

const mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
const lifetime = 90_000;
const maxBytes = 32 * 1024 * 1024;
const privateHeaders = { "Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer" };

// Telegram's native downloader cannot set the Mini App authentication headers.
// Only an authenticated staff export can mint a single-use URL. Single web process.
const files = new Map<string, { bytes: ArrayBuffer; expires: number }>();

export async function POST(request: NextRequest) {
  const response = await forward(request, "archive");
  if (request.headers.get("x-native-download") !== "1" || !response.ok ||
      response.headers.get("content-type") !== mime) return response;

  const bytes = await response.arrayBuffer();
  let used = 0;
  for (const file of files.values()) used += file.bytes.byteLength;
  if (!bytes.byteLength || files.size >= 16 || used + bytes.byteLength > maxBytes) {
    return Response.json({ error: "Загрузка временно недоступна. Повторите через минуту или получите файл в чате." },
      { status: 503, headers: privateHeaders });
  }
  const ticket = randomBytes(32).toString("hex");
  files.set(ticket, { bytes, expires: Date.now() + lifetime });
  setTimeout(() => files.delete(ticket), lifetime).unref();
  return Response.json({ ticket }, { headers: privateHeaders });
}

export function GET(request: NextRequest) {
  const ticket = request.nextUrl.searchParams.get("ticket");
  if (ticket === null) return forward(request, "archive");
  const file = files.get(ticket);
  if (!file || Date.now() >= file.expires) return new Response(null, { status: 410, headers: privateHeaders });
  const head = request.method === "HEAD";
  if (!head) files.delete(ticket);
  return new Response(head ? null : file.bytes, { headers: {
    ...privateHeaders,
    "Content-Type": mime,
    "Content-Length": String(file.bytes.byteLength),
    "Content-Disposition": 'attachment; filename="consultations.xlsx"',
    "Access-Control-Allow-Origin": "https://web.telegram.org",
    "X-Content-Type-Options": "nosniff",
  } });
}

export function HEAD(request: NextRequest) {
  if (!request.nextUrl.searchParams.has("ticket")) return new Response(null, { status: 405 });
  return GET(request);
}
