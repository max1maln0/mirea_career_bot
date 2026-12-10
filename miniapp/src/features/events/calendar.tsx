"use client";

import { useEffect, useRef, useState } from "react";
import { CalendarDays, Clock3, ChevronLeft, ChevronRight, ArrowUpRight, MapPin } from "lucide-react";
import { Switcher } from "@/components/switcher";
import { StudentLink } from "@/components/student-link";
import { moscowNow } from "../consultations/model/availability";
import { resource } from "../consultations/api/client";
import { useEvents, type CareerEvent } from "./store";

const label = new Intl.DateTimeFormat("ru-RU", { month: "long", year: "numeric", timeZone: "UTC" });
const dateLabel = new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "long", weekday: "short", timeZone: "UTC" });

export function Cover({ item }: { item: CareerEvent }) {
  const [url, setUrl] = useState("");
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!item.hasPhoto || !ref.current) return;
    let disposed = false;
    let src = "";
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return;
      observer.disconnect();
      void resource("/api/events?id=" + encodeURIComponent(item.id)).then((r) => r.blob()).then((blob) => {
        if (!disposed) {
          src = URL.createObjectURL(blob);
          setUrl(src);
        }
      }).catch(() => {});
    }, { rootMargin: "160px" });
    observer.observe(ref.current);
    return () => { disposed = true; observer.disconnect(); if (src) URL.revokeObjectURL(src); };
  }, [item.id, item.hasPhoto, item.version]);
  if (!item.hasPhoto) return null;
  return <div ref={ref} className="grid aspect-[2/1] place-items-center overflow-hidden bg-brand-soft">
    {url ? <img src={url} alt="" className="size-full object-contain" /> : <CalendarDays className="text-brand" />}
  </div>;
}

function Card({ item, edit, feed }: { item: CareerEvent; edit?: (item: CareerEvent) => void; feed?: boolean }) {
  return (
    <article className="overflow-hidden rounded-3xl border border-line bg-surface wrap-anywhere">
      {feed && !item.hasPhoto ? <div aria-hidden="true" className="relative isolate grid min-h-32 content-between gap-4 overflow-hidden bg-linear-to-br from-[#173765] to-brand p-4 text-white">
        <span className="text-xs font-semibold tracking-widest">РТУ МИРЭА</span>
        <span className="text-2xl leading-none font-bold tracking-tight">ЦЕНТР<br/>КАРЬЕРЫ</span>
        <span className="absolute top-8 -right-14 -z-10 h-24 w-65 -rotate-35 rounded-[100%] border-[15px] border-[#a8d8f9] ring-8 ring-[#5083c5]"/>
        <span className="absolute top-19 -right-17 -z-10 h-24 w-60 -rotate-35 rounded-[100%] border-[13px] border-[#c1db7a]"/>
      </div> : <Cover key={item.version} item={item} />}
      <div className="space-y-3 p-4">
        <div className="flex flex-wrap items-center gap-2 text-sm font-semibold text-brand-deep">
          {feed ? <Clock3 size={16}/> : <><CalendarDays size={16}/>{dateLabel.format(new Date(item.date))} · </>}{item.time} МСК
          {edit && <span className="rounded-lg bg-canvas px-2 py-1 text-xs">{item.published ? "Опубликовано" : "Скрыто"}</span>}
        </div>
        <h3 className="text-xl leading-tight font-bold tracking-tight">{item.title}</h3>
        <p className="flex items-start gap-1.5 text-sm text-muted"><MapPin size={17} className="shrink-0" />{item.place}</p>
        <details className="text-sm leading-relaxed">
          <summary className="flex cursor-pointer items-center justify-center gap-2 rounded-xl bg-brand py-3 font-semibold text-white">О мероприятии <ChevronRight size={16}/></summary>
          <p className="mt-1 whitespace-pre-wrap">{item.description}</p>
        </details>
        {item.url && <a href={item.url} target="_blank" rel="noopener noreferrer"
          className="flex min-h-11 items-center justify-center gap-2 rounded-xl bg-brand-soft font-semibold text-brand-deep">
          Перейти к регистрации <ArrowUpRight size={16} />
        </a>}
        {edit && <button onClick={() => edit(item)} className="min-h-11 w-full rounded-xl border border-line font-semibold text-brand">Редактировать</button>}
      </div>
    </article>
  );
}

