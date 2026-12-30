import type { Consultation, NewConsultation } from "../model/consultation";
import type { Errors } from "../request/validation";

declare global {
  interface Window {
    careerStartup?: Promise<Response | undefined>;
    Telegram?: { WebApp?: {
      initData: string;
      ready: () => void;
      isVersionAtLeast?: (version: string) => boolean;
      downloadFile?: (file: { url: string; file_name: string }, callback: (accepted: boolean) => void) => void;
    } };
  }
}

export class AccessError extends Error {}
export class ConflictError extends Error {}
class TemporaryError extends Error {}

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

export async function resource(url: string, body?: unknown, signal?: AbortSignal, nativeDownload = false) {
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
      ...(nativeDownload ? { "X-Native-Download": "1" } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
    cache: "no-store", signal: requestSignal(url, signal),
  });
  if (!response.ok) {
    const data = await response.clone().json().catch(() => ({}));
    if ([408, 500, 502, 503, 504].includes(response.status)) {
      throw new TemporaryError(data.error || "Сервер временно недоступен.");
    }
    if (response.status === 401 || response.status === 403) throw new AccessError(data.error);
    if (url === "/api/schedule" && response.status === 409 && data.impact) return response;
    if (response.status === 409) throw new ConflictError(data.error || "Данные изменились. Обновите список.");
    if (url === "/api/profile" && response.status === 422 && data.fields && Object.keys(data.fields).length) {
      throw new FormError(data.fields);
    }
    if (!body || response.status !== 422 || !data.fields || (!url.startsWith("/api/consultations?") && !url.startsWith("/api/resume?"))) {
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

// Only retry a read of one staff card. Never replay a form submission.
export async function staffRequest(id: string, signal: AbortSignal): Promise<Consultation> {
  const url = "/api/consultations?" + new URLSearchParams({ staff: "1", id });
  for (let attempt = 0; ; attempt++) {
    if (signal.aborted) throw new DOMException("Cancelled", "AbortError");
    const controller = new AbortController();
    const cancel = () => controller.abort();
    signal.addEventListener("abort", cancel, { once: true });
    // Older Telegram WebViews may not support AbortSignal.timeout/any.
    const timer = window.setTimeout(cancel, 15000);
    try {
      const response = await resource(url, undefined, controller.signal);
      return await response.json();
    } catch (error) {
      const temporary = controller.signal.aborted || error instanceof TypeError ||
        error instanceof TemporaryError || (error instanceof DOMException && error.name === "TimeoutError");
      if (signal.aborted || attempt || !temporary) throw error;
    } finally {
      clearTimeout(timer);
      signal.removeEventListener("abort", cancel);
    }
    await new Promise(resolve => window.setTimeout(resolve, 600));
  }
}
