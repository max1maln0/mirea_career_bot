"use client";

import { CalendarPlus, ChevronDown, CircleHelp } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { StudentLink } from "@/components/student-link";
import { ConsultationList } from "../ui/consultation-cards";
import { moscowNow } from "../model/availability";
import { consultationListHref, isPastMeeting, sortConsultations } from "../model/consultation";
import { useStudentConsultations } from "../model/provider";
import { CampusArt } from "@/components/campus-art";
import { Team } from "./team";
import { Switcher } from "@/components/switcher";

export function ConsultationsScreen() {
  const { consultations } = useStudentConsultations();
  const history = useSearchParams().get("tab") === "history";
  const now = moscowNow();
  const active = sortConsultations(consultations.filter(item => item.status !== "cancelled" && !isPastMeeting(item, now)));
  const past = consultations.filter(item => item.status === "cancelled" || isPastMeeting(item, now));
  const visible = history ? past : active;
  const newRequest = (
    <StudentLink href="/request" className="flex min-h-13 items-center justify-center gap-2 bg-brand px-3 text-[15px] font-semibold text-white">
      <CalendarPlus size={19}/>{active.length ? "Новая заявка" : "Записаться на консультацию"}
    </StudentLink>
  );
  return <main className="space-y-5">
    <h1 className="font-bold">Консультации</h1>
    <section className="space-y-4" aria-label="Мои консультации">
      <Switcher labels={[active.length ? "Активные · " + active.length : "Активные", "История"]} second={history}
        change={next => window.history.replaceState(null, "", consultationListHref(next))}/>
      {visible.length > 2 && newRequest}
      {visible.length ? <>
        <ConsultationList consultations={visible}/>
        {visible.some(item => item.meeting || item.proposal) && <p className="text-xs text-muted">Время указано по Москве.</p>}
      </> : <div className="grid justify-items-center text-center">
        <CampusArt subject={history ? "calendar" : "chat"} className="mb-3 w-32"/>
        <h2 className="text-[21px] font-semibold">{history ? "История пока пуста" : "Пока нет активных заявок"}</h2>
        <p className="mt-1.5 max-w-[19rem] text-[15px] leading-snug text-muted">
          {history ? "Здесь будут завершённые встречи и отменённые заявки." : "Обсуди с экспертом выбор профессии, резюме или первое собеседование."}
        </p>
      </div>}
      {visible.length <= 2 && newRequest}
    </section>
    <Team/>
    <details className="group border-y border-line">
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
