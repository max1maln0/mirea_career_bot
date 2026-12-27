"use client";

import { ArrowRight, ArrowUpRight, ChevronDown, Mail, MapPin, Monitor, RefreshCw, SlidersHorizontal, X } from "lucide-react";
import { useCallback, useEffect, useId, useRef, useState } from "react";
import { CampusArt } from "@/components/campus-art";
import { SearchField } from "@/components/search-field";
import { StudentLink } from "@/components/student-link";
import { resource } from "../consultations/api/client";
import { kinds, matches, modes, type PublishedVacancy } from "./model";

const tabs = { all: "Все", internship: "Стажировки", job: "Работа" };
const published = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric", month: "short", year: "numeric", timeZone: "Europe/Moscow",
});

function VacancyCard({ item }: { item: PublishedVacancy }) {
  const [expanded, setExpanded] = useState(false);
  const description = useId();
  const initials = item.company.replace(/[«»"]/g, "").split(/\s+/).slice(0, 2)
    .map(word => Array.from(word)[0]).join("").toUpperCase();
  return <article className="space-y-3 rounded-2xl border border-line bg-surface p-4 wrap-anywhere">
    <div className="flex items-center gap-2.5">
      <span aria-hidden="true" className="grid size-10 shrink-0 place-items-center rounded-xl bg-brand-soft text-[15px] font-bold text-brand-deep">
        {initials}
      </span>
      <div className="min-w-0 grow">
        <p className={"text-[15px] leading-snug font-semibold" + (expanded ? "" : " line-clamp-2")}>{item.company}</p>
        <time dateTime={item.publishedAt} className="block text-xs text-muted">{published.format(new Date(item.publishedAt))}</time>
      </div>
      <span className="shrink-0 rounded-lg bg-canvas px-2 py-1 text-xs font-medium text-muted">{kinds[item.kind]}</span>
    </div>
    <div>
      <h2 className={"text-[21px] leading-tight font-bold tracking-tight" + (expanded ? "" : " line-clamp-3")}>{item.title}</h2>
      {item.salary && <p className={"mt-1 text-[17px] font-semibold text-brand-deep" + (expanded ? "" : " line-clamp-2")}>{item.salary}</p>}
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
        {item.city && <span className="flex min-w-0 items-center gap-1.5"><MapPin size={15} className="shrink-0"/><span className={expanded ? "" : "truncate"}>{item.city}</span></span>}
        <span className="flex items-center gap-1.5"><Monitor size={15}/>{modes[item.mode]}</span>
      </div>
    </div>
    <p id={description} hidden={!expanded} className="border-t border-line pt-3 text-[15px] leading-relaxed whitespace-pre-wrap">{item.description}</p>
    <div className="flex items-center justify-between gap-2 pt-1">
      <button type="button" aria-expanded={expanded} aria-controls={description} onClick={() => setExpanded(!expanded)}
        className="flex min-h-11 items-center gap-1 text-sm font-semibold text-brand">
        {expanded ? "Свернуть" : "Подробнее"}<ChevronDown size={16} className={expanded ? "rotate-180" : ""}/>
      </button>
      <a href={item.url} target="_blank" rel="noopener noreferrer" aria-label={"Откликнуться на вакансию «" + item.title + "»"}
        className="flex min-h-11 items-center justify-center gap-1.5 bg-brand px-3 text-sm font-semibold text-white min-[360px]:px-5">
        Откликнуться<ArrowUpRight size={17}/>
      </a>
    </div>
    {expanded && <StudentLink href={"/letters?vacancy=" + encodeURIComponent(item.id)}
      className="flex min-h-11 items-center justify-center gap-2 rounded-xl bg-brand-soft px-3 text-sm font-semibold text-brand-deep">
      <Mail size={17} aria-hidden="true"/> Составить письмо
    </StudentLink>}
  </article>;
}

function EmptyVacancies() {
  return <section className="grid justify-items-center gap-2 border-t border-line pt-7 text-center">
    <CampusArt subject="folder" className="mb-2 w-36"/>
    <h2 className="text-[21px] font-semibold">Пока нет открытых вакансий</h2>
    <p className="max-w-[19rem] text-[15px] text-muted">Здесь появятся вакансии и стажировки от Центра карьеры. А пока можно обсудить поиск работы и резюме на консультации.</p>
    <StudentLink href="/consultations" className="mt-3 flex min-h-12 items-center justify-center gap-2 bg-brand px-5 font-semibold text-white">
      К консультациям <ArrowRight size={18}/>
    </StudentLink>
  </section>;
}

export function StudentVacancies() {
  const [items, setItems] = useState<PublishedVacancy[]>();
  const [error, setError] = useState(false);
  const [loading, setLoading] = useState(false);
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState<keyof typeof tabs>("all");
  const [mode, setMode] = useState<keyof typeof modes | "all">("all");
  const [filters, setFilters] = useState(false);
  const pending = useRef<AbortController | null>(null);
  const reload = useCallback(async () => {
    if (pending.current || document.hidden) return;
    const controller = new AbortController();
    pending.current = controller;
    setLoading(true);
    try {
      const response = await resource("/api/vacancies?staff=0", undefined, controller.signal);
      const data: PublishedVacancy[] = await response.json();
      if (!controller.signal.aborted) { setItems(data); setError(false); }
    } catch {
      if (!controller.signal.aborted) setError(true);
    } finally {
      if (pending.current === controller) { pending.current = null; setLoading(false); }
    }
  }, []);
  useEffect(() => {
    void reload();
    const timer = window.setInterval(reload, 60000);
    document.addEventListener("visibilitychange", reload);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", reload);
      pending.current?.abort();
      pending.current = null;
    };
  }, [reload]);

  const found = items?.filter(item => (mode === "all" || mode === item.mode) && matches(item, query));
  const visible = found?.filter(item => kind === "all" || kind === item.kind);
  return <main className="space-y-4">
    <header className="flex flex-wrap items-center gap-1">
      <h1 className="text-3xl font-bold tracking-tight">Вакансии</h1>
      <StudentLink href="/letters" className="ml-auto flex min-h-11 items-center gap-1.5 px-1 text-sm font-semibold text-brand">
        <Mail size={17} aria-hidden="true"/>Письма
      </StudentLink>
      <button aria-label="Обновить вакансии" disabled={loading} onClick={reload}
        className="grid size-11 place-items-center rounded-full text-brand">
        <RefreshCw size={19} className={loading ? "motion-safe:animate-spin" : ""}/>
      </button>
    </header>
    {error && <button className="min-h-11 text-left text-sm font-medium text-brand" disabled={loading} onClick={reload}>
      Не удалось обновить вакансии. Повторить
    </button>}
    {!items && !error && <div role="status" aria-label="Загружаем вакансии" className="space-y-4 motion-safe:animate-pulse">
      <div className="h-12 rounded-2xl bg-canvas"/><div className="h-52 rounded-2xl bg-canvas"/>
    </div>}
    {items?.length === 0 && <EmptyVacancies/>}
    {!!items?.length && <>
      <div className="grid grid-cols-[minmax(0,1fr)_3.125rem] gap-2">
        <SearchField label="Поиск вакансий" placeholder="Найти вакансию" maxLength={100} value={query} onChange={setQuery}/>
        <button aria-expanded={filters} aria-label="Формат работы" onClick={() => setFilters(!filters)}
          className={"grid place-items-center rounded-2xl border text-brand " + (filters || mode !== "all" ? "border-brand bg-brand-soft" : "border-line")}>
          <SlidersHorizontal size={20}/>
        </button>
      </div>
      {filters ? <div role="group" aria-label="Выбери формат работы" className="grid grid-cols-2 gap-2 min-[365px]:grid-cols-[1fr_1fr_1fr_1.25fr]">
        {(["all", "office", "hybrid", "remote"] as const).map(key =>
          <button key={key} aria-pressed={key === mode} onClick={() => { setMode(key); setFilters(false); }}
            className="min-h-11 rounded-xl bg-canvas px-1 text-sm font-medium aria-pressed:bg-brand-soft aria-pressed:text-brand">
            {key === "all" ? "Любой" : modes[key]}
          </button>)}
      </div> : mode !== "all" && <button onClick={() => setMode("all")} aria-label="Сбросить формат работы"
        className="flex min-h-10 items-center gap-2 rounded-xl bg-brand-soft px-3 text-sm font-semibold text-brand">{modes[mode]}<X size={15}/></button>}
      <div role="group" aria-label="Тип вакансии" className="grid grid-cols-[1fr_1.6fr_1fr] border-b border-line">
        {(Object.keys(tabs) as (keyof typeof tabs)[]).map(key =>
          <button key={key} aria-pressed={key === kind} onClick={() => setKind(key)}
            className="-mb-px min-h-11 border-b-[3px] border-transparent text-[15px] font-medium text-muted aria-pressed:border-brand aria-pressed:font-semibold aria-pressed:text-brand">
            {tabs[key]}{key === "all" && <span className="ml-1.5 text-xs">{found?.length}</span>}
          </button>)}
      </div>
      {visible?.length === 0 && <div className="py-6 text-center">
        <h2 className="text-lg font-semibold">Ничего не найдено</h2>
        <button className="min-h-12 font-semibold text-brand" onClick={() => {
          setQuery(""); setKind("all"); setMode("all"); setFilters(false);
        }}>Сбросить поиск и фильтры</button>
      </div>}
      {visible?.map(item => <VacancyCard key={item.id} item={item}/>)}
    </>}
  </main>;
}
