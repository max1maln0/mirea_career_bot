"use client";

import { BriefcaseBusiness, CalendarDays, CalendarPlus, ChevronRight, MapPin, Video } from "lucide-react";
import { StudentLink } from "@/components/student-link";
import { Upcoming } from "@/features/events/calendar";
import { consultationHref, isPastMeeting, primaryInterval, sortConsultations } from "../model/consultation";
import { intervalLabel } from "../model/availability";
import { useStudentConsultations } from "../model/provider";
import { StatusBadge } from "../ui/consultation-cards";

const quick = "flex min-h-17 items-center gap-2 rounded-2xl border border-line bg-surface px-2 text-[13px] leading-snug font-semibold text-brand-deep min-[370px]:px-3 min-[370px]:text-sm";
const icon = "grid size-9 shrink-0 place-items-center rounded-xl bg-brand-soft";

export function HomeScreen() {
  const { consultations, firstName } = useStudentConsultations();
  const active = sortConsultations(consultations.filter(item => item.status !== "cancelled" && !isPastMeeting(item)));
  const item = active.find(c => c.status === "needs_reply") ?? active.find(c => c.status === "scheduled") ?? active[0];
  const slot = item && primaryInterval(item);
  const meeting = item?.proposal ?? item?.meeting;
  const reply = !!item?.proposal;
  const moving = !!item?.rescheduleOptions && !reply;
  return <main className="space-y-4">
    <h1 className="text-3xl font-bold tracking-tight wrap-anywhere">{firstName ? "Привет, " + firstName + "!" : "Привет!"}</h1>
    {item ? <StudentLink href={consultationHref(item.id)} className="block overflow-hidden rounded-[1.375rem] border border-line bg-surface">
      <div className="space-y-2.5 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-muted">
          <span>{reply ? "Предложено время" : meeting ? "Ближайшая встреча" : "Моя заявка"}</span>
          {moving ? <span className="text-attention">Запрошен перенос</span> : <StatusBadge status={item.status}/>}
        </div>
        <h2 className="text-xl font-semibold tracking-tight">{item.topic}</h2>
        {slot && meeting ? <p className="flex items-center gap-2 text-sm text-muted"><CalendarDays size={18}/>{intervalLabel(slot)} МСК</p>
          : <p className="text-sm text-muted">Консультант проверит предложенное время.</p>}
      </div>
      <div className="flex min-h-12 flex-wrap items-center justify-between gap-2 border-t border-dashed border-line bg-brand-soft/30 px-4 text-sm font-semibold text-brand-deep">
        {meeting && <span className="flex items-center gap-2">{meeting.format === "online" ? <><Video size={18}/>Онлайн</> : <><MapPin size={18}/>Очно</>}</span>}
        <span className="ml-auto flex items-center gap-1">{reply ? "Ответить" : meeting ? "К встрече" : "Открыть заявку"}<ChevronRight size={17}/></span>
      </div>
    </StudentLink> : <section className="space-y-2 rounded-[1.375rem] border border-line bg-surface p-5">
      <h2 className="text-xl font-semibold tracking-tight">С чего начать карьеру?</h2>
      <p className="text-sm leading-relaxed text-muted">Обсуди с консультантом выбор направления, резюме или подготовку к собеседованию.</p>
    </section>}
    <div className="grid grid-cols-2 gap-2.5">
      <StudentLink className={quick} href="/request"><span className={icon}><CalendarPlus size={19}/></span>Записаться<br/>на встречу</StudentLink>
      <StudentLink className={quick} href="/vacancies"><span className={icon}><BriefcaseBusiness size={19}/></span>Вакансии<br/>и стажировки</StudentLink>
    </div>
    {active.length > 1 && <StudentLink href="/consultations" className="flex min-h-10 items-center justify-between text-sm font-semibold text-brand">Все активные заявки · {active.length}<ChevronRight size={17}/></StudentLink>}
    <Upcoming />
  </main>;
}
