"use client";

import { ChevronRight, Download, Search, SlidersHorizontal, X } from "lucide-react";
import { useEffect, useState } from "react";
import { resource } from "../api/client";
import { moscowNow } from "../model/availability";
import { useStaffConsultations } from "../model/provider";
import { defaults, keys, periodLabel, range, ReportFilters, type Options } from "./report-filters";
import { button, panel } from "./styles";

type Preview = {
  revision: string; years: number[]; options: Options; counts: Record<string, number>;
  items: { id: string; day: string | null; status: string; fullName: string; topic: string; group: string }[];
};
const metrics = { total: "Заявок", conducted: "Проведено", waiting: "Ожидают решения", cancelled: "Отменено" };
const more = { scheduled: "Назначено", pending: "Итог не указан", no_show: "Неявки" };

function quantity(n: number) {
  const ending = new Intl.PluralRules("ru").select(n);
  return n + (ending === "one" ? " заявка" : ending === "few" ? " заявки" : " заявок");
}

export function Archive({ open, opening }: { open: (id: string) => void; opening: string }) {
  const { consultations, channels } = useStaffConsultations();
  const [filters, setFilters] = useState(defaults);
  const [query, setQuery] = useState("");
  const [dialog, setDialog] = useState(false);
  const [pending, setPending] = useState(false);
  const [sent, setSent] = useState("");
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [data, setData] = useState<{ key: string; report: Preview }>();
  const [failed, setFailed] = useState<{ key: string; message: string }>();
  const [limit, setLimit] = useState(30);
  const params = JSON.stringify({ basis: filters.basis, ...range(filters), search: query.trim(),
    ...Object.fromEntries(keys.map(key => [key, filters[key]])) });
  const refresh = consultations.map(item => item.id + item.version).join();
  const now = moscowNow();
  const ended = consultations.filter(({ meeting }) => meeting && meeting.date + meeting.to <= now.date + now.time).length;
  const request = JSON.stringify([params, refresh, retry, ended]);
  const report = data?.key === request ? data.report : undefined;
  const problem = failed?.key === request ? failed.message : "";
  const active = keys.filter(key => filters[key].length).length +
    Number(filters.period !== "all") + Number(filters.basis !== "submitted");

  useEffect(() => {
    let ignore = false;
    const timer = setTimeout(async () => {
      try {
        const response = await resource("/api/archive", { mode: "preview", filters: JSON.parse(params) });
        const result: Preview = await response.json();
        if (!ignore) { setData({ key: request, report: result }); setFailed(undefined); }
      } catch (e) {
        if (!ignore) setFailed({ key: request, message: e instanceof Error ? e.message : "Ошибка загрузки." });
      }
    }, query.trim() ? 250 : 0);
    return () => { ignore = true; clearTimeout(timer); };
  }, [request, params, query]);

  async function download(telegram = false) {
    if (!report) return;
    setPending(true); setError(""); setSent("");
    try {
      const response = await resource("/api/archive", { mode: telegram ? "telegram" : "download",
        filters: JSON.parse(params), revision: report.revision });
      if (telegram) { setSent(request); return; }
      const url = URL.createObjectURL(await response.blob());
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "ЦК РТУ МИРЭА — " + periodLabel(filters) + ".xlsx";
      document.body.append(anchor);
      anchor.click(); anchor.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось скачать файл.");
      setRetry(n => n + 1);
    } finally { setPending(false); }
  }

  function reset() {
    setFilters(defaults()); setQuery(""); setError(""); setLimit(30); setSent("");
  }

  return <main className="space-y-4">
    <h1 className="text-3xl font-bold tracking-tight">Архив заявок</h1>
    <button className="flex min-h-14 w-full items-center justify-between gap-2 rounded-2xl border border-line bg-surface p-3 text-left"
      disabled={!data || pending} onClick={() => setDialog(true)}>
      <span className="grid gap-0.5"><span className="text-xs text-muted">{filters.basis === "submitted" ? "Дата подачи" : "Дата встречи"}</span>
        <strong>{periodLabel(filters)}</strong></span>
      <span className="flex shrink-0 items-center gap-2 text-sm font-semibold text-brand">
        <SlidersHorizontal size={17}/>Все фильтры{active ? " (" + active + ")" : ""}
      </span>
    </button>
    {dialog && data && <ReportFilters initial={filters} options={data.report.options} years={data.report.years}
      apply={value => { setFilters(value); setDialog(false); setLimit(30); setError(""); setSent(""); }} close={() => setDialog(false)} />}
    {!!active && data && <div className="flex flex-wrap gap-2">
      {keys.flatMap(key => filters[key].map(value => <button key={key + value} disabled={pending}
        className="flex min-h-9 items-center gap-1 rounded-xl bg-brand-soft px-2 text-left text-sm text-brand-deep"
        onClick={() => setFilters({ ...filters, [key]: filters[key].filter(v => v !== value) })}>
        {data.report.options[key][value]}<X size={15} className="shrink-0"/>
      </button>))}
      <button disabled={pending} className="min-h-9 text-sm font-semibold text-brand" onClick={reset}>Сбросить всё</button>
    </div>}
    <div className="flex items-center gap-2 rounded-xl border border-line bg-surface px-3">
      <Search size={18} className="text-muted"/>
      <input type="search" aria-label="Поиск в архиве" placeholder="ФИО, группа или тема" maxLength={100}
        className="min-h-12 min-w-0 grow" disabled={pending} value={query}
        onChange={e => { setQuery(e.target.value); setLimit(30); setError(""); setSent(""); }}/>
    </div>
    {problem ? <section role="alert" className={panel}><p>{problem}</p>
      <button className={button} onClick={() => setRetry(n => n + 1)}>Обновить список</button></section> :
    <section className={panel} aria-busy={!report}>
      <dl className="grid grid-cols-2 gap-2">
        {Object.entries(metrics).map(([key, label]) => <div key={key} className="rounded-2xl bg-canvas p-3">
          <dt className="text-xs text-muted">{label}</dt>
          <dd className="text-2xl font-bold tabular-nums text-brand-deep">{report?.counts[key] ?? "–"}</dd>
        </div>)}
      </dl>
      <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted">
        {Object.entries(more).map(([key, label]) => <span key={key}>{label} · {report?.counts[key] ?? "–"}</span>)}
      </div>
      <button className={button + " flex items-center justify-center gap-2 disabled:opacity-50"}
        disabled={pending || !report?.items.length} onClick={() => download()}>
        <Download size={18}/>{pending ? "Готовим файл…" : report ? "Скачать Excel · " + quantity(report.items.length) : "Обновляем…"}
      </button>
      {channels.includes("telegram") && !!report?.items.length && <button disabled={pending} onClick={() => download(true)}
        className="min-h-11 w-full rounded-xl border border-line font-semibold text-brand-deep">Получить Excel в чате с ботом</button>}
      {sent === request && <p role="status" className="text-sm text-success">Файл отправлен в личный чат с ботом.</p>}
      {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
    </section>}
    {report && !report.items.length && <div className="text-center text-muted"><p>Заявок не найдено</p>
      {(active > 0 || query) && <button onClick={reset} className="min-h-11 text-brand">Сбросить фильтры и поиск</button>}</div>}
    <ul className="space-y-2">{report?.items.slice(0, limit).map(item => <li key={item.id}>
      <button disabled={!!opening} className="flex w-full items-center justify-between gap-2 rounded-2xl border border-line bg-surface p-4 text-left"
        onClick={() => open(item.id)}>
        <span className="grid min-w-0 gap-1 wrap-anywhere">
          <span className="text-xs text-muted">{item.day ? item.day.split("-").reverse().join(".") : "Без даты"} · {item.status}</span>
          <strong>{item.fullName}</strong>
          <span className="text-sm text-muted">{item.group} · {item.topic}</span>
        </span>
        <ChevronRight size={18} className="shrink-0 text-muted" />
      </button>
    </li>)}</ul>
    {report && report.items.length > limit && <button className="min-h-12 w-full text-brand" onClick={() => setLimit(limit + 30)}>Показать ещё</button>}
  </main>;
}
