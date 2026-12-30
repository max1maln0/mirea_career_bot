"use client";

import { useEffect, useId, useRef } from "react";

export type Confirmation = { title: string; detail: string; label: string; positive?: boolean; confirm: () => void };

export function Confirm({ prompt, close }: { prompt: Confirmation; close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const element = dialog.current!;
    element.showModal();
    return () => element.close();
  }, []);
  return <dialog ref={dialog} aria-labelledby={id} aria-describedby={id + "-detail"}
    onCancel={event => { event.preventDefault(); close(); }}
    className="fixed inset-0 m-auto w-[calc(100%-2rem)] max-w-sm space-y-3 rounded-2xl bg-surface p-5 text-ink backdrop:bg-ink/35">
    <h2 id={id} className="text-xl font-bold">{prompt.title}</h2>
    <p id={id + "-detail"} className="text-[15px] text-muted wrap-anywhere">{prompt.detail}</p>
    <div className="flex flex-wrap justify-end gap-x-5 text-[15px] font-semibold">
      <button className="min-h-11 text-brand" onClick={close}>Отмена</button>
      <button className={prompt.positive ? "min-h-11 text-brand" : "min-h-11 text-red-800"} onClick={() => { close(); prompt.confirm(); }}>{prompt.label}</button>
    </div>
  </dialog>;
}
