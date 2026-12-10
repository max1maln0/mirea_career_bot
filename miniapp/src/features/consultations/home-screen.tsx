"use client";

import { CalendarPlus, GraduationCap } from "lucide-react";
import Link from "next/link";
import { ConsultationList, ConsultationTicket } from "./consultation-cards";
import { sortConsultations } from "./consultation";
import { useConsultations } from "./consultation-store";

export function HomeScreen() {
  const { consultations, ready, demo, canManage } = useConsultations();
  const active = sortConsultations(consultations.filter((item) => item.status !== "cancelled"));
  const featured = active.find((item) => item.status === "needs_reply")
    ?? active.find((item) => item.status === "scheduled");
  const rest = active.filter(({ id }) => id !== featured?.id).slice(0, 2);

  return (
    <main className="space-y-8">
      <header className="space-y-5">
        <div className="flex items-center gap-2.5 text-sm font-semibold text-brand-deep">
          <span className="grid size-9 place-items-center rounded-xl bg-brand-soft">
            <GraduationCap className="size-5" aria-hidden="true" />
          </span>
          Карьера РТУ МИРЭА
        </div>

        <div>
          <p className="mb-2 text-sm font-semibold text-brand">Привет!</p>
          <h1 className="text-[clamp(2.25rem,10vw,3.125rem)] leading-[1.03] font-bold tracking-[-0.045em] [text-wrap:balance]">
            Карьерная консультация
          </h1>
          <p className="mt-3 max-w-[35ch] leading-relaxed text-muted">
            Разбери резюме, подготовься к собеседованию или обсуди, с чего начать карьеру.
          </p>
        </div>

        <Link href="/request" className="flex min-h-14 w-full items-center justify-center gap-2 rounded-2xl bg-brand px-4 text-lg font-semibold text-white hover:bg-brand-deep">
          <CalendarPlus className="size-5" aria-hidden="true" />
          Подать заявку
        </Link>
      </header>

      {canManage && (
        <Link href="/staff" className="flex min-h-12 items-center justify-between rounded-2xl border border-line bg-surface px-4 font-semibold text-brand-deep">
          Кабинет сотрудника <span aria-hidden="true">→</span>
        </Link>
      )}
      {demo && <p className="text-sm text-muted">Тестовая база на этом компьютере. Используй вымышленные данные.</p>}
      {featured && (
        <section aria-labelledby="featured-heading" className="space-y-3">
          <h2 id="featured-heading" className="text-xl font-semibold tracking-tight">
            {featured.status === "needs_reply" ? "Требует внимания" : "Ближайшая встреча"}
          </h2>
          <ConsultationTicket consultation={featured} />
        </section>
      )}

      <section aria-labelledby="consultations-heading" className="space-y-3">
        <div className="flex items-center justify-between gap-2">
          <h2 id="consultations-heading" className="text-xl font-semibold tracking-tight">Мои консультации</h2>
          <Link href="/consultations" className="shrink-0 text-sm font-semibold text-brand-deep underline underline-offset-4">Все заявки</Link>
        </div>
        {ready ? <ConsultationList consultations={rest} /> : <p role="status" className="text-muted">Загружаем консультации…</p>}
        <p className="text-sm text-muted">Время указано по Москве.</p>
      </section>
    </main>
  );
}
