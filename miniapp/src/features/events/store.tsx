"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { usePathname } from "next/navigation";
import { resource } from "../consultations/api/client";

export type CareerEvent = {
  id: string; version: number; title: string; description: string;
  date: string; time: string; place: string; url: string; published: boolean; hasPhoto: boolean;
};
export type Draft = Omit<CareerEvent, "hasPhoto"> & { photo?: string | null };

type Calendar = {
  items: CareerEvent[]; error: string; loaded: boolean;
  loadCover: (id: string, version: number, signal: AbortSignal, retry: boolean) => Promise<Blob>;
  reload: () => void; save: (event: Draft) => Promise<void>;
};

const Context = createContext<Calendar | null>(null);
const sorted = (items: CareerEvent[]) => items.sort((a, b) => (a.date + a.time).localeCompare(b.date + b.time));

export function EventsProvider({ children }: { children: ReactNode }) {
  const path = usePathname();
  const active = path === "/" || path === "/events" || path === "/staff/calendar";
  const [items, setItems] = useState<CareerEvent[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState("");
  const revision = useRef(0);
  const loading = useRef(false);

  // Cache only within this authenticated session. Never put private covers in browser storage.
  const covers = useRef(new Map<string, Blob>());
  const loadCover = useCallback(async (id: string, version: number, signal: AbortSignal, retry: boolean) => {
    const key = id + ":" + version;
    const cache = covers.current;
    const hit = cache.get(key);
    if (hit && !retry) return hit;
    const response = await resource("/api/events?id=" + encodeURIComponent(id), undefined, signal);
    const blob = await response.blob();
    if (blob.type !== "image/webp" || !blob.size) throw new Error("Не удалось загрузить афишу.");
    if (!signal.aborted) {
      if (cache.size >= 8) cache.delete(cache.keys().next().value!);
      cache.set(key, blob);
    }
    return blob;
  }, []);

  const reload = useCallback(async () => {
    if (document.hidden || loading.current) return;
    loading.current = true;
    const ticket = revision.current;
    try {
      const next: CareerEvent[] = await (await resource("/api/events")).json();
      if (revision.current === ticket) {
        setItems(previous => previous.length === next.length && previous.every((item, index) =>
          item.id === next[index].id && item.version === next[index].version
        ) ? previous : next);
        setError("");
      }
    } catch {
      if (revision.current === ticket) setError("Не удалось обновить календарь.");
    } finally {
      setLoaded(true);
      loading.current = false;
    }
  }, []);

  useEffect(() => {
    if (!active) return;
    void reload();
    const timer = window.setInterval(reload, 30000);
    document.addEventListener("visibilitychange", reload);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", reload);
    };
  }, [active, reload]);

  async function save(event: Draft) {
    const item: CareerEvent = await (await resource("/api/events", event)).json();
    revision.current++;
    setItems((old) => sorted([...old.filter((entry) => entry.id !== item.id), item]));
    setError("");
  }

  return <Context.Provider value={{ items, loaded, error, reload, save, loadCover }}>{children}</Context.Provider>;
}

export function useEvents() {
  const context = useContext(Context);
  if (!context) throw new Error("Missing calendar");
  return context;
}