export function Upcoming() {
  const { items } = useEvents();
  const now = moscowNow();
  const next = items.find((item) => item.published && item.date + item.time >= now.date + now.time);
  return (
    <section className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-xl font-semibold tracking-tight">Ближайшие события</h2>
        <StudentLink className="flex min-h-10 items-center gap-1 text-sm font-semibold text-brand-deep" href="/events">
          Все <ChevronRight size={17} />
        </StudentLink>
      </div>
      {next ? <StudentLink href="/events" className="flex items-center gap-3 rounded-[1.375rem] border border-line bg-surface p-3">
        <span className="grid size-19 shrink-0 place-content-center rounded-xl bg-linear-to-br from-brand-deep to-brand text-center text-white">
          <strong className="text-2xl">{next.date.slice(-2)}</strong>
          <span className="text-xs uppercase">{new Date(next.date).toLocaleDateString("ru-RU", { month: "short", timeZone: "UTC" })}</span>
        </span>
        <span className="grid min-w-0 grow gap-1 wrap-anywhere">
          <strong className="line-clamp-2 leading-tight">{next.title}</strong>
          <span className="line-clamp-2 text-[13px] text-muted">{next.time} · {next.place}</span>
        </span>
        <ChevronRight size={18} className="shrink-0"/>
      </StudentLink> :
        <StudentLink href="/events" className="flex items-center gap-3 rounded-2xl bg-brand-soft p-4 text-sm text-brand-deep">
          <CalendarDays className="shrink-0" />Здесь появятся ближайшие мероприятия Центра карьеры.
        </StudentLink>}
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
      <section className="rounded-3xl border border-line bg-surface p-3">
        <div className="mb-2 flex items-center justify-between">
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
              className={"relative min-h-10 rounded-xl " + (active ? "bg-brand text-white" : has ? "bg-brand-soft font-bold text-brand-deep" : "text-muted") +
                (date === now.date ? " ring-1 ring-brand" : "")}>
              {i+1}{has && <span className="absolute bottom-1 left-1/2 size-1 -translate-x-1/2 rounded-full bg-current" />}
            </button>;
          })}
        </div>
      </section>
      {error && <button onClick={reload} className="text-sm text-brand">{error} Повторить</button>}
      <div className="flex items-center justify-between gap-2">
        <h2 className="font-semibold">{chosen ? dateLabel.format(new Date(chosen)) : "За месяц"} · {entries.length}</h2>
        {chosen && <button className="min-h-10 text-sm font-semibold text-brand" onClick={() => setChosen("")}>Весь месяц</button>}
      </div>
      {!loaded && <p role="status">Загружаем календарь…</p>}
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
  const now = moscowNow();
  const upcoming = items.filter(item => item.published && item.date + item.time >= now.date + now.time);
  return <main className="space-y-4">
    <h1 className="text-3xl font-bold tracking-tight">События</h1>
    <Switcher labels={["Ближайшие", "Календарь"]} second={calendar} change={setCalendar}/>
    {calendar ? <Calendar initialMonth={upcoming[0]?.date.slice(0, 7)}/> : <>
      {error && <button onClick={reload} className="text-sm text-brand">{error} Повторить</button>}
      {!loaded && <p role="status">Загружаем события…</p>}
      {loaded && !error && !upcoming.length && <p className="rounded-2xl border border-line bg-surface p-4 text-muted">Ближайших мероприятий пока нет.</p>}
      {upcoming.map((item, i) => <section className="space-y-3" key={item.id}>
        {upcoming[i - 1]?.date !== item.date && <h2 className="text-xl font-semibold tracking-tight">
          {new Date(item.date).toLocaleDateString("ru-RU", { day: "numeric", month: "long", timeZone: "UTC",
            year: item.date.slice(0,4) === now.date.slice(0,4) ? undefined : "numeric" })}, {new Date(item.date).toLocaleDateString("ru-RU", { weekday: "long", timeZone: "UTC" })}
        </h2>}
        <Card item={item} feed/>
      </section>)}
    </>}
  </main>;
}
