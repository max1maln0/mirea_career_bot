import { useCallback, useEffect, useRef, useState } from "react";
import { resource } from "../consultations/api/client";

export const styles = { business: "Деловой", natural: "Естественный", short: "Краткий" };
export type Style = keyof typeof styles;
export type Opening = { title: string; company: string; description: string };
export type Facts = { education: string; skills: string; experience: string };
export type Background = Facts & { noExperience: boolean };
export type ProfileData = Background & { version: number };
export type AiProvider = { id: string; name: string; host: string };
export type Summary = { id: string; version: number; title: string; company: string; updated: string };
export type Catalog = {
  letters: Summary[];
  resumes: { id: string; title: string; date: string }[];
  education: string;
  profile: ProfileData;
  cloud: boolean;
  ai?: AiProvider | null;
};
export type Letter = Pick<Summary, "title" | "company"> & { style: Style; text: string };
export type Generated = Letter & { source: "local" | "cloud"; ai?: AiProvider | null };
export type Saved = Letter & Summary;

// Older API versions may advertise cloud support without identifying the recipient.
export function availableAi(catalog?: Catalog) {
  const ai = catalog?.ai;
  return catalog?.cloud && ai?.id && ai.name && ai.host ? ai : null;
}

// A cleared profile still has a revision so stale edits cannot restore old data.
export function hasBackground(data: Background) {
  return !!(data.education.trim() || data.skills.trim() || data.experience.trim() || data.noExperience);
}

export function message(e: unknown) {
  return e instanceof Error && /[а-я]/i.test(e.message)
    ? e.message : "Не удалось связаться с сервером. Проверь соединение и попробуй ещё раз.";
}

// A read can be retried. Never repeat a generation, save or deletion automatically.
export function useRead<T>(url: string, action?: "open", id?: string) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const retry = useCallback(() => setAttempt(n => n + 1), []);
  useEffect(() => {
    const controller = new AbortController();
    setError("");
    setData(undefined);
    void resource(url, action ? { action, id } : undefined, controller.signal)
      .then(response => response.json())
      .then(value => { if (!controller.signal.aborted) setData(value); })
      .catch(e => { if (!controller.signal.aborted) setError(message(e)); });
    return () => controller.abort();
  }, [url, action, id, attempt]);
  return { data, error, retry };
}

export function useAction() {
  const pending = useRef<AbortController | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => () => pending.current?.abort(), []);
  async function send<T>(body: object, success: (value: T) => void) {
    if (pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    setError("");
    setBusy(true);
    try {
      const data = await (await resource("/api/letters", body, controller.signal)).json();
      if (!controller.signal.aborted) success(data);
    } catch (e) {
      if (!controller.signal.aborted) setError(message(e));
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  return { send, busy, error, clear: () => setError("") };
}
