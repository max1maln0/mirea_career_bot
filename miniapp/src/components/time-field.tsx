"use client";

import { ChevronDown, X } from "lucide-react";
import { useId, useLayoutEffect, useRef, useState, type RefObject } from "react";

const digits = (n: number) => String(n).padStart(2, "0");
const row = 44;

function position(el: HTMLDivElement) {
  return Math.max(0, Math.min(el.childElementCount - 1, Math.round(el.scrollTop / row)));
}

function Wheel({ label, count, initial, rail }: {
  label: string; count: number; initial: number; rail: RefObject<HTMLDivElement | null>;
}) {
  const [selected, setSelected] = useState(initial);
  useLayoutEffect(() => {
    rail.current!.scrollTop = initial * row;
  }, [initial, rail]);

  function move(index: number) {
    rail.current!.scrollTop = index * row;
  }

  return <div ref={rail} role="spinbutton" tabIndex={0} aria-label={label}
    aria-valuemin={0} aria-valuemax={count - 1} aria-valuenow={selected}
    onScroll={e => setSelected(position(e.currentTarget))}
    onKeyDown={e => {
      const keys: Record<string, number> = {
        ArrowUp: selected - 1, ArrowDown: selected + 1, Home: 0, End: count - 1,
        PageUp: selected - 5, PageDown: selected + 5,
      };
      if (e.key in keys) { e.preventDefault(); move(keys[e.key]); }
    }}
    style={{ height: row * 5, paddingBlock: row * 2, scrollbarWidth: "none",
      maskImage: "linear-gradient(transparent, black 36%, black 64%, transparent)" }}
    className="relative flex-1 snap-y snap-mandatory touch-pan-y overflow-y-auto overscroll-contain rounded-xl outline-brand select-none [&::-webkit-scrollbar]:hidden">
    {Array.from({ length: count }, (_, i) =>
      <div key={i} aria-hidden="true" style={{ height: row }} onClick={() => move(i)}
        className={"grid cursor-pointer snap-center place-items-center tabular-nums motion-safe:transition-transform " +
          (i === selected ? "text-[28px] font-semibold text-brand-deep" : "scale-90 text-[26px] font-medium text-muted")}>
        {digits(i)}
      </div>)}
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
  const hours = useRef<HTMLDivElement>(null);
  const minutes = useRef<HTMLDivElement>(null);
  const [start, setStart] = useState<number[]>();

  function open() {
    dialog.current!.showModal();
    dialog.current!.querySelector("h2")?.focus({ preventScroll: true });
    setStart((value || "12:00").split(":").map(Number));
  }

  return <>
    <button type="button" {...field} aria-label={label + ", " + (value || "выбрать время")}
      aria-haspopup="dialog" onClick={open}
      className="mt-1 flex min-h-12 w-full items-center justify-between rounded-xl border border-line bg-canvas px-3 text-base font-medium tabular-nums text-ink aria-invalid:border-red-600 aria-invalid:bg-red-50">
      <span className={value ? "" : "text-muted"}>{value || "––:––"}</span>
      <ChevronDown size={17} className="text-muted" aria-hidden/>
    </button>
    <dialog ref={dialog} onClose={e => { if (!e.currentTarget.open) setStart(undefined); }} aria-labelledby={title} onCancel={e => e.stopPropagation()}
      onClick={e => {
        e.stopPropagation();
        if (e.target === e.currentTarget) e.currentTarget.close();
      }}
      className="fixed inset-x-0 top-auto bottom-0 mx-auto my-0 max-h-[94dvh] w-full max-w-[28rem] rounded-t-3xl bg-surface text-ink backdrop:bg-ink/35 sm:inset-y-0 sm:my-auto sm:rounded-3xl">
      <div className="flex max-h-[94dvh] flex-col text-sm font-semibold">
        <header className="flex items-center justify-between px-4 pt-3">
          <h2 id={title} tabIndex={-1} className="text-lg font-bold outline-none">{label}</h2>
          <button type="button" aria-label="Закрыть выбор времени" className="grid size-11 place-items-center text-muted"
            onClick={() => dialog.current?.close()}><X size={20}/></button>
        </header>
        {start && <div className="overflow-y-auto overscroll-contain px-5 py-2">
          <div className="relative mx-auto flex max-w-[18rem] justify-center px-6">
            <div aria-hidden className="pointer-events-none absolute inset-x-0 top-1/2 grid h-12 -translate-y-1/2 place-items-center rounded-2xl bg-brand-soft text-2xl font-semibold text-brand-deep">:</div>
            <Wheel label="Часы" count={24} initial={start[0]} rail={hours}/>
            <Wheel label="Минуты" count={60} initial={start[1]} rail={minutes}/>
          </div>
        </div>}
        <footer className="px-4 pt-1 pb-[calc(1rem+env(safe-area-inset-bottom))]">
          <button type="button" onClick={() => {
            const next = digits(position(hours.current!)) + ":" + digits(position(minutes.current!));
            dialog.current?.close();
            onChange(next);
            onInput?.();
          }} className="min-h-12 w-full rounded-xl bg-brand text-base text-white">
            Готово
          </button>
        </footer>
      </div>
    </dialog>
  </>;
}
