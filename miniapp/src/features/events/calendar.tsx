"use client";

import { useEffect, useState } from "react";
import { CalendarDays, Clock3, ChevronDown, ChevronLeft, ChevronRight, ArrowUpRight, MapPin, Video } from "lucide-react";
import { CampusArt } from "@/components/campus-art";
import { Switcher } from "@/components/switcher";
import { StudentLink } from "@/components/student-link";
import { moscowNow } from "../consultations/model/availability";
import { Cover, EventSkeleton } from "./cover";
import { useEvents, type CareerEvent } from "./store";

const label = new Intl.DateTimeFormat("ru-RU", { month: "long", year: "numeric", timeZone: "UTC" });
const dateLabel = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "long", weekday: "short", timeZone: "UTC" });

const monthShort = new Intl.DateTimeFormat("ru-RU", { month: "short", timeZone: "UTC" });
const dayMonth = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "long", timeZone: "UTC" });
const fullDate = new Intl.DateTimeFormat("ru-RU", { dateStyle: "long", timeZone: "UTC" });
const weekday = new Intl.DateTimeFormat("ru-RU", { weekday: "long", timeZone: "UTC" });

function eventDate(date: string, today: string) {
  const value = new Date(date);
  const format = date.slice(0, 4) === today.slice(0, 4) ? dayMonth : fullDate;
  return format.format(value) + ", " + weekday.format(value);
}

function Card({ item, edit, feed }: { item: CareerEvent; edit?: (item: CareerEvent) => void; feed?: boolean }) {
  return (
    <article className="event-ticket overflow-hidden rounded-2xl border border-line bg-surface wrap-anywhere">
      <Cover key={item.version} item={item} />
      <div className="space-y-3 px-4 pt-4 pb-3">
        <div className="flex flex-wrap items-center gap-2 text-sm font-semibold text-brand">
          {feed ? <Clock3 size={16}/> : <><CalendarDays size={16}/>{dateLabel.format(new Date(item.date))} · </>}{item.time} МСК
          {edit && <span className="rounded-lg bg-canvas px-2 py-1 text-xs">{item.published ? "Опубликовано" : "Скрыто"}</span>}
        </div>
        <h3 className="text-[21px] leading-tight font-bold tracking-tight">{item.title}</h3>
        <p className="flex items-start gap-2 text-sm leading-5 text-muted">
          {item.place === "Онлайн" ? <Video size={17} className="mt-0.5 shrink-0"/> : <MapPin size={17} className="mt-0.5 shrink-0"/>}
          <span className="min-w-0">{item.place}
            {item.placeDetail && <span className="mt-0.5 block font-medium text-ink">{item.placeDetail}</span>}
          </span>
        </p>
        <details className="ticket-fold group relative border-t border-dashed border-[#bdcbe2] text-sm leading-relaxed">
          <summary className="flex min-h-11 items-center justify-between pt-2 font-semibold text-brand">О мероприятии <ChevronDown className="group-open:rotate-180" size={17}/></summary>
          <p className="mt-1 whitespace-pre-wrap">{item.description}</p>
        </details>
        {item.url && <a href={item.url} target="_blank" rel="noopener noreferrer"
          className="flex min-h-12 items-center justify-center gap-2 rounded-xl bg-brand text-[15px] font-semibold text-white">
          Перейти к регистрации <ArrowUpRight size={16} />
        </a>}
        {edit && <button onClick={() => edit(item)} className="min-h-11 w-full rounded-xl border border-line font-semibold text-brand">Редактировать</button>}
      </div>
    </article>
  );
}

