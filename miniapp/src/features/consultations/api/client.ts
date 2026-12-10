import type { NewConsultation } from "../model/consultation";

declare global {
  interface Window {
    Telegram?: { WebApp?: { initData: string; ready: () => void } };
  }
}

export class AccessError extends Error {}

export class FormError extends Error {
  constructor(public fields: Partial<Record<keyof NewConsultation, string>>) {
    super("Проверь данные заявки.");
  }
}

export async function api<T>(staff?: boolean, body?: unknown, id?: string): Promise<T> {
  const query = new URLSearchParams();
  if (staff !== undefined) query.set("staff", staff ? "1" : "0");
  if (id) query.set("id", id);
  const response = await fetch("/api/consultations?" + query, {
    method: body ? "POST" : "GET",
    headers: {
      "X-Mini-App": "1",
      "X-Telegram-Init-Data": window.Telegram?.WebApp?.initData ?? "",
      "Content-Type": "application/json",
    },
    body: body ? JSON.stringify(body) : undefined,
    cache: "no-store",
  });
  const data = await response.json();
  if (response.status === 401 || response.status === 403) throw new AccessError(data.error);
  if (response.status === 422 && !id && data.fields && Object.keys(data.fields).length) {
    throw new FormError(data.fields);
  }
  if (!response.ok) throw new Error(data.error);
  return data;
}
