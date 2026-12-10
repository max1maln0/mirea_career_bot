"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";
import type { Errors } from "./request-validation";
import type { Availability } from "./availability";
import type { Appointment, Consultation, NewConsultation } from "./consultation";

type Inbox = { items: Consultation[]; role: "student" | "staff"; demo: boolean };
type Action = { action: "cancel" | "accept" }
  | { action: "times"; intervals: Availability[] }
  | { action: "confirm" | "offer"; appointment: Appointment };

type ConsultationStore = {
  consultations: Consultation[];
  ready: boolean;
  demo: boolean;
  busy: boolean;
  openStaffRequest: (id: string) => Promise<Consultation | undefined>;
  createRequest: (request: NewConsultation) => Promise<Consultation | undefined>;
  change: (item: Consultation, action: Action) => Promise<boolean>;
};

declare global {
  interface Window {
    Telegram?: { WebApp?: { initData: string; ready: () => void } };
  }
}

const Store = createContext<ConsultationStore | null>(null);

class AccessError extends Error {}

export class FormError extends Error {
  constructor(public fields: Errors) {
    super("Проверь данные заявки.");
  }
}

async function api<T>(staff?: boolean, body?: unknown, id?: string): Promise<T> {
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

export function ConsultationProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const staff = usePathname() === "/staff";
  const [inbox, setInbox] = useState<Inbox>();
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [busy, setBusy] = useState(false);
  const saving = useRef(false);
  const generation = useRef(0);

  const load = useCallback(async (silent = false) => {
    if (saving.current || document.hidden) return;
    const ticket = ++generation.current;
    try {
      const data = await api<Inbox>();
      if (ticket !== generation.current) return;
      setInbox(data);
      setLoadError("");
      if (!silent) setError("");
    } catch (e) {
      if (ticket !== generation.current) return;
      if (e instanceof AccessError) setInbox(undefined);
      setLoadError(message(e));
    }
  }, []);

  const wrongRoute = inbox && (inbox.role === "staff") !== staff;
  useEffect(() => {
    if (wrongRoute) router.replace(staff ? "/" : "/staff");
  }, [wrongRoute, router, staff]);

  useEffect(() => {
    window.Telegram?.WebApp?.ready();
    void load();
    const refresh = () => void load(true);
    document.addEventListener("visibilitychange", refresh);
    const timer = window.setInterval(refresh, 20000);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [load]);

  async function save(body: unknown, id?: string) {
    if (saving.current) return;
    saving.current = true;
    generation.current++;
    setBusy(true);
    setError("");
    try {
      const item = await api<Consultation>(staff, body, id);
      setInbox((prev) => prev && ({
        ...prev, items: [item, ...prev.items.filter((entry) => entry.id !== item.id)],
      }));
      return item;
    } catch (e) {
      if (e instanceof FormError) throw e;
      if (e instanceof AccessError) setInbox(undefined);
      setError(message(e));
    } finally {
      saving.current = false;
      setBusy(false);
    }
    void load(true);
  }

  if (!inbox || wrongRoute) {
    const problem = loadError || error;
    return (
      <main className="mx-auto grid min-h-dvh max-w-md content-center gap-4 px-6 text-center">
        <h1 className="text-2xl font-bold">Карьера РТУ МИРЭА</h1>
        {problem ? (
          <>
            <p role="alert" className="text-muted">{problem}</p>
            <button className="min-h-12 rounded-xl bg-brand font-semibold text-white" onClick={() => void load()}>
              Повторить
            </button>
          </>
        ) : <p role="status" className="text-muted">Открываем личный кабинет…</p>}
      </main>
    );
  }

  return (
    <Store.Provider value={{
      consultations: inbox?.items ?? [], ready: !!inbox, busy,
      demo: inbox.demo,
      openStaffRequest: async (id) => {
        try {
          return await api<Consultation>(true, undefined, id);
        } catch (e) {
          if (e instanceof AccessError) setInbox(undefined);
          setError(message(e));
        }
      },
      createRequest: (request) => save(request),
      change: async (item, action) => !!await save({ ...action, version: item.version }, item.id),
    }}>
      {(loadError || error) && (
        <div className="fixed inset-x-3 top-3 z-40 mx-auto max-w-md rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-900 shadow-md" role="alert">
          {loadError || error}
          <button className="ml-3 min-h-10 font-semibold underline" onClick={() => void load()}>Обновить</button>
          {inbox && !loadError && <button className="ml-3 min-h-10" onClick={() => setError("")}>Закрыть</button>}
        </div>
      )}
      {children}
    </Store.Provider>
  );
}

function message(error: unknown) {
  return error instanceof Error && /[а-я]/i.test(error.message)
    ? error.message : "Не удалось связаться с сервером. Проверьте соединение.";
}

export function useConsultations() {
  const value = useContext(Store);
  if (!value) throw new Error("ConsultationProvider is missing.");
  return value;
}
