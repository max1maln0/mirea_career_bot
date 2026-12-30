"use client";

import { ChevronDown, ChevronRight, Download, SlidersHorizontal, X } from "lucide-react";
import { SearchField } from "@/components/search-field";
import { useEffect, useRef, useState } from "react";
import { resource } from "../api/client";
import { moscowNow } from "../model/availability";
import { useStaffConsultations } from "../model/provider";
import { defaults, keys, periodLabel, range, ReportFilters, type Options } from "./report-filters";
import { button, panel } from "./styles";

type Preview = {
  revision: string; registryLimit: number; years: number[]; options: Options; counts: Record<string, number>;
  items: { id: string; day: string | null; status: string; fullName: string; topic: string; group: string }[];
};
const delivery = {
  queued: "Отчёт в очереди. Бот пришлёт файл в личный чат. Можно закрыть приложение.",
  sent: "Бот отправил отчёт в личный чат.",
  failed: "Не удалось отправить отчёт. Откройте чат с ботом и нажмите /start или скачайте Excel здесь.",
  stale: "Заявки изменились. Обновите список и запросите отчёт заново.",
  too_large: "Отчёт слишком большой. Сократите период или скачайте только статистику.",
  unknown: "Не удалось проверить доставку. Проверьте личный чат с ботом.",
};
type Job = { id: string; status: keyof typeof delivery };

const statuses = {
  waiting: "Ожидают решения", needs_dates: "Ожидаются новые даты", scheduled: "Назначено", pending: "Итог не указан",
  conducted: "Проведено", no_show: "Неявки", declined: "Отказы", cancelled: "Отменено",
};

const plural = new Intl.PluralRules("ru");
function meetings(n: number) {
  const ending = plural.select(n);
  return ending === "one" ? "встреча проведена" : ending === "few" ? "встречи проведены" : "встреч проведено";
}

function quantity(n: number) {
  const ending = plural.select(n);
  return n + (ending === "one" ? " заявка" : ending === "few" ? " заявки" : " заявок");
}

