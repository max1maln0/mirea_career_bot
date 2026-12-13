"use client";

import { CalendarPlus, Pencil, Trash2 } from "lucide-react";
import { useState } from "react";
import { AvailabilityDialog } from "./availability-dialog";
import { IntervalText } from "./time-options";
import { dateCount, intervalLabel, maxIntervals, type Availability } from "../model/availability";

const intervalAction = "grid size-10 shrink-0 place-items-center rounded-xl text-brand-deep hover:bg-surface";

type AvailabilityFieldsProps = {
  intervals: Availability[];
  onChange: (intervals: Availability[]) => void;
};

export function AvailabilityFields({ intervals, onChange }: AvailabilityFieldsProps) {
  const [editing, setEditing] = useState<number | "new" | null>(null);

  function save(interval: Availability) {
    if (editing === "new" && intervals.length < maxIntervals) {
      onChange([...intervals, interval]);
    } else if (typeof editing === "number") {
      onChange(intervals.map((current, index) => index === editing ? interval : current));
    }
    setEditing(null);
  }

  return (
    <div className="grid gap-3">
      {intervals.length > 0 && (
        <ul className="space-y-2" aria-label="Удобные интервалы">
          {intervals.map((interval, index) => (
            <li key={interval.date + interval.from} className="flex items-center gap-1 rounded-xl bg-brand-soft px-1.5 py-1">
              <span className="min-w-0 grow pl-1 font-semibold"><IntervalText slot={interval}/></span>
              <button type="button" className={intervalAction} onClick={() => setEditing(index)}
                aria-label={"Изменить " + intervalLabel(interval)}>
                <Pencil className="size-4" aria-hidden="true" />
              </button>
              <button type="button" className={intervalAction}
                onClick={() => onChange(intervals.filter((_, itemIndex) => itemIndex !== index))}
                aria-label={"Удалить " + intervalLabel(interval)}>
                <Trash2 className="size-4" aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      )}

      {intervals.length < maxIntervals ? (
        <button type="button" onClick={() => setEditing("new")}
          className="flex min-h-12 items-center justify-center gap-2 rounded-xl border border-[#bfceef] bg-brand-soft px-3 text-[15px] font-semibold text-brand-deep hover:border-brand">
          <CalendarPlus className="size-5" aria-hidden="true" />
          {!intervals.length ? "Выбрать дату" : dateCount(intervals) < 2 ? "Добавить другой день" : "Добавить ещё вариант"}
        </button>
      ) : <p className="text-sm text-muted">Добавлено 3 из 3 вариантов.</p>}

      {editing !== null && (
        <AvailabilityDialog
          initial={typeof editing === "number" ? intervals[editing] : undefined}
          existing={intervals.filter((_, index) => index !== editing)}
          onSave={save}
          onClose={() => setEditing(null)}
        />
      )}
    </div>
  );
}