export function Upcoming() {
  const { items, loaded, error, reload } = useEvents();
  const now = moscowNow();
  const upcoming = items.filter(item => item.published && item.date + item.time >= now.date + now.time).slice(0, 2);
  if (loaded && !upcoming.length && !error) {
    return <section className="space-y-2">
      <h2 className="text-[22px] font-bold">До консультации</h2>
      <details className="group border-y border-line">
        <summary className="flex min-h-14 items-center justify-between gap-2 font-medium">
          Что подготовить к встрече <ChevronDown size={18} className="shrink-0 text-muted group-open:rotate-180"/>
        </summary>
        <ul className="list-disc space-y-2 pb-4 pl-5 text-[15px] leading-snug text-muted">
          <li>Запиши один вопрос, с которым хочешь разобраться.</li>
          <li>Вспомни учебный проект или задачу, которая тебе понравилась.</li>
          <li>Если есть резюме, можешь прикрепить его к заявке. Можно прийти и без него.</li>
        </ul>
      </details>
      <StudentLink href="/events" className="flex min-h-12 items-center gap-3 text-[15px] font-medium text-brand">
        <CalendarDays size={18}/>Календарь событий<ChevronRight size={17} className="ml-auto"/>
      </StudentLink>
    </section>;
  }
  return (
    <section className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-[23px] font-bold">Афиша</h2>
        <StudentLink className="flex min-h-10 items-center gap-0.5 text-sm font-medium text-brand" href="/events">
          Все события <ChevronRight size={16}/>
        </StudentLink>
      </div>
      {!loaded ? <EventSkeleton compact/> : error && !upcoming.length ?
        <button className="min-h-12 text-sm text-brand" onClick={reload}>{error} Повторить</button> :
        <ul className="divide-y divide-line border-y border-line">
          {upcoming.map(event => <li key={event.id}>
            <StudentLink href={"/events#event-" + event.id} className="flex items-center gap-3.5 py-4">
              <time dateTime={event.date} className="grid w-12 shrink-0 justify-items-center text-ink">
                <strong className="text-[29px] leading-none font-semibold tracking-tight">{Number(event.date.slice(-2))}</strong>
                <span className="mt-1 text-[12px] leading-none font-semibold uppercase text-brand">{monthShort.format(new Date(event.date)).replace(".", "")}</span>
              </time>
              <span className="grid min-w-0 grow gap-1 wrap-anywhere">
                <strong className="line-clamp-2 text-[16px] leading-tight font-semibold">{event.title}</strong>
                <span className="text-[13px] text-muted">{event.time} · {event.place.replace(", ", ",\u00a0")}</span>
                {event.placeDetail && <span className="line-clamp-2 text-[13px] font-medium">{event.placeDetail}</span>}
              </span>
              <ChevronRight size={17} className="shrink-0 text-muted"/>
            </StudentLink>
          </li>)}
        </ul>}
    </section>
  );
}