export function Archive({ open, opening }: { open: (id: string) => void; opening: string }) {
  const { consultations, channels, inboxRevision } = useStaffConsultations();
  const [filters, setFilters] = useState(defaults);
  const [query, setQuery] = useState("");
  const [dialog, setDialog] = useState(false);
  const [includeRegistry, setIncludeRegistry] = useState(false);
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState("");
  const downloadAttempt = useRef(0);
  const [job, setJob] = useState<Job>();
  const queued = job?.status === "queued";
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  const [data, setData] = useState<{ key: string; report: Preview }>();
  const [failed, setFailed] = useState<{ key: string; message: string }>();
  const [loadingMore, setLoadingMore] = useState(false);
  const params = JSON.stringify({ basis: filters.basis, ...range(filters), search: query.trim(),
    ...Object.fromEntries(keys.map(key => [key, filters[key]])) });
  const now = moscowNow();
  const ended = consultations.filter(({ meeting }) => meeting && meeting.date + meeting.to <= now.date + now.time).length;
  const request = JSON.stringify([params, inboxRevision, retry, ended]);
  const report = data?.key === request ? data.report : undefined;
  const overLimit = includeRegistry && report && report.counts.total > report.registryLimit;
  const problem = failed?.key === request ? failed.message : "";
  const active = keys.filter(key => filters[key].length).length +
    Number(filters.period !== "all") + Number(filters.basis !== "submitted");

  useEffect(() => {
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const response = await resource("/api/archive", { mode: "preview", offset: 0, filters: JSON.parse(params) }, controller.signal);
        const result: Preview = await response.json();
        if (!controller.signal.aborted) { setData({ key: request, report: result }); setFailed(undefined); }
      } catch (e) {
        if (!controller.signal.aborted) setFailed({ key: request, message: e instanceof Error ? e.message : "Ошибка загрузки." });
      }
    }, query.trim() ? 250 : 0);
    return () => { controller.abort(); clearTimeout(timer); };
  }, [request, params, query]);

  useEffect(() => {
    if (!job || job.status !== "queued") return;
    const controller = new AbortController();
    let errors = 0;
    let timer: ReturnType<typeof setTimeout>;
    async function check(id: string) {
      if (!document.hidden) {
        try {
          const response = await resource("/api/archive?id=" + encodeURIComponent(id), undefined, controller.signal);
          const next: Job = await response.json();
          if (controller.signal.aborted) return;
          errors = 0;
          if (next.status !== "queued") {
            setJob(next);
            if (next.status === "stale") setRetry(n => n + 1);
            return;
          }
        } catch {
          if (controller.signal.aborted) return;
          if (++errors >= 3) {
            setJob({ id, status: "unknown" });
            return;
          }
        }
      }
      timer = setTimeout(() => void check(id), 5000);
    }
    timer = setTimeout(() => void check(job.id), 3000);
    return () => { controller.abort(); clearTimeout(timer); };
  }, [job]);

  function clearNotice() {
    downloadAttempt.current++;
    setNotice("");
    if (!queued) setJob(undefined);
    setError("");
  }

  async function loadMore() {
    if (!report || loadingMore) return;
    setLoadingMore(true);
    try {
      const response = await resource("/api/archive", {
        mode: "preview", filters: JSON.parse(params), offset: report.items.length, revision: report.revision,
      });
      const next: Preview = await response.json();
      setData(prev => prev?.key === request && prev.report === report
        ? { key: request, report: { ...next, items: [...report.items, ...next.items] } }
        : prev);
    } catch (e) {
      setFailed({ key: request, message: e instanceof Error ? e.message : "Не удалось загрузить заявки." });
    } finally { setLoadingMore(false); }
  }

  async function download(telegram = false) {
    if (!report?.items.length || pending || overLimit) return;
    setPending(true); clearNotice();
    const attempt = downloadAttempt.current;
    try {
      const app = window.Telegram?.WebApp;
      const native = !telegram && !!app?.downloadFile && !!app.isVersionAtLeast?.("8.0");
      const response = await resource("/api/archive", { mode: telegram ? "telegram" : "download",
        filters: JSON.parse(params), revision: report.revision, includeRegistry }, undefined, native);
      if (telegram) {
        setJob(await response.json() as Job);
        return;
      }
      const name = (includeRegistry ? "Реестр и статистика" : "Статистика") + " — " + periodLabel(filters) + ".xlsx";
      const fallback = channels.includes("telegram") ? "Можно получить Excel в чате с ботом." : "Обновите Telegram и повторите попытку.";
      if (native && app?.downloadFile) {
        const { ticket } = await response.json();
        if (typeof ticket !== "string" || !/^[a-f0-9]{64}$/.test(ticket)) throw new Error("Не удалось подготовить файл.");
        const url = new URL("/api/archive", location.origin);
        url.searchParams.set("ticket", ticket);
        setNotice("Подтвердите скачивание в Telegram. " + fallback);
        try {
          app.downloadFile({ url: url.href, file_name: name }, accepted => {
            if (downloadAttempt.current !== attempt) return;
            setNotice(accepted ? "Telegram принял запрос. Проверьте загрузки." : "Скачивание не подтверждено. " + fallback);
          });
        } catch {
          setNotice("");
          setError("Не удалось открыть окно скачивания. " + fallback);
        }
        return;
      }
      const url = URL.createObjectURL(await response.blob());
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = name;
      document.body.append(anchor);
      anchor.click(); anchor.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
      setNotice("Проверьте загрузки. " + fallback);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось скачать файл.");
      setRetry(n => n + 1);
    } finally { setPending(false); }
  }

  function reset() {
    setFilters(defaults()); setIncludeRegistry(false); setQuery(""); clearNotice();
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
      apply={value => { setFilters(value); setDialog(false); clearNotice(); }} close={() => setDialog(false)} />}
    {!!active && data && <div className="flex flex-wrap gap-2">
      {keys.flatMap(key => filters[key].map(value => <button key={key + value} disabled={pending}
        className="flex min-h-9 items-center gap-1 rounded-xl bg-brand-soft px-2 text-left text-sm text-brand-deep"
        onClick={() => { clearNotice(); setFilters({ ...filters, [key]: filters[key].filter(v => v !== value) }); }}>
        {data.report.options[key][value]}<X size={15} className="shrink-0"/>
      </button>))}
      <button disabled={pending} className="min-h-9 text-sm font-semibold text-brand" onClick={reset}>Сбросить всё</button>
    </div>}
    <SearchField label="Поиск в архиве" placeholder="ФИО, группа или тема" value={query} maxLength={100} disabled={pending}
      onChange={value => { setQuery(value); clearNotice(); }} />
    {problem ? <section role="alert" className={panel}><p>{problem}</p>
      <button className={button} onClick={() => setRetry(n => n + 1)}>Обновить список</button></section> :
    <section className={panel} aria-busy={!report}>
      <details className="group border-b border-line pb-3">
        <summary className="flex min-h-11 items-center gap-3">
          <span className="grow">
            <strong className="block text-lg">Сводка</strong>
            <span className="text-sm text-muted">{report
              ? quantity(report.counts.total) + " · " + report.counts.conducted + " " + meetings(report.counts.conducted)
              : "Обновляем…"}</span>
          </span>
          <ChevronDown className="text-muted group-open:rotate-180" size={18}/>
        </summary>
        <dl className="mt-3 divide-y divide-line">
          {Object.entries(statuses).map(([key, label]) => <div key={key} className="flex justify-between gap-2 py-2 text-sm">
            <dt>{label}</dt><dd className="font-semibold tabular-nums">{report?.counts[key] ?? "–"}</dd>
          </div>)}
        </dl>
      </details>
      <label className="flex min-h-11 cursor-pointer items-start gap-3">
        <input type="checkbox" className="mt-0.5 size-5 shrink-0 accent-brand" disabled={pending}
          checked={includeRegistry} onChange={event => {
            setIncludeRegistry(event.target.checked); clearNotice();
          }}/>
        <span className="grid gap-1">
          <span className="text-[15px] font-medium">Добавить реестр заявок</span>
          <span className="text-[13px] leading-snug text-muted">{includeRegistry
            ? "В файле будут ФИО, даты рождения, контакты и комментарии заявителей."
            : "Только статистика по институтам, темам и месяцам."}</span>
        </span>
      </label>
      <button className={button + " flex items-center justify-center gap-2 disabled:opacity-50"}
        disabled={pending || !report?.items.length || overLimit} onClick={() => download()}>
        <Download size={18}/>{pending ? "Готовим файл…" : !report ? "Обновляем…" : !report.items.length
          ? "Нет заявок для выгрузки" : "Скачать Excel · " + (includeRegistry ? "5 листов" : "4 листа")}
      </button>
      {notice && <p role="status" className="text-sm text-muted">{notice}</p>}
      {overLimit && <p role="alert" className="text-sm text-red-800">
        В реестр входит до {report.registryLimit.toLocaleString("ru-RU")} заявок. Сократите период или снимите флажок для полной статистики.
      </p>}
      {channels.includes("telegram") && !!report?.items.length && <button disabled={pending || queued || overLimit} onClick={() => download(true)}
        className="min-h-11 w-full rounded-xl border border-line font-semibold text-brand-deep disabled:opacity-50">
          {queued ? "Отчёт в очереди" : "Получить Excel в чате с ботом"}
        </button>}
      {job && <p role="status" className={queued ? "text-sm text-muted" :
        job.status === "sent" ? "text-sm text-success" : "text-sm text-red-800"}>{delivery[job.status]}</p>}
      {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
    </section>}
    {report && !!report.items.length && <h2 className="text-lg font-semibold">Заявки · {report.counts.total}</h2>}
    {report && !report.items.length && <div className="text-center text-muted"><p>Заявок не найдено</p>
      {(active > 0 || query) && <button onClick={reset} className="min-h-11 text-brand">Сбросить фильтры и поиск</button>}</div>}
    <ul className="request-list divide-y divide-line rounded-2xl border border-line bg-surface px-4 empty:hidden">{report?.items.map(item => <li key={item.id}>
      <button disabled={!!opening} className="flex w-full items-center justify-between gap-2 py-4 text-left"
        onClick={() => open(item.id)}>
        <span className="grid min-w-0 gap-1 wrap-anywhere">
          <span className="text-xs text-muted">{item.day ? item.day.split("-").reverse().join(".") : "Без даты"} · {item.status}</span>
          <strong>{item.fullName}</strong>
          <span className="text-sm text-muted">{[item.group, item.topic].filter(Boolean).join(" · ")}</span>
        </span>
        <ChevronRight size={18} className="shrink-0 text-muted" />
      </button>
    </li>)}</ul>
    {report && report.items.length < report.counts.total && <button className="min-h-12 w-full text-brand"
      disabled={loadingMore} onClick={loadMore}>{loadingMore ? "Загружаем…" : "Показать ещё"}
      <span className="ml-2 text-sm text-muted">{report.items.length} из {report.counts.total}</span>
    </button>}
  </main>;
}
