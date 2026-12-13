"use client";

import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { bookable, dateCount, maxIntervals, intervalError, moscowNow, readableDate, type Availability } from "../model/availability";

const weekdays = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];
const monthLabel = new Intl.DateTimeFormat("ru-RU", { month: "long", year: "numeric", timeZone: "UTC" });
const longDate = new Intl.DateTimeFormat("ru-RU", {
  dateStyle: "full",
  timeZone: "UTC",
});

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
  const unavailable = (value: string) => !bookable(value) || (needsAnotherDay && existing[0].date === value);
  const [today] = useState(() => moscowNow().date);
  const [date, setDate] = useState(initial?.date ?? "");
  const [from, setFrom] = useState(initial?.from ?? "10:00");
  const [to, setTo] = useState(initial?.to ?? "12:00");
  const [step, setStep] = useState<"date" | "time">("date");
  const [month, setMonth] = useState(() => {
    const start = initial && initial.date >= today ? initial.date : today;
    return new Date(start.slice(0, 7) + "-01T00:00:00Z");
  });
  const [error, setError] = useState<string>();
  const occupied = from < to && from ? conflict?.({ date, from, to }) : undefined;
  const year = month.getUTCFullYear();
  const monthIndex = month.getUTCMonth();
  const leadingDays = (month.getUTCDay() + 6) % 7;
  const dayCount = new Date(Date.UTC(year, monthIndex + 1, 0)).getUTCDate();
  const canGoBack = month.toISOString().slice(0, 7) > today.slice(0, 7);

  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  function moveMonth(delta: number) {
    setMonth(new Date(Date.UTC(year, monthIndex + delta, 1)));
    setDate("");
    setError(undefined);
  }

  function save() {
    const interval = { date, from, to };
    const problem = intervalError(interval, existing);
    if (problem) {
      setError(problem);
      return;
    }
    if (occupied) return;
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
            <div className="flex items-center justify-between">
              <button type="button" className={iconButton} disabled={!canGoBack}
                onClick={() => moveMonth(-1)}
                aria-label="Предыдущий месяц">
                <ChevronLeft className="size-5" aria-hidden="true" />
              </button>
              <p className="font-semibold capitalize" aria-live="polite">{monthLabel.format(month)}</p>
              <button type="button" className={iconButton}
                onClick={() => moveMonth(1)}
                aria-label="Следующий месяц">
                <ChevronRight className="size-5" aria-hidden="true" />
              </button>
            </div>

            <div className="grid grid-cols-7 gap-1" role="group" aria-label="Календарь">
              {weekdays.map((day) => <span key={day} className="pb-1 text-center text-xs font-medium text-muted">{day}</span>)}
              {Array.from({ length: leadingDays }, (_, index) => <span key={"empty-" + index} aria-hidden="true" />)}
              {Array.from({ length: dayCount }, (_, index) => {
                const day = index + 1;
                const value = new Date(Date.UTC(year, monthIndex, day)).toISOString().slice(0, 10);
                const selected = value === date;
                return (
                  <button key={value} type="button" disabled={value < today || unavailable(value)} aria-pressed={selected}
                    aria-current={value === today ? "date" : undefined}
                    aria-label={longDate.format(new Date(value + "T00:00:00Z"))}
                    onClick={() => { setDate(value); setError(undefined); }}
                    className={"grid min-h-10 place-items-center rounded-xl text-sm font-semibold disabled:text-muted disabled:opacity-40 " +
                      (selected ? "bg-brand text-white" : "enabled:bg-[#edf3ff] enabled:text-brand-deep enabled:hover:bg-blue-100")}>
                    {day}
                  </button>
                );
              })}
            </div>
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
            <p className="text-sm text-muted">Московское время</p>
            {error ? <p role="alert" className="text-sm text-red-800">{error}</p> : occupied &&
              <p role="status" className="text-sm text-attention">Занято с {occupied.from} до {occupied.to}. Выберите другое время.</p>}
            <button type="button" disabled={!!occupied} onClick={save} className={primaryButton}>{initial ? "Сохранить интервал" : "Добавить интервал"}</button>
          </>
        )}
      </div>
    </dialog>
  );
}
