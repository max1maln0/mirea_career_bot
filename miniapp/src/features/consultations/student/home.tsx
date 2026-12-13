"use client";

import { ArrowRight, CalendarDays, CalendarPlus, ChevronRight, MapPin, Video } from "lucide-react";
import { StudentLink } from "@/components/student-link";
import { Flight } from "@/components/flight";
import { Upcoming } from "@/features/events/calendar";
import { consultationHref, isPastMeeting, sortConsultations } from "../model/consultation";
import { intervalLabel, moscowNow } from "../model/availability";
import { useStudentConsultations } from "../model/provider";
import { StatusBadge } from "../ui/consultation-cards";
import { Team } from "./team";

export function HomeScreen() {
  const { consultations, firstName } = useStudentConsultations();
  const now = moscowNow();
  const active = sortConsultations(consultations.filter(item => item.status !== "cancelled" && !isPastMeeting(item, now)));
  const item = active[0];
  const meeting = item?.proposal ?? item?.meeting;
  return <main className="space-y-5">
    <h1 className="font-bold wrap-anywhere">{firstName ? "Привет, " + firstName + "!" : "Привет!"}</h1>
    {item ? <section className="overflow-hidden rounded-[20px] bg-[#e1ebff]">
      <StudentLink href={consultationHref(item.id)} className="block p-5">
        {item.rescheduleOptions && !item.proposal ? <span className="text-sm font-semibold text-attention">Запрошен перенос</span>
          : <StatusBadge status={item.status}/>}
        <h2 className="mt-3 text-[23px] leading-tight font-bold">{item.topic}</h2>
        {meeting ? <div className="mt-3 grid gap-2 text-sm">
          <p className="flex items-center gap-2"><CalendarDays size={17}/>{intervalLabel(meeting)} МСК</p>
          <p className="flex items-center gap-2">{meeting.format === "online" ? <><Video size={17}/>Онлайн</> : <><MapPin size={17}/>{meeting.location}</>}</p>
        </div> : <p className="mt-2 text-sm text-brand-deep">Консультант проверит предложенное время.</p>}
        <span className="mt-4 flex min-h-12 items-center justify-between rounded-[14px] bg-brand px-4 text-[15px] font-semibold text-white">
          {item.proposal ? "Ответить консультанту" : meeting ? "Детали встречи" : "Открыть заявку"}<ArrowRight size={19}/>
        </span>
      </StudentLink>
    </section> : <section className="relative isolate overflow-hidden rounded-[20px] bg-[#e0ebff] px-4 py-5 min-[375px]:p-5">
      <Flight/>
      <h2 className="relative text-[clamp(20px,5.9vw,25px)] leading-[1.13] font-bold">Карьерная<br/>консультация</h2>
      <p className="relative mt-2 max-w-[57%] text-[14px] leading-[1.43] text-[#36527b]">Разбери резюме или подготовься к&nbsp;интервью с&nbsp;экспертом</p>
      <StudentLink href="/request" className="relative mt-5 inline-flex min-h-12 items-center gap-3 bg-brand px-4 text-[15px] font-semibold text-white">
        Записаться <ArrowRight size={18}/>
      </StudentLink>
    </section>}
    {item && <div className="flex flex-wrap items-center justify-between gap-2 text-sm font-semibold text-brand">
      <StudentLink href="/request" className="flex min-h-10 items-center gap-2"><CalendarPlus size={18}/>Новая заявка</StudentLink>
      <StudentLink href="/consultations" className="flex min-h-10 items-center gap-1">Все заявки<ChevronRight size={16}/></StudentLink>
    </div>}
    <Upcoming/>
    <Team/>
  </main>;
}
