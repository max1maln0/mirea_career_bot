"use client";

import { ChevronDown, X } from "lucide-react";
import { useId, useRef, useState } from "react";

const numbers = (count: number, step = 1) =>
  Array.from({ length: count }, (_, i) => String(i * step).padStart(2, "0"));
const hours = numbers(24);
const minutes = numbers(12, 5);
const exactMinutes = numbers(60);

function Choices({ label, options, selected, pick }: {
  label: string; options: string[]; selected: string; pick: (value: string) => void;
}) {
  return <div role="group" aria-label={label} className="grid grid-cols-6 gap-1.5">
    {options.map(n => <button key={n} type="button" aria-pressed={selected === n}
      onClick={() => pick(n)}
      className="min-h-11 rounded-xl bg-canvas text-base font-medium tabular-nums hover:bg-brand-soft aria-pressed:bg-brand aria-pressed:text-white">
      {n}
    </button>)}
  </div>;
}

type Props = {
  label: string;
  value: string;
  onChange: (value: string) => void;
  name?: string;
  "aria-invalid"?: boolean;
  "aria-describedby"?: string;
  onInput?: () => void;
};

export function TimeField({ label, value, onChange, onInput, ...field }: Props) {
  const title = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const [hour, setHour] = useState("");
  const [minute, setMinute] = useState("00");
  const [exact, setExact] = useState(false);

  function open() {
    const [h, m = "00"] = value.split(":");
    setHour(h);
    setMinute(m);
    setExact(!minutes.includes(m));
    dialog.current!.showModal();
  }

  return <>
    <button type="button" {...field} aria-label={label + ", " + (value || "выбрать время")}
      aria-haspopup="dialog" onClick={open}
      className="mt-1 flex min-h-12 w-full items-center justify-between rounded-xl border border-line bg-canvas px-3 text-base font-medium tabular-nums text-ink aria-invalid:border-red-600 aria-invalid:bg-red-50">
      <span className={value ? "" : "text-muted"}>{value || "––:––"}</span>
      <ChevronDown size={17} className="text-muted" aria-hidden/>
    </button>
    <dialog ref={dialog} aria-labelledby={title} onCancel={e => e.stopPropagation()}
      onClick={e => {
        e.stopPropagation();
        if (e.target === e.currentTarget) e.currentTarget.close();
      }}
      className="fixed inset-x-0 top-auto bottom-0 mx-auto my-0 max-h-[94dvh] w-full max-w-[28rem] rounded-t-3xl bg-surface text-ink backdrop:bg-ink/35 sm:inset-y-0 sm:my-auto sm:rounded-3xl">
      <div className="flex max-h-[94dvh] flex-col text-sm font-semibold">
        <header className="flex items-center justify-between px-4 pt-3">
          <h2 id={title} className="text-lg font-bold">{label}</h2>
          <button type="button" aria-label="Закрыть выбор времени" className="grid size-11 place-items-center text-muted"
            onClick={() => dialog.current?.close()}><X size={20}/></button>
        </header>
        <div className="overflow-y-auto overscroll-contain px-4 pb-4">
          <p className="mb-2 text-muted">Часы</p>
          <Choices label="Часы" options={hours} selected={hour} pick={setHour}/>
          <div className="mt-2 flex items-center justify-between">
            <p className="text-muted">Минуты</p>
            <button type="button" aria-pressed={exact} className="min-h-11 text-brand" onClick={() => setExact(!exact)}>
              {exact ? "Шаг 5 минут" : "Все минуты"}
            </button>
          </div>
          <Choices label="Минуты" options={exact ? exactMinutes : minutes} selected={minute} pick={setMinute}/>
        </div>
        <footer className="border-t border-line px-4 pt-3 pb-[calc(1rem+env(safe-area-inset-bottom))]">
          <button type="button" disabled={!hour} onClick={() => {
            dialog.current?.close();
            onChange(hour + ":" + minute);
            onInput?.();
          }} className="min-h-12 w-full rounded-xl bg-brand text-base text-white tabular-nums">
            {hour ? "Выбрать " + hour + ":" + minute : "Выберите час"}
          </button>
        </footer>
      </div>
    </dialog>
  </>;
}
