"use client";

import Link from "next/link";
import { CalendarPlus } from "lucide-react";
import { ConsultationList } from "./consultation-cards";
import { isPastMeeting, sortConsultations } from "./consultation";
import { useConsultations } from "./consultation-store";

export function ConsultationsScreen() {
  const { consultations, ready } = useConsultations();
  const active = sortConsultations(consultations.filter((item) => item.status !== "cancelled" && !isPastMeeting(item)));
  const past = consultations.filter(isPastMeeting);
  const cancelled = consultations.filter((item) => item.status === "cancelled");

  return (
    <main className="space-y-6">
      <header className="space-y-3">
        <h1 className="text-4xl font-bold tracking-[-0.045em]">Мои консультации</h1>
        <Link href="/request" className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-brand-soft px-3 font-semibold text-brand-deep hover:bg-line">
          <CalendarPlus className="size-5" aria-hidden="true" /> Новая заявка
        </Link>
      </header>

      {ready ? (
        <>
          <section aria-labelledby="active-heading" className="space-y-3">
            <h2 id="active-heading" className="text-xl font-semibold">Активные</h2>
            <ConsultationList consultations={active} />
          </section>
          {past.length > 0 && (
            <section className="space-y-3">
              <h2 className="text-xl font-semibold">Прошедшие</h2>
              <ConsultationList consultations={past} />
            </section>
          )}
          {cancelled.length > 0 && (
            <section aria-labelledby="cancelled-heading" className="space-y-3">
              <h2 id="cancelled-heading" className="text-xl font-semibold">Отменённые</h2>
              <ConsultationList consultations={cancelled} />
            </section>
          )}
          <p className="text-sm text-muted">Время указано по Москве.</p>
        </>
      ) : <p role="status" className="text-muted">Загружаем консультации…</p>}
    </main>
  );
}
