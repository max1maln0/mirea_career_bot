"use client";

import { Download, Search, ChevronRight } from "lucide-react";
import { useState } from "react";
import { resource } from "../api/client";
import { isPastMeeting, statusLabels, type StaffSummary } from "../model/consultation";
import { useStaffConsultations } from "../model/provider";
import { button, panel } from "./styles";

const states: Record<string, string> = { ...statusLabels, past: "Время прошло", move: "Запрошен перенос" };
function state(item: StaffSummary) {
  return item.rescheduleOptions ? "move" : isPastMeeting(item) ? "past" : item.status;
}

export function Archive({ open, opening }: { open: (id: string) => void; opening: string }) {
  const { consultations, channels } = useStaffConsultations();
  const [period, setPeriod] = useState("all");
  const [status, setStatus] = useState("");
  const [query, setQuery] = useState("");
  const [pending, setPending] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");
  const years = [...new Set(consultations.map((item) => item.submitted?.slice(0,4) ?? "unknown"))].sort().reverse();
  const records = consultations.filter((item) => period === "all" || period === (item.submitted?.slice(0,4) ?? "unknown"));
  const visible = records.filter((item) => (!status || state(item) === status) &&
    [item.fullName, item.group, item.topic].join(" ").toLowerCase().includes(query.trim().toLowerCase()));

  async function download(telegram = false) {
    setPending(true); setError(""); setSent(false);
    try {
      const response = await resource("/api/archive?period=" + period, telegram ? {} : undefined);
      if (telegram) { setSent(true); return; }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "consultations-" + period + ".xlsx";
      document.body.append(anchor);
      anchor.click(); anchor.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (e) { setError(e instanceof Error ? e.message : "Не удалось скачать файл."); }
    finally { setPending(false); }
  }

  return <main className="space-y-4">
    <h1 className="text-3xl font-bold tracking-tight">Архив заявок</h1>
    <section className={panel}>
      <label className="block text-sm font-semibold">Год подачи
        <select className="mt-1 min-h-12 w-full rounded-xl border border-line bg-canvas px-3 text-base"
          value={period} disabled={pending} onChange={(e) => { setPeriod(e.target.value); setSent(false); }}>
          <option value="all">За всё время</option>
          {years.map((y) => <option value={y} key={y}>{y === "unknown" ? "Без даты" : y}</option>)}
        </select>
      </label>
      <button className={button + " flex items-center justify-center gap-2"} disabled={pending || !records.length} onClick={() => download()}>
        <Download size={18}/>{pending ? "Готовим файл…" : "Скачать Excel"}
      </button>
      {channels.includes("telegram") && <button disabled={pending || !records.length} onClick={() => download(true)}
        className="min-h-11 w-full rounded-xl border border-line font-semibold text-brand-deep">Получить Excel в личном чате с ботом</button>}
      {sent && <p role="status" className="text-sm text-success">Файл отправлен в личный чат с ботом.</p>}
      <p className="text-sm text-muted">В Excel войдут все заявки за выбранный период, включая отменённые. Всего {records.length}.</p>
      {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
    </section>
    <div className="flex items-center gap-2 rounded-xl border border-line bg-surface px-3">
      <Search size={18} className="text-muted" />
      <input type="search" aria-label="Поиск в архиве" placeholder="ФИО, группа или тема" className="min-h-12 min-w-0 grow"
        value={query} onChange={(e) => setQuery(e.target.value)}/>
    </div>
    <select aria-label="Статус заявки" className="min-h-11 w-full rounded-xl border border-line bg-surface px-3"
      value={status} onChange={(e) => setStatus(e.target.value)}>
      <option value="">Все статусы</option>
      {Object.entries(states).map(([key, text]) => <option key={key} value={key}>{text}</option>)}
    </select>
    {visible.length === 0 && <p className="p-4 text-center text-muted">Заявок не найдено</p>}
    <ul className="space-y-2">{visible.map((item) => <li key={item.id}>
      <button disabled={!!opening} className="flex w-full items-center justify-between gap-2 rounded-2xl border border-line bg-surface p-4 text-left"
        onClick={() => open(item.id)}>
        <span className="grid min-w-0 gap-1 wrap-anywhere">
          <span className="text-xs text-muted">{item.submitted ? item.submitted.slice(0,10).split("-").reverse().join(".") : "Без даты"} · {states[state(item)]}</span>
          <strong>{item.fullName}</strong>
          <span className="text-sm text-muted">{item.group} · {item.topic}</span>
        </span>
        <ChevronRight size={18} className="shrink-0 text-muted" />
      </button>
    </li>)}</ul>
  </main>;
}
