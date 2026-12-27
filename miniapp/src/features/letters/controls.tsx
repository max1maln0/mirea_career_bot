import { ArrowLeft, LoaderCircle } from "lucide-react";
import { useEffect, useId, useRef, useState, type FormEvent, type ReactNode } from "react";

export const primary = "flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-brand px-3 font-semibold text-white";
export const secondary = "flex min-h-12 w-full items-center justify-center gap-2 rounded-xl border border-line bg-surface px-3 font-semibold text-brand";
export const input = "block min-h-12 w-full min-w-0 rounded-xl border border-line bg-surface px-3 py-2.5 leading-snug text-ink aria-invalid:border-red-700";
export const link = "inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-brand";

export function Back({ label, onClick, disabled }: { label: string; onClick: () => void; disabled?: boolean }) {
  return <button type="button" className={link} disabled={disabled} onClick={onClick}>
    <ArrowLeft size={17} aria-hidden="true"/>{label}
  </button>;
}

export function Status({ children }: { children: ReactNode }) {
  return <span role="status" className="flex items-center justify-center gap-2">
    <LoaderCircle aria-hidden="true" size={18} className="motion-safe:animate-spin"/>{children}
  </span>;
}

export function Generating() {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = window.setTimeout(() => setSlow(true), 5000);
    return () => window.clearTimeout(timer);
  }, []);
  return <Status>
    <span className="py-2 leading-tight">
      Составляем письмо…
      {slow && <span className="mt-1 block text-xs font-normal">Это может занять до 30 секунд</span>}
    </span>
  </Status>;
}

export function Notice({ error, retry }: { error: string; retry?: () => void }) {
  return error && <div role="alert" className="rounded-xl bg-red-50 px-3 py-2 text-sm text-red-900">
    {error}
    {retry && <button type="button" className={link + " ml-2"} onClick={retry}>Повторить</button>}
  </div>;
}

type FieldProps = {
  label: string; value: string; change: (text: string) => void; hint?: string;
  min?: number; max: number; rows?: number; attempted?: boolean; optional?: boolean; showOptional?: boolean;
};

export function Field({ label, value, change, hint, min = 2, max, rows, attempted, optional, showOptional }: FieldProps) {
  const id = useId();
  const length = Array.from(value).length;
  const error = length > max ? "Сократи текст до " + max + " символов."
    : !optional && !value.trim() ? "Заполни поле."
    : value.trim() && Array.from(value.trim()).length < min ? "Минимум " + min + " символа." : "";
  const visible = error && (attempted || length > max);
  const props = {
    id, value, required: !optional, "data-invalid": !!error, "aria-invalid": !!visible, "aria-describedby": id + "-hint",
    placeholder: hint, onChange: (event: FormEvent<HTMLInputElement | HTMLTextAreaElement>) => change(event.currentTarget.value),
  };
  return <div className="min-w-0">
    <label htmlFor={id} className="mb-1.5 block text-[15px] font-semibold">
      {label}{showOptional && <span className="text-sm font-normal text-muted"> · необязательно</span>}
    </label>
    {rows ? <textarea {...props} rows={rows} className={input + " resize-y"}/> : <input {...props} className={input}/>}
    <div id={id + "-hint"} className="mt-1 flex justify-end gap-2 text-xs text-muted">
      {visible && <span role="alert" className="mr-auto text-sm text-red-800">{error}</span>}
      {(rows || length > max) && <span className="shrink-0 tabular-nums">{length} / {max}</span>}
    </div>
  </div>;
}

export function Form({ children, submit }: { children: (attempted: boolean) => ReactNode; submit: () => void }) {
  const [attempted, setAttempted] = useState(false);
  return <form className="space-y-4" method="post" autoComplete="off" noValidate onSubmit={event => {
    event.preventDefault();
    const field = event.currentTarget.querySelector<HTMLElement>('[data-invalid="true"]');
    setAttempted(!!field);
    if (field) field.focus();
    else submit();
  }}>{children(attempted)}</form>;
}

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
