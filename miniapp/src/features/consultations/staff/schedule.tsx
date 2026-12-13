"use client";

import { ChevronRight, Clock3, Plus, Trash2, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { moscowNow, readableDate, type DayClosure, type Hours, type ScheduleImpact } from "../model/availability";
import { useStaffConsultations } from "../model/provider";
import { ScheduleMonth } from "../ui/schedule-month";
import { button } from "./styles";

const timeField = "mt-1 block min-h-11 w-full min-w-0 rounded-xl border border-line bg-canvas px-2 text-base font-medium text-ink";
const dateTitle = new Intl.DateTimeFormat("ru-RU", { weekday: "long", day: "numeric", month: "long", timeZone: "UTC" });
const display = (p: Hours) => p.from + "–" + p.to;
const summary = (periods: Hours[] | null) => periods === null ? "Весь день" : periods.map(display).join(", ");
const byTime = (a: Hours, b: Hours) => a.from.localeCompare(b.from);
type Selection = { date: string; initial?: DayClosure };

function DayEditor({ date, initial, close }: Selection & { close: (notice?: string) => void }) {
  const { busy, consultations, closures, saveSchedule } = useStaffConsultations();
  const dialog = useRef<HTMLDialogElement>(null);
  const now = moscowNow();
  const occupied = consultations.flatMap(item => [item.meeting, item.proposal].flatMap(slot => {
    if (!slot || slot.date !== date || date + slot.to <= now.date + now.time) return [];
    if (slot === item.proposal && date + slot.from <= now.date + now.time) return [];
    return [slot];
  })).sort(byTime);
  const [whole, setWhole] = useState(initial ? initial.periods === null : !occupied.length);
  const [hours, setHours] = useState<Hours[]>(initial?.periods ?? [{ from: "", to: "" }]);
  const [error, setError] = useState("");
  const [impact, setImpact] = useState<ScheduleImpact>();
  const periods = whole ? null : [...hours].sort(byTime);
  const stale = closures[date]?.version !== initial?.version;
  const unchanged = initial && JSON.stringify(initial.periods) === JSON.stringify(periods);
  const incomplete = periods?.some(p => !p.from || !p.to);
  const overlap = occupied.find(slot => !periods || periods.some(p => p.from < slot.to && slot.from < p.to));
  const issue = stale ? "Расписание изменилось. Откройте дату заново." :
    incomplete ? "" :
    periods?.some(p => p.from >= p.to) ? "Укажите время окончания позже начала." :
    periods?.some((p, i) => i > 0 && p.from < periods[i - 1].to) ? "Интервалы пересекаются." :
    overlap ? "Время " + display(overlap) + " уже занято. Выберите другие часы или сначала перенесите встречу." : "";

  useEffect(() => {
    const el = dialog.current!;
    el.showModal();
    return () => el.close();
  }, []);

  function update(i: number, patch: Partial<Hours>) {
    setHours(rows => rows.map((row, index) => i === index ? { ...row, ...patch } : row));
    setError("");
  }

  async function save(next: Hours[] | null) {
    if (busy || stale) return;
    try {
      setError("");
      const warning = await saveSchedule({ date, version: initial?.version ?? null, periods: next,
        confirmation: impact?.confirmation });
      if (warning) {
        if (impact) setError("Состав заявок изменился. Проверьте числа ещё раз.");
        setImpact(warning);
        return;
      }
      close(readableDate(date) + (next?.length === 0 ? " · Ограничения сняты" : " · Расписание сохранено"));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось сохранить расписание.");
    }
  }

  return <dialog ref={dialog} aria-labelledby="schedule-date"
    onCancel={e => { e.preventDefault(); if (!busy) close(); }}
    className="fixed inset-x-0 top-auto bottom-0 mx-auto mb-0 max-h-[92dvh] w-full max-w-[30rem] rounded-t-3xl bg-surface text-ink backdrop:bg-ink/35 sm:top-1/2 sm:bottom-auto sm:-translate-y-1/2 sm:rounded-3xl">
    <div className="flex max-h-[91dvh] flex-col">
      <header className="flex items-center justify-between gap-2 px-4 pt-3">
        <h2 id="schedule-date" className="text-xl font-bold first-letter:uppercase">{dateTitle.format(new Date(date))}</h2>
        <button type="button" className="grid size-11 shrink-0 place-items-center text-muted" aria-label="Закрыть"
          disabled={busy} onClick={() => close()}><X size={21}/></button>
      </header>
      {impact ? <section role="alert" className="space-y-3 overflow-y-auto px-4 pt-1 pb-4">
        <p className="text-sm text-muted">{summary(periods)} · МСК</p>
        <div className="space-y-2 rounded-xl bg-attention-soft p-3 text-sm">
          <h3 className="font-semibold text-attention">На это время уже есть заявки</h3>
          <dl className="space-y-1 tabular-nums">
            <div className="flex justify-between gap-3"><dt>Затронуто заявок</dt><dd className="font-semibold">{impact.affected}</dd></div>
            <div className="flex justify-between gap-3"><dt>Останутся без вариантов</dt><dd className="font-semibold">{impact.lost}</dd></div>
            {impact.lost > 0 && <div className="flex justify-between gap-3"><dt>Уведомлений в Telegram</dt><dd className="font-semibold">{impact.notifications}</dd></div>}
          </dl>
        </div>
        <p className="text-sm text-muted">{impact.lost
          ? "Если все варианты станут недоступны, попросим студента выбрать новые даты. Заявка сохранится."
          : "У всех останется свободное время. Бот не будет отправлять уведомления."}
          {impact.notifications < impact.lost && " Если уведомления недоступны, студент увидит просьбу в кабинете."}
        </p>
      </section> : <fieldset disabled={busy || stale} className="min-w-0 space-y-4 overflow-y-auto px-4 pt-1 pb-4">
        <p className="text-sm text-muted">Закрыть приём · МСК</p>
        <div className="grid grid-cols-2 rounded-xl bg-canvas p-1 text-sm font-semibold text-muted">
          {["Весь день", "По часам"].map((label, index) => <button key={label} type="button"
            className="min-h-10 rounded-[10px] aria-pressed:bg-surface aria-pressed:text-brand aria-pressed:shadow-sm"
            aria-pressed={whole === (index === 0)} onClick={() => { setWhole(index === 0); setError(""); }}>{label}</button>)}
        </div>
        {occupied.length > 0 && <p className="rounded-xl bg-brand-soft px-3 py-2.5 text-sm text-brand-deep">
          Уже занято · {occupied.map(display).join(", ")}
        </p>}
        {whole ? <p className="text-sm text-muted">Студенты не смогут выбрать этот день для консультации.</p> :
          <div className="space-y-2">
            {hours.map((p, i) => <div key={i} className="flex items-end gap-2">
              <label className="min-w-0 flex-1 text-sm text-muted">С
                <input type="time" className={timeField} value={p.from} onChange={e => update(i, { from: e.target.value })}/>
              </label>
              <label className="min-w-0 flex-1 text-sm text-muted">До
                <input type="time" className={timeField} value={p.to} onChange={e => update(i, { to: e.target.value })}/>
              </label>
              {hours.length > 1 && <button type="button" aria-label={"Удалить интервал " + (i + 1)}
                className="grid size-11 place-items-center text-muted" onClick={() => {
                  setHours(rows => rows.filter((_, n) => n !== i)); setError("");
                }}><Trash2 size={18}/></button>}
            </div>)}
            <button type="button" disabled={incomplete} onClick={() => { setHours([...hours, { from: "", to: "" }]); setError(""); }}
              className="flex min-h-11 items-center gap-1 text-sm font-semibold text-brand disabled:text-muted disabled:opacity-60">
              <Plus size={18}/>Ещё интервал
            </button>
          </div>}
      </fieldset>}
      <footer className="space-y-2 border-t border-line px-4 pt-3 pb-[calc(1rem+env(safe-area-inset-bottom))]">
        {(issue || error) && <p role="alert" className="text-sm text-attention">{issue || error}</p>}
        {!unchanged && <button type="button" disabled={busy || !!issue || incomplete} onClick={() => void save(periods)}
          className={button + " disabled:opacity-50"}>
          {busy ? "Проверяем…" : impact ? "Подтвердить закрытие" : initial ? "Сохранить изменения" : whole ? "Закрыть весь день" : "Закрыть выбранные часы"}
        </button>}
        {impact ? <button type="button" disabled={busy} className="min-h-11 w-full font-semibold text-brand"
          onClick={() => { setImpact(undefined); setError(""); }}>Вернуться к выбору времени</button>
          : initial && <button type="button" disabled={busy || stale} onClick={() => void save([])}
          className={unchanged ? button : "min-h-11 w-full font-semibold text-brand"}>Снять ограничения на день</button>}
      </footer>
    </div>
  </dialog>;
}

export function Schedule() {
  const { closures } = useStaffConsultations();
  const today = moscowNow().date;
  const [month, setMonth] = useState(today.slice(0, 7));
  const [selection, setSelection] = useState<Selection>();
  const [notice, setNotice] = useState("");
  const dates = Object.keys(closures).filter(date => date.startsWith(month) && date >= today).sort();
  function open(date: string) {
    setNotice("");
    setSelection({ date, initial: closures[date] });
  }
  return <>
    <p className="text-sm text-muted">Выберите дату, чтобы закрыть приём на весь день или на несколько часов.</p>
    <section className="rounded-2xl border border-line bg-surface px-3 pt-2 pb-4">
      <ScheduleMonth month={month} manage move={value => { setMonth(value); setNotice(""); }} select={open}/>
    </section>
    {notice && <p role="status" className="text-sm font-medium text-success">{notice}</p>}
    {dates.length > 0 && <section>
      <h2 className="mb-1 text-lg font-semibold">Приём закрыт <span className="text-sm font-normal text-muted">· МСК</span></h2>
      <ul className="divide-y divide-line">{dates.map(date => <li key={date}>
        <button type="button" className="flex min-h-16 w-full items-center gap-3 py-2 text-left" onClick={() => open(date)}>
          <Clock3 size={18} className="shrink-0 text-brand"/>
          <span className="grid grow gap-0.5 text-sm"><strong>{readableDate(date)}</strong>
            <span className="text-muted">{summary(closures[date]!.periods)}</span></span>
          <ChevronRight className="shrink-0 text-muted" size={18}/>
        </button>
      </li>)}</ul>
    </section>}
    {selection && <DayEditor {...selection} close={message => { setSelection(undefined); setNotice(message ?? ""); }}/>}
  </>;
}
