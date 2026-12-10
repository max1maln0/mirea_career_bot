"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { resource } from "../consultations/api/client";

export type CareerEvent = {
  id: string; version: number; title: string; description: string;
  date: string; time: string; place: string; url: string; published: boolean; hasPhoto: boolean;
};
export type Draft = Omit<CareerEvent, "hasPhoto"> & { photo?: string | null };

type Calendar = {
  items: CareerEvent[]; error: string; loaded: boolean;
  reload: () => void; save: (event: Draft) => Promise<void>;
};

const Context = createContext<Calendar | null>(null);
const sorted = (items: CareerEvent[]) => items.sort((a, b) => (a.date + a.time).localeCompare(b.date + b.time));

export function EventsProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<CareerEvent[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState("");
  const revision = useRef(0);
  const loading = useRef(false);

  const reload = useCallback(async () => {
    if (document.hidden || loading.current) return;
    loading.current = true;
    const ticket = revision.current;
    try {
      const next: CareerEvent[] = await (await resource("/api/events")).json();
      if (revision.current === ticket) {
        setItems(next);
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
    void reload();
    const timer = window.setInterval(reload, 30000);
    document.addEventListener("visibilitychange", reload);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", reload);
    };
  }, [reload]);

  async function save(event: Draft) {
    const item: CareerEvent = await (await resource("/api/events", event)).json();
    revision.current++;
    setItems((old) => sorted([...old.filter((entry) => entry.id !== item.id), item]));
    setError("");
  }

  return <Context.Provider value={{ items, loaded, error, reload, save }}>{children}</Context.Provider>;
}

export function useEvents() {
  const context = useContext(Context);
  if (!context) throw new Error("Missing calendar");
  return context;
}
