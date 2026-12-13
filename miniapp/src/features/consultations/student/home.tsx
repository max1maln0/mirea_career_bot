"use client";

import { ArrowRight, CalendarDays, CalendarPlus, ChevronRight, MapPin, Video } from "lucide-react";
import { StudentLink } from "@/components/student-link";
import { CareerPass } from "@/components/career-pass";
import { Upcoming } from "@/features/events/calendar";
import { consultationHref, isPastMeeting, primaryInterval, sortConsultations } from "../model/consultation";
import { intervalLabel, moscowNow } from "../model/availability";
import { useStudentConsultations } from "../model/provider";
import { StatusBadge } from "../ui/consultation-cards";
import { Team } from "./team";

export function HomeScreen() {
  const { consultations } = useStudentConsultations();
  const now = moscowNow();
  const active = sortConsultations(consultations.filter(item => item.status !== "cancelled" && !isPastMeeting(item, now)));
  const item = active[0];
  const meeting = item && primaryInterval(item, now);
  return <main className="space-y-6">
    {item ? <section className="rounded-2xl border border-[#cedbf9] bg-[#eff4ff]">
      <StudentLink href={consultationHref(item.id) + (item.needsNewDates ? "?edit=dates" : "")} className="block p-5">
        {item.needsNewDates ? <span className="text-sm font-semibold text-attention">Нужны новые даты</span>
          : item.rescheduleOptions && !item.proposal ? <span className="text-sm font-semibold text-attention">Запрошен перенос</span>
          : <StatusBadge status={item.status}/>}
        <h1 className="mt-3 font-semibold wrap-anywhere">{item.topic}</h1>
        {meeting ? <div className="mt-3 grid gap-2 text-sm">
          <p className="flex items-center gap-2"><CalendarDays size={17}/>{intervalLabel(meeting)} МСК</p>
          <p className="flex items-center gap-2">{meeting.format === "online" ? <><Video size={17}/>Онлайн</> : <><MapPin size={17}/>{meeting.location}</>}</p>
        </div> : <p className="mt-2 text-[15px] leading-snug text-muted">{item.needsNewDates
          ? "Выбранное время больше недоступно. Заявка сохранена."
          : "Консультант проверит даты и подтвердит встречу или предложит другое время."}</p>}
        {meeting && item.rescheduleOptions && !item.proposal && <p className="mt-2 text-sm text-muted">
          Пока перенос не согласован, действует прежнее время встречи.
        </p>}
        <span className="mt-4 flex min-h-12 items-center justify-between rounded-[14px] bg-brand px-4 text-[15px] font-semibold text-white">
          {item.needsNewDates ? "Выбрать новые даты" : item.proposal ? "Ответить консультанту" : meeting ? "Детали встречи" : "Открыть заявку"}<ArrowRight size={19}/>
        </span>
      </StudentLink>
    </section> : <section className="career-banner relative isolate overflow-hidden rounded-2xl px-5 py-6 text-white">
      <CareerPass/>
      <h1 className="relative font-bold">Карьерная<br/>консультация</h1>
      <p className="relative mt-3 max-w-[64%] text-[15px] leading-snug text-[#edf3ff]">
        Поможем с резюме, поиском стажировки и подготовкой к интервью.
      </p>
      <StudentLink href="/request" className="relative mt-6 inline-flex min-h-12 items-center gap-4 rounded-xl bg-white px-4 text-[15px] font-semibold text-[#143ca5]">
        Записаться <ArrowRight size={19}/>
      </StudentLink>
    </section>}
    {item && <div className="flex flex-wrap items-center justify-between gap-2 text-sm font-semibold text-brand">
      <StudentLink href="/request" className="flex min-h-10 items-center gap-2"><CalendarPlus size={18}/>Новая заявка</StudentLink>
      <StudentLink href="/consultations" className="flex min-h-10 items-center gap-1">Все заявки<ChevronRight size={16}/></StudentLink>
    </div>}
    <Team/>
    <Upcoming/>
  </main>;
}
