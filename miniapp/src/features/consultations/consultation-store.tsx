"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { intervalError, maxIntervals, type Availability } from "./availability";
import type { Consultation, NewConsultation } from "./consultation";
import { createDemoConsultations } from "./demo-data";

const storageKey = "mirea-career:demo-consultations:v1";

type ConsultationStore = {
  consultations: Consultation[];
  ready: boolean;
  createRequest: (request: NewConsultation) => string;
  acceptProposal: (id: string) => void;
  proposeTimes: (id: string, times: Availability[]) => void;
  cancelRequest: (id: string) => void;
};

const Store = createContext<ConsultationStore | null>(null);

export function ConsultationProvider({ children }: { children: ReactNode }) {
  const [consultations, setConsultations] = useState<Consultation[]>([]);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let initial = createDemoConsultations();
    try {
      const stored = window.localStorage.getItem(storageKey);
      const parsed = stored ? JSON.parse(stored) : null;
      if (Array.isArray(parsed) && parsed.every((item) =>
        item && typeof item.id === "string" && typeof item.topic === "string" && Array.isArray(item.intervals)
      )) initial = parsed;
    } catch {
      // The demo works in memory if the browser blocks storage.
    }
    setConsultations(initial);
    setReady(true);
  }, []);

  useEffect(() => {
    if (!ready) return;
    try {
      window.localStorage.setItem(storageKey, JSON.stringify(consultations));
    } catch {
      // Storage is optional for this demo.
    }
  }, [consultations, ready]);

  function createRequest(request: NewConsultation) {
    const id = crypto.randomUUID();
    setConsultations((current) => [{ ...request, id, status: "in_review" }, ...current]);
    return id;
  }

  function update(id: string, change: (item: Consultation) => Consultation) {
    setConsultations((current) => current.map((item) => item.id === id ? change(item) : item));
  }

  function acceptProposal(id: string) {
    update(id, (item) => {
      if (item.status !== "needs_reply" || !item.proposal || intervalError(item.proposal, [])) return item;
      return { ...item, status: "scheduled", meeting: item.proposal, proposal: undefined };
    });
  }

  function proposeTimes(id: string, times: Availability[]) {
    if (!times.length || times.length > maxIntervals || times.some((time, index) =>
      intervalError(time, times.filter((_, other) => index !== other))
    )) return;
    update(id, (item) => {
      if (item.status === "cancelled") return item;
      if (item.status === "scheduled") return { ...item, rescheduleOptions: times };
      return { ...item, status: "in_review", intervals: times, proposal: undefined };
    });
  }

  function cancelRequest(id: string) {
    update(id, (item) => ({
      ...item, status: "cancelled", proposal: undefined, meeting: undefined, rescheduleOptions: undefined,
    }));
  }

  return (
    <Store.Provider value={{ consultations, ready, createRequest, acceptProposal, proposeTimes, cancelRequest }}>
      {children}
    </Store.Provider>
  );
}

export function useConsultations() {
  const value = useContext(Store);
  if (!value) throw new Error("ConsultationProvider is missing.");
  return value;
}
