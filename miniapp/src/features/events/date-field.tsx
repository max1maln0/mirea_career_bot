"use client";

import { ChevronDown, X } from "lucide-react";
import { useId, useRef, useState } from "react";
import { MonthGrid } from "@/components/month-grid";
import { moscowNow, readableDate } from "../consultations/model/availability";

type Props = {
  value: string;
  onChange: (day: string) => void;
  name: string;
  "aria-invalid": boolean;
  "aria-describedby"?: string;
  onInput: () => void;
};

export function EventDateField({ value, onChange, onInput, ...field }: Props) {
  const title = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const [month, setMonth] = useState(value.slice(0, 7));
  const [draft, setDraft] = useState(value);
  const today = moscowNow().date;
  const display = value.split("-").reverse().join(".");
  const selected = draft >= today && draft.startsWith(month) ? draft : "";

  function open() {
    const current = moscowNow().date;
    setMonth((value < current ? current : value).slice(0, 7));
    setDraft(value);
    dialog.current!.showModal();
    dialog.current!.querySelector("h2")?.focus({ preventScroll: true });
  }

  return <>
    <button type="button" {...field} aria-label={"Дата мероприятия, " + display}
      aria-haspopup="dialog" onClick={open}
      className="mt-1 flex min-h-12 w-full items-center justify-between rounded-xl border border-line bg-canvas px-3 text-base font-medium tabular-nums text-ink aria-invalid:border-red-600 aria-invalid:bg-red-50">
      {display}<ChevronDown size={17} className="text-muted" aria-hidden/>
    </button>
    <dialog ref={dialog} aria-labelledby={title}
      onClick={e => { if (e.target === e.currentTarget) e.currentTarget.close(); }}
      className="fixed inset-x-0 top-auto bottom-0 mx-auto my-0 max-h-[94dvh] w-full max-w-[28rem] rounded-t-3xl bg-surface text-ink backdrop:bg-ink/35 sm:inset-y-0 sm:my-auto sm:rounded-3xl">
      <div className="flex max-h-[94dvh] flex-col">
        <header className="flex items-center justify-between px-4 pt-3">
          <h2 id={title} tabIndex={-1} className="text-lg font-bold outline-none">Дата мероприятия</h2>
          <button type="button" aria-label="Закрыть календарь" className="grid size-11 place-items-center text-muted"
            onClick={() => dialog.current?.close()}><X size={20}/></button>
        </header>
        <div className="overflow-y-auto overscroll-contain px-4 py-2 text-base">
          <MonthGrid month={month} move={setMonth} select={setDraft} selected={selected} today={today}/>
        </div>
        <footer className="px-4 pt-2 pb-[calc(1rem+env(safe-area-inset-bottom))]">
          <button type="button" disabled={!selected} onClick={() => {
            dialog.current?.close();
            onChange(selected);
            onInput();
          }} className="min-h-12 w-full rounded-xl bg-brand text-base font-semibold text-white disabled:bg-brand-soft disabled:text-muted">
            {selected ? "Выбрать " + readableDate(selected) : "Выберите дату"}
          </button>
        </footer>
      </div>
    </dialog>
  </>;
}
