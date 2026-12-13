"use client";

import { CalendarPlus, ChevronDown, CircleHelp } from "lucide-react";
import { useState } from "react";
import { StudentLink } from "@/components/student-link";
import { ConsultationList } from "../ui/consultation-cards";
import { moscowNow } from "../model/availability";
import { isPastMeeting, sortConsultations } from "../model/consultation";
import { useStudentConsultations } from "../model/provider";
import { Team } from "./team";
import { Switcher } from "@/components/switcher";

export function ConsultationsScreen() {
  const { consultations } = useStudentConsultations();
  const [history, setHistory] = useState(false);
  const now = moscowNow();
  const active = sortConsultations(consultations.filter(item => item.status !== "cancelled" && !isPastMeeting(item, now)));
  const past = consultations.filter(item => item.status === "cancelled" || isPastMeeting(item, now));
  return <main className="space-y-4">
    <h1 className="text-3xl font-bold tracking-tight">Консультации</h1>
    <StudentLink href="/request" className="flex min-h-13 items-center justify-center gap-2 bg-brand px-3 text-[15px] font-semibold text-white">
      <CalendarPlus size={19}/>Записаться на консультацию
    </StudentLink>
    <section className="space-y-2.5" aria-label="Мои консультации">
      <Switcher labels={["Активные · " + active.length, "История"]} second={history} change={setHistory}/>
      {!history && !active.length ? <p className="px-3 py-5 text-center text-[15px] leading-relaxed text-muted">Активных заявок пока нет. На встрече можно обсудить выбор профессии, резюме или собеседование.</p> : <ConsultationList consultations={history ? past : active}/>}
      {!!(history ? past : active).length && <p className="text-xs text-muted">Время указано по Москве.</p>}
    </section>
    <Team/>
    <details className="group rounded-2xl border border-line bg-surface px-4">
      <summary className="flex min-h-13 cursor-pointer items-center gap-2 font-medium"><CircleHelp size={18} className="text-brand"/>Как проходит запись
        <ChevronDown size={18} className="ml-auto text-muted group-open:rotate-180"/>
      </summary>
      <ol className="list-decimal space-y-2 pb-4 pl-5 text-sm text-muted">
        <li>Укажи тему и формат встречи.</li><li>Предложи время минимум в два разных рабочих дня.</li>
        <li>Открой активную заявку, чтобы увидеть ответ или подтвердить другое время.</li>
      </ol>
    </details>
  </main>;
}