export function Calendar({ edit, initialMonth }: { edit?: (item: CareerEvent) => void; initialMonth?: string }) {
  const { items, error, loaded, reload } = useEvents();
  const now = moscowNow();
  const [month, setMonth] = useState(initialMonth ?? now.date.slice(0, 7));
  const [chosen, setChosen] = useState("");
  const first = new Date(month + "-01T00:00:00Z");
  const year = first.getUTCFullYear(), index = first.getUTCMonth();
  const count = new Date(Date.UTC(year, index + 1, 0)).getUTCDate();
  const visible = edit ? items : items.filter((item) => item.published && item.date + item.time >= now.date + now.time);
  const marked = new Set(visible.map((item) => item.date));
  const entries = chosen ? visible.filter((item) => item.date === chosen)
    : visible.filter((item) => item.date.startsWith(month));
  const next = visible.find((item) => item.date.slice(0, 7) > month);
  function move(delta: number) {
    setMonth(new Date(Date.UTC(year, index + delta, 1)).toISOString().slice(0, 7));
    setChosen("");
  }
  return (
    <div className="space-y-4">
      <section className="rounded-2xl bg-[#f3f6fd] p-3">
        <div className="mb-3 flex items-center justify-between border-b border-line pb-2">
          <button aria-label="Предыдущий месяц" className="grid size-11 place-items-center" onClick={() => move(-1)}><ChevronLeft size={20}/></button>
          <h2 className="font-semibold capitalize">{label.format(first)}</h2>
          <button aria-label="Следующий месяц" className="grid size-11 place-items-center" onClick={() => move(1)}><ChevronRight size={20}/></button>
        </div>
        <div className="grid grid-cols-7 gap-1 text-center text-sm">
          {["Пн","Вт","Ср","Чт","Пт","Сб","Вс"].map((day) => <span key={day} className="pb-1 text-xs text-muted">{day}</span>)}
          {Array.from({ length: (first.getUTCDay()+6)%7 }, (_, i) => <span key={"blank"+i} />)}
          {Array.from({ length: count }, (_, i) => {
            const date = month + "-" + String(i+1).padStart(2, "0");
            const active = chosen === date;
            const has = marked.has(date);
            return <button key={date} disabled={!has} aria-pressed={active} aria-label={dateLabel.format(new Date(date))}
              onClick={() => setChosen(active ? "" : date)}
              className={"relative min-h-10 rounded-xl " + (active ? "bg-brand text-white" : has ? "bg-white font-bold text-brand-deep ring-1 ring-[#cad9fb]" : "text-muted") +
                (date === now.date ? " ring-1 ring-brand" : "")}>
              {i+1}{has && <span className="absolute bottom-1 left-1/2 size-1 -translate-x-1/2 rounded-full bg-current" />}
            </button>;
          })}
        </div>
      </section>
      {error && <button onClick={reload} className="text-sm text-brand">{error} Повторить</button>}
      {loaded && <div className="flex items-center justify-between gap-2">
        <h2 className="font-semibold">{chosen ? dateLabel.format(new Date(chosen)) : "За месяц"} · {entries.length}</h2>
        {chosen && <button className="min-h-10 text-sm font-semibold text-brand" onClick={() => setChosen("")}>Весь месяц</button>}
      </div>}
      {!loaded && <EventSkeleton/>}
      {loaded && !error && !entries.length && <p className="rounded-2xl bg-surface p-4 text-sm text-muted">
        На эти даты мероприятий пока нет.
        {next && <button className="mt-3 block font-semibold text-brand" onClick={() => {
          setMonth(next.date.slice(0,7)); setChosen("");
        }}>Ближайшее · {dateLabel.format(new Date(next.date))}</button>}
      </p>}
      {entries.map((item) => <Card key={item.id} item={item} edit={edit} />)}
    </div>
  );
}

export function StudentEvents() {
  const [calendar, setCalendar] = useState(false);
  const { items, error, loaded, reload } = useEvents();
  useEffect(() => {
    if (!loaded || !location.hash.startsWith("#event-")) return;
    const target = document.getElementById(location.hash.slice(1));
    const details = target?.querySelector("details");
    if (details) details.open = true;
    target?.scrollIntoView({ block: "nearest" });
  }, [loaded]);
  const now = moscowNow();
  const upcoming = items.filter(item => item.published && item.date + item.time >= now.date + now.time);
  return <main className="space-y-4">
    <h1 className="text-3xl font-bold tracking-tight">События</h1>
    <Switcher labels={["Ближайшие", "Календарь"]} second={calendar} change={setCalendar}/>
    {calendar ? <Calendar initialMonth={upcoming[0]?.date.slice(0, 7)}/> : <>
      {error && <button onClick={reload} className="text-sm text-brand">{error} Повторить</button>}
      {!loaded && <EventSkeleton/>}
      {loaded && !error && !upcoming.length && <section className="grid justify-items-center gap-2 pt-5 text-center">
        <CampusArt subject="calendar" className="mb-2 w-36"/>
        <h2 className="text-[21px] font-semibold">Пока нет новых событий</h2>
        <p className="max-w-[19rem] text-[15px] leading-snug text-muted">Здесь появятся встречи с работодателями и мероприятия Центра карьеры.</p>
      </section>}
      {upcoming.map((item, i) => <section id={"event-" + item.id} className="space-y-3" key={item.id}>
        {upcoming[i - 1]?.date !== item.date && <h2 className="pt-1 text-[17px] font-semibold first-letter:uppercase">
          {eventDate(item.date, now.date)}
        </h2>}
        <Card item={item} feed/>
      </section>)}
    </>}
  </main>;
}
