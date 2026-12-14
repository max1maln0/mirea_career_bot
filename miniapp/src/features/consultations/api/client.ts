import type { NewConsultation } from "../model/consultation";
import type { Errors } from "../request/validation";

declare global {
  interface Window {
    careerStartup?: Promise<Response | undefined>;
    Telegram?: { WebApp?: { initData: string; ready: () => void } };
  }
}

export class AccessError extends Error {}

function requestSignal(url: string, signal?: AbortSignal) {
  // Keep the caller's cancellation on older Telegram WebViews.
  if (!AbortSignal.timeout || (signal && !AbortSignal.any)) return signal;
  const timeout = AbortSignal.timeout(url.startsWith("/api/consultations") ? 15000 : 45000);
  return signal ? AbortSignal.any([signal, timeout]) : timeout;
}

export class FormError extends Error {
  constructor(public fields: Errors) {
    super("Проверь данные заявки.");
  }
}

export function encodeResume(file: File) {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1]);
    reader.onerror = reader.onabort = () => reject(new Error("Не удалось прочитать резюме. Выбери файл заново."));
    reader.readAsDataURL(file);
  });
}

export async function resource(url: string, body?: unknown, signal?: AbortSignal) {
  // Consume the startup response once, exclusively for the initial inbox read.
  let initial: Response | undefined;
  if (url === "/api/consultations" && !body && !signal && window.careerStartup) {
    const startup = window.careerStartup;
    delete window.careerStartup;
    initial = await startup;
  }
  const response = initial ?? await fetch(url, {
    method: body ? "POST" : "GET",
    headers: {
      "X-Mini-App": "1",
      "X-Telegram-Init-Data": window.Telegram?.WebApp?.initData ?? "",
      "Content-Type": "application/json",
    },
    body: body ? JSON.stringify(body) : undefined,
    cache: "no-store", signal: requestSignal(url, signal),
  });
  if (!response.ok) {
    const data = await response.clone().json().catch(() => ({}));
    if (response.status === 401 || response.status === 403) throw new AccessError(data.error);
    if (url === "/api/schedule" && response.status === 409 && data.impact) return response;
    if (url === "/api/profile" && response.status === 422 && data.fields && Object.keys(data.fields).length) {
      throw new FormError(data.fields);
    }
    if (response.status !== 422 || !data.fields || (!url.startsWith("/api/consultations?") && !url.startsWith("/api/resume?"))) {
      throw new Error(data.error || "Не удалось выполнить запрос.");
    }
  }
  return response;
}

export async function api<T>(staff?: boolean, body?: unknown, id?: string, attachment?: File): Promise<T> {
  const query = new URLSearchParams();
  if (staff !== undefined) query.set("staff", staff ? "1" : "0");
  if (id) query.set("id", id);
  const response = attachment
    ? await resource("/api/resume?" + query, { ...(body as NewConsultation), resume: await encodeResume(attachment) })
    : await resource("/api/consultations?" + query, body);
  const data = await response.json();
  if (response.status === 422 && !id && data.fields && Object.keys(data.fields).length) {
    throw new FormError(data.fields);
  }
  if (!response.ok) throw new Error(data.error);
  return data;
}
