"use client";

import { X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { closureIssue, bookable, dateCount, maxIntervals, intervalError, moscowNow, readableDate, type Availability } from "../model/availability";
import { useClosures } from "../model/provider";
import { ScheduleMonth } from "./schedule-month";

const iconButton = "grid size-10 place-items-center rounded-xl text-brand-deep hover:bg-brand-soft disabled:opacity-35";
const primaryButton = "min-h-12 w-full rounded-xl bg-brand px-4 font-semibold text-white hover:bg-brand-deep disabled:bg-brand-soft disabled:text-muted";

type AvailabilityDialogProps = {
  initial?: Availability;
  existing: Availability[];
  conflict?: (slot: Availability) => Availability | undefined;
  onSave: (interval: Availability) => void;
  onClose: () => void;
};

export function AvailabilityDialog({ initial, existing, conflict, onSave, onClose }: AvailabilityDialogProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  const needsAnotherDay = existing.length === maxIntervals - 1 && dateCount(existing) === 1;
  const closures = useClosures();
  const today = moscowNow().date;
  const exclude = needsAnotherDay ? existing[0].date : undefined;
  const unavailable = (value: string) => !bookable(value) || value === exclude || closures[value]?.periods === null;
  const [date, setDate] = useState(initial?.date ?? "");
  const [from, setFrom] = useState(initial?.from ?? "10:00");
  const [to, setTo] = useState(initial?.to ?? "12:00");
  const [step, setStep] = useState<"date" | "time">("date");
  const [month, setMonth] = useState(() => (initial && initial.date >= today ? initial.date : today).slice(0, 7));
  const [error, setError] = useState<string>();
  const occupied = from < to && from ? conflict?.({ date, from, to }) : undefined;
  const blocked = from && from < to ? closureIssue({ date, from, to }, closures) : undefined;
  const periods = closures[date]?.periods;
  const restriction = periods?.length ? <p className="rounded-xl bg-canvas px-3 py-2 text-sm text-muted">
    Нет приёма · {periods.map(p => p.from + "–" + p.to).join(", ")} МСК
  </p> : null;

  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  function save() {
    const interval = { date, from, to };
    const problem = intervalError(interval, existing);
    if (problem) {
      setError(problem);
      return;
    }
    if (occupied || blocked) return;
    onSave(interval);
  }

  return (
    <dialog
      ref={dialog}
      aria-labelledby="availability-title"
      onKeyDown={event => {
        if (event.key === "Enter" && event.target instanceof HTMLInputElement) {
          event.preventDefault();
          save();
        }
      }}
      onCancel={(event) => { event.preventDefault(); onClose(); }}
      className="fixed inset-x-0 top-auto bottom-0 mx-auto my-0 max-h-[90dvh] w-full max-w-[30rem] overflow-auto rounded-t-3xl border border-line bg-surface p-0 text-ink backdrop:bg-ink/35 sm:top-1/2 sm:bottom-auto sm:-translate-y-1/2 sm:rounded-3xl"
    >
      <div className="space-y-4 p-4 pb-[calc(1rem+env(safe-area-inset-bottom))] sm:p-5">
        <div aria-hidden="true" className="mx-auto h-1 w-9 rounded-full bg-[#d5deed] sm:hidden"/>
        <header className="flex items-center justify-between gap-2">
          <h2 id="availability-title" className="text-[22px] font-bold">
            {step === "date" ? "Дата встречи" : "Время встречи"}
          </h2>
          <button type="button" onClick={onClose} className={iconButton} aria-label="Закрыть">
            <X className="size-5" aria-hidden="true" />
          </button>
        </header>

        {step === "date" ? (
          <>
            <ScheduleMonth month={month} selected={date} exclude={exclude}
              select={value => { setDate(value); setError(undefined); }}
              move={value => { setMonth(value); setDate(""); setError(undefined); }}/>
            {restriction}
            <p className="text-sm text-muted">{needsAnotherDay ? "Выбери другой рабочий день." : "По выходным и праздникам консультаций нет."}</p>
            <button type="button" disabled={!date || date < today || unavailable(date)} onClick={() => setStep("time")} className={primaryButton}>
              {date && date >= today && !unavailable(date) ? "Выбрать " + readableDate(date) : "Выбрать дату"}
            </button>
          </>
        ) : (
          <>
            <div className="flex items-center justify-between gap-2 rounded-xl bg-brand-soft px-4 py-3">
              <span className="font-semibold">{readableDate(date)}</span>
              <button type="button" onClick={() => setStep("date")} className="min-h-8 text-sm font-semibold text-brand-deep underline underline-offset-4">
                Изменить дату
              </button>
            </div>
            {restriction}
            <div className="grid grid-cols-2 gap-3">
              <label className="grid min-w-0 gap-1 text-sm font-semibold">
                С
                <input type="time" value={from} onChange={(event) => { setFrom(event.target.value); setError(undefined); }}
                  className="min-h-12 min-w-0 rounded-xl border border-line bg-canvas px-2 text-base" />
              </label>
              <label className="grid min-w-0 gap-1 text-sm font-semibold">
                До
                <input type="time" value={to} onChange={(event) => { setTo(event.target.value); setError(undefined); }}
                  className="min-h-12 min-w-0 rounded-xl border border-line bg-canvas px-2 text-base" />
              </label>
            </div>
            {!restriction && <p className="text-sm text-muted">Московское время</p>}
            {error ? <p role="alert" className="text-sm text-red-800">{error}</p> : blocked ?
              <p role="status" className="text-sm text-attention">{periods ? "Выбранное время пересекается с перерывом." : blocked}</p> : occupied &&
              <p role="status" className="text-sm text-attention">Занято с {occupied.from} до {occupied.to}. Выберите другое время.</p>}
            <button type="button" disabled={!!occupied || !!blocked} onClick={save} className={primaryButton}>{initial ? "Сохранить интервал" : "Добавить интервал"}</button>
          </>
        )}
      </div>
    </dialog>
  );
}
