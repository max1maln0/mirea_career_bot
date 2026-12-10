"use client";

import { CalendarPlus, CircleHelp } from "lucide-react";
import { useState } from "react";
import { StudentLink } from "@/components/student-link";
import { ConsultationList } from "../ui/consultation-cards";
import { isPastMeeting, sortConsultations } from "../model/consultation";
import { useStudentConsultations } from "../model/provider";
import { Team } from "./team";
import { Switcher } from "@/components/switcher";

export function ConsultationsScreen() {
  const { consultations } = useStudentConsultations();
  const [history, setHistory] = useState(false);
  const active = sortConsultations(consultations.filter(item => item.status !== "cancelled" && !isPastMeeting(item)));
  const past = consultations.filter(item => item.status === "cancelled" || isPastMeeting(item));
  return <main className="space-y-4">
    <h1 className="text-3xl font-bold tracking-tight">Консультации</h1>
    <section className="space-y-3 rounded-[1.375rem] border border-line bg-surface p-4">
      <h2 className="text-xl font-semibold tracking-tight">Карьерная консультация</h2>
      <p className="text-sm leading-relaxed text-muted">Обсуди резюме, подготовку к интервью или выбор карьерного пути с экспертом.</p>
      <StudentLink href="/request" className="flex min-h-12 items-center justify-center gap-2 rounded-2xl bg-brand px-2 text-[15px] font-semibold text-white">
        <CalendarPlus size={19}/>Записаться на консультацию
      </StudentLink>
    </section>
    <section className="space-y-2.5" aria-label="Мои консультации">
      <Switcher labels={["Активные · " + active.length, "История"]} second={history} change={setHistory}/>
      <ConsultationList consultations={history ? past : active}/>
      {!!(history ? past : active).length && <p className="text-xs text-muted">Время указано по Москве.</p>}
    </section>
    <Team/>
    <details className="rounded-2xl border border-line bg-surface px-4">
      <summary className="flex min-h-13 cursor-pointer items-center gap-2 font-medium"><CircleHelp size={18} className="text-brand"/>Как проходит запись</summary>
      <ol className="list-decimal space-y-2 pb-4 pl-5 text-sm text-muted">
        <li>Укажи тему и формат встречи.</li><li>Предложи время минимум в два разных рабочих дня.</li>
        <li>Открой активную заявку, чтобы увидеть ответ или подтвердить другое время.</li>
      </ol>
    </details>
  </main>;
}
