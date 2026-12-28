"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import type { ProfileData } from "../../letters/model";
import { OpeningScreen } from "@/components/opening-screen";
import { EventsProvider } from "@/features/events/store";
import { usePathname, useRouter } from "next/navigation";
import { AccessError, api, FormError, resource, staffRequest } from "../api/client";
import { moscowNow, type Availability, type Closures, type ScheduleEdit, type ScheduleImpact } from "./availability";
import type { Appointment, Consultation, NewConsultation, StaffSummary } from "./consultation";

export type StudentData = Pick<Consultation, "fullName" | "birthDate" | "email" | "phone" | "institute" | "course" | "group" | "direction">;
type Profile = { version: number; data: StudentData | null; updates: boolean; reminders: boolean };
type Edit = { version: number } & ({ data: StudentData; consent: boolean; career?: ProfileData } | { career: ProfileData; consent: boolean } | { updates: boolean; reminders: boolean });

type Inbox = { channels?: string[]; closures: Closures } & (
  | { role: "student"; items: Consultation[]; profile: Profile; studentRevision?: string }
  | { role: "staff"; items: StaffSummary[]; revision: string }
);

type StudentAction = { action: "cancel" | "accept" } | { action: "times"; intervals: Availability[] };
type StaffAction = { action: "result"; outcome: "conducted" | "no_show"; note: string }
  | { action: "cancel"; reason: string; note?: string } | { action: "link"; link: string } | { action: "confirm" | "offer"; appointment: Appointment };

type StoreValue = { channels: string[]; busy: boolean; closures: Closures } & (
  | {
      role: "student";
      consultations: Consultation[];
      profile: Profile;
      saveProfile: (edit: Edit) => Promise<void>;
      createRequest: (request: NewConsultation, attachment?: File) => Promise<Consultation | undefined>;
      change: (item: Consultation, action: StudentAction) => Promise<boolean>;
    }
  | {
      role: "staff";
      consultations: StaffSummary[];
      inboxRevision: string;
      saveSchedule: (edit: ScheduleEdit) => Promise<ScheduleImpact | undefined>;
      openStaffRequest: (id: string, signal: AbortSignal) => Promise<Consultation | undefined>;
      change: (item: Consultation, action: StaffAction) => Promise<boolean>;
    }
);

const Store = createContext<StoreValue | null>(null);

