"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { usePathname } from "next/navigation";
import { resource } from "../consultations/api/client";
import { CoverCache } from "./cover-cache";

export type CareerEvent = {
  id: string; version: number; title: string; description: string;
  date: string; time: string; place: string; placeDetail?: string; url: string; published: boolean; hasPhoto: boolean;
};
export type Draft = Omit<CareerEvent, "hasPhoto"> & { photo?: string | null };
type EventList = { unchanged: true } | { revision: string; items: CareerEvent[] };

type Calendar = {
  items: CareerEvent[]; error: string; loaded: boolean;
  loadCover: (id: string, version: number, signal: AbortSignal, retry: boolean) => Promise<Blob>;
  reload: () => void; refreshConflict: (id: string) => Promise<void>; save: (event: Draft) => Promise<void>;
};

const Context = createContext<Calendar | null>(null);
const sorted = (items: CareerEvent[]) => items.sort((a, b) => (a.date + a.time).localeCompare(b.date + b.time));

export function EventsProvider({ children }: { children: ReactNode }) {
  const path = usePathname();
  const active = path === "/" || path === "/events" || path === "/staff/calendar";
  const [items, setItems] = useState<CareerEvent[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState("");
  const generation = useRef(0);
  const revision = useRef("initial");
  const loading = useRef(false);

  const [covers] = useState(() => new CoverCache());
  useEffect(() => covers.retain(items), [covers, items]);

  const refresh = useCallback(async (staleId?: string) => {
    if (staleId) {
      // Supersede any poll started before the conflict. Do not let the calendar
      // reopen a stale card if the fresh read fails.
      revision.current = "initial";
      setItems(rows => rows.filter(row => row.id !== staleId));
    } else if (document.hidden || loading.current) return;
    loading.current = true;
    const ticket = ++generation.current;
    try {
      const response = await resource("/api/events?revision=" + encodeURIComponent(revision.current));
      const next: EventList | CareerEvent[] = await response.json();
      if (generation.current === ticket) {
        if (Array.isArray(next)) {
          setItems(next);
        } else if (!("unchanged" in next)) {
          revision.current = next.revision;
          setItems(next.items);
        }
        setError("");
      }
    } catch {
      if (generation.current === ticket) setError("Не удалось обновить календарь.");
    } finally {
      if (ticket === generation.current) {
        setLoaded(true);
        loading.current = false;
      }
    }
  }, []);
  const reload = useCallback(() => { void refresh(); }, [refresh]);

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
    generation.current++;
    loading.current = false;
    setLoaded(true);
    revision.current = "initial";
    setItems((old) => sorted([...old.filter((entry) => entry.id !== item.id), item]));
    setError("");
  }

  return <Context.Provider value={{ items, loaded, error, reload, refreshConflict: refresh, save, loadCover: covers.load }}>{children}</Context.Provider>;
}

export function useEvents() {
  const context = useContext(Context);
  if (!context) throw new Error("Missing calendar");
  return context;
}
