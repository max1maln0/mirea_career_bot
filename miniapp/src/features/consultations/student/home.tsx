"use client";

import { CalendarPlus, GraduationCap } from "lucide-react";
import { StudentLink } from "@/components/student-link";
import { Upcoming } from "@/features/events/calendar";
import { Team } from "./team";
import { ConsultationList, ConsultationTicket } from "../ui/consultation-cards";
import { isPastMeeting, sortConsultations } from "../model/consultation";
import { useStudentConsultations } from "../model/provider";

export function HomeScreen() {
  const { consultations, demo } = useStudentConsultations();
  const active = sortConsultations(consultations.filter((item) => item.status !== "cancelled" && !isPastMeeting(item)));
  const featured = active.find((item) => item.status === "needs_reply")
    ?? active.find((item) => item.status === "scheduled");
  const rest = active.filter(({ id }) => id !== featured?.id).slice(0, 2);

  return (
    <main className="space-y-6">
      <header className="flex items-center gap-2.5 text-sm font-semibold text-brand-deep">
        <span className="grid size-10 place-items-center rounded-2xl bg-brand-soft">
          <GraduationCap className="size-6" aria-hidden="true" />
        </span>
        Карьера РТУ МИРЭА
        {demo && <span className="ml-auto rounded-lg bg-attention-soft px-2 py-1 text-xs text-attention">Тест</span>}
      </header>

      {featured ? (
        <section className="space-y-4">
          <h1 className="text-3xl font-bold tracking-tight">
            {featured.status === "needs_reply" ? "Ждём твоего ответа" : "Ближайшая встреча"}
          </h1>
          <ConsultationTicket consultation={featured} />
        </section>
      ) : (
        <div>
          <p className="mb-2 text-sm font-semibold text-brand">Привет!</p>
          <h1 className="text-[clamp(2.25rem,10vw,3.125rem)] leading-[1.03] font-bold tracking-[-0.045em] [text-wrap:balance]">
            Карьерная консультация
          </h1>
          <p className="mt-3 max-w-[35ch] leading-relaxed text-muted">
            Разбери резюме, подготовься к собеседованию или обсуди, с чего начать карьеру.
          </p>
        </div>
      )}

      <StudentLink href="/request" className="flex min-h-14 items-center justify-center gap-2 rounded-2xl bg-brand px-4 text-lg font-semibold text-white hover:bg-brand-deep">
        <CalendarPlus className="size-5" aria-hidden="true" />
        {active.length ? "Новая заявка" : "Подать заявку"}
      </StudentLink>

      {rest.length > 0 ? (
        <section aria-labelledby="consultations-heading" className="space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h2 id="consultations-heading" className="text-xl font-semibold tracking-tight">Мои консультации</h2>
            <StudentLink href="/consultations" className="shrink-0 text-sm font-semibold text-brand-deep underline underline-offset-4">Все заявки</StudentLink>
          </div>
          <ConsultationList consultations={rest} />
        </section>
      ) : !featured && (
        <section className="space-y-4 rounded-3xl border border-line bg-surface p-5">
          <h2 className="text-xl font-semibold tracking-tight">Как проходит запись</h2>
          <ol className="space-y-3">
            {["Выбери тему и формат встречи.", "Предложи время минимум в два разных рабочих дня.",
              "Загляни в «Консультации». Там появится ответ специалиста."].map((text, i) => (
              <li className="flex items-start gap-3 text-sm leading-6 text-muted" key={text}>
                <span className="grid size-6 shrink-0 place-items-center rounded-full bg-brand-soft text-xs font-bold text-brand-deep">{i + 1}</span>
                {text}
              </li>
            ))}
          </ol>
        </section>
      )}
      {active.length > 0 && <p className="text-sm text-muted">Время указано по Москве.</p>}
      <Upcoming />
      <Team />
    </main>
  );
}