export function ConsultationProvider({ children }: { children: ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const staff = path === "/staff" || path.startsWith("/staff/");
  const [inbox, setInbox] = useState<Inbox>();
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [busy, setBusy] = useState(false);
  const saving = useRef(false);
  const generation = useRef(0);
  const loading = useRef(false);
  const revision = useRef("");
  const proposalDeadline = useRef("");

  const load = useCallback(async (silent = false) => {
    if (saving.current || loading.current || document.hidden) return;
    loading.current = true;
    const ticket = ++generation.current;
    try {
      const now = moscowNow();
      const expired = proposalDeadline.current && proposalDeadline.current <= now.date + now.time;
      const query = silent && revision.current && !expired ? "?revision=" + encodeURIComponent(revision.current) : "";
      const data: Inbox | { unchanged: true } = await (await resource("/api/consultations" + query)).json();
      if (ticket !== generation.current) return;
      if ("unchanged" in data) {
        // Refresh time-dependent labels even when no records changed.
        setInbox(prev => prev && { ...prev });
      } else {
        revision.current = data.role === "staff" ? data.revision : data.studentRevision ?? "";
        proposalDeadline.current = "";
        if (data.role === "staff") {
          for (const { proposal } of data.items) {
            if (!proposal) continue;
            const start = proposal.date + proposal.from;
            if (!proposalDeadline.current || start < proposalDeadline.current) proposalDeadline.current = start;
          }
        }
        setInbox(data);
      }
      setLoadError("");
      if (!silent) setError("");
    } catch (e) {
      if (ticket !== generation.current) return;
      if (e instanceof AccessError) { revision.current = ""; setInbox(undefined); }
      setLoadError(message(e));
    } finally {
      loading.current = false;
    }
  }, []);

  const wrongRoute = inbox && (inbox.role === "staff") !== staff;
  useEffect(() => {
    if (wrongRoute) router.replace(staff ? "/" : "/staff");
  }, [wrongRoute, router, staff]);

  useEffect(() => {
    if (!window.careerStartup) window.Telegram?.WebApp?.ready();
    void load();
    const refresh = () => void load(true);
    document.addEventListener("visibilitychange", refresh);
    const timer = window.setInterval(refresh, 20000);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [load]);

  async function save<T extends StaffSummary>(send: () => Promise<T>) {
    if (saving.current) return;
    saving.current = true;
    generation.current++;
    setBusy(true);
    setError("");
    try {
      const item = await send();
      setInbox((prev) => {
        if (!prev) return prev;
        if (prev.role === "staff") {
          const rest = prev.items.filter(entry => entry.id !== item.id);
          return { ...prev, items: item.outcome ? rest : [item, ...rest], revision: item.id + ":" + item.version };
        }
        if (!isFullRequest(item)) return prev;
        // The first student record is the most recently submitted request used for autofill.
        const index = prev.items.findIndex(entry => entry.id === item.id);
        const items = index === -1 ? [item, ...prev.items] : prev.items.slice();
        if (index !== -1) items[index] = item;
        return { ...prev, items };
      });
      return item;
    } catch (e) {
      if (e instanceof FormError) throw e;
      if (e instanceof AccessError) { revision.current = ""; setInbox(undefined); }
      setError(message(e));
    } finally {
      saving.current = false;
      setBusy(false);
    }
    void load(true);
  }

  if (!inbox || wrongRoute) {
    return <OpeningScreen error={loadError || error} retry={() => {
      setError(""); setLoadError(""); void load();
    }}/>;
  }

  const common = { busy, closures: inbox.closures, channels: inbox.channels ?? [] };
  const value: StoreValue = inbox.role === "student" ? {
    ...common, role: "student", consultations: inbox.items, profile: inbox.profile,
    saveProfile: async edit => {
      if (saving.current) throw new Error("Сохранение уже выполняется.");
      saving.current = true;
      generation.current++;
      setBusy(true);
      try {
        const profile: Profile = await (await resource("/api/profile", edit)).json();
        setInbox(prev => prev?.role === "student" ? { ...prev, profile } : prev);
      } catch (e) {
        if (e instanceof AccessError) { revision.current = ""; setInbox(undefined); }
        throw e;
      } finally {
        saving.current = false;
        setBusy(false);
      }
    },
    createRequest: (request, attachment) => save(() => api<Consultation>(false, request, undefined, attachment)),
    change: async (item, action) => !!await save(() =>
      api<Consultation>(false, { ...action, version: item.version }, item.id)),
  } : {
    ...common, role: "staff", consultations: inbox.items, inboxRevision: inbox.revision + proposalDeadline.current,
    saveSchedule: async edit => {
      if (saving.current) throw new Error("Сохранение уже выполняется.");
      saving.current = true;
      generation.current++;
      setBusy(true);
      try {
        const response = await resource("/api/schedule", edit);
        if (response.status === 409) return (await response.json()).impact as ScheduleImpact;
        const closures: Closures = await response.json();
        setInbox(prev => prev?.role === "staff" ? { ...prev, closures } : prev);
      } catch (e) {
        if (e instanceof AccessError) { revision.current = ""; setInbox(undefined); }
        throw new Error(message(e));
      } finally {
        saving.current = false;
        setBusy(false);
        void load(true);
      }
    },
    openStaffRequest: async (id, signal) => {
      try {
        const data = await staffRequest(id, signal);
        if (!signal.aborted && path === "/staff/requests/" + id) setError("");
        return data;
      } catch (e) {
        if (signal.aborted) return;
        if (e instanceof AccessError) { revision.current = ""; setInbox(undefined); }
        setError(message(e));
      }
    },
    change: async (item, action) => !!await save(() =>
      api<StaffSummary>(true, { ...action, version: item.version }, item.id)),
  };

  return (
    <Store.Provider value={value}>
      {(loadError || error) && (
        <div className="fixed inset-x-3 top-3 z-40 mx-auto max-w-md rounded-2xl border border-red-200 bg-red-50 p-4 text-sm text-red-900 shadow-md" role="alert">
          {loadError || error}
          <button className="ml-3 min-h-10 font-semibold underline" onClick={() => void load()}>Обновить</button>
          {!loadError && <button className="ml-3 min-h-10" onClick={() => setError("")}>Закрыть</button>}
        </div>
      )}
      <EventsProvider key={inbox.role}>{children}</EventsProvider>
    </Store.Provider>
  );
}

function message(error: unknown) {
  return error instanceof Error && /[а-я]/i.test(error.message)
    ? error.message : "Не удалось связаться с сервером. Проверьте соединение.";
}

function isFullRequest(item: StaffSummary): item is Consultation {
  return "email" in item;
}

export function useStudentConsultations() {
  const value = useContext(Store);
  if (value?.role !== "student") throw new Error("Student view requires a student session.");
  return value;
}

export function useClosures() {
  const store = useContext(Store);
  if (!store) throw new Error("Schedule requires a session.");
  return store.closures;
}

export function useStaffConsultations() {
  const value = useContext(Store);
  if (value?.role !== "staff") throw new Error("Staff view requires a staff session.");
  return value;
}
