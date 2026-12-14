import { Check, Pencil, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { SearchField } from "@/components/search-field";
import { directionError, programmes } from "./directions";

type Props = {
  institute: string;
  course: string;
  value: string;
  onPick: (value: string) => void;
};

function DirectionSheet({ institute, course, value, onPick, close }: Props & { close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const choices = programmes(institute, course);
  const [query, setQuery] = useState("");
  const [manual, setManual] = useState(!choices.length);
  const [custom, setCustom] = useState(choices.includes(value) ? "" : value);
  const [problem, setProblem] = useState("");
  const term = query.trim().toLowerCase();
  const results = choices.filter(label => label.toLowerCase().includes(term) ||
    (/^\d+$/.test(term) && label.split(" ")[0].replaceAll(".", "").includes(term)));
  const heading = course === "Аспирантура" ? "Научные специальности" : "Направления · " + institute;
  const height = choices.length <= 4 ? "h-[min(82dvh,30rem)]" : "h-[min(82dvh,40rem)]";

  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);

  function save() {
    const next = custom.trim().replace(/\s+/g, " ");
    const error = directionError(next, institute, course);
    if (error) setProblem(error);
    else onPick(next);
  }

  return <dialog ref={ref} aria-label={heading} onCancel={close}
    onKeyDown={e => {
      if (e.key === "Enter" && e.target instanceof HTMLInputElement) {
        e.preventDefault();
        if (manual) save();
        else if (results.length === 1) onPick(results[0]);
      }
    }}
    className="fixed inset-x-0 top-auto bottom-0 mx-auto my-0 w-full max-w-[30rem] rounded-t-3xl bg-white text-ink backdrop:bg-ink/35 sm:top-1/2 sm:bottom-auto sm:-translate-y-1/2 sm:rounded-3xl">
    <div className={"flex max-h-[88dvh] flex-col px-4 pt-3 pb-[max(1rem,env(safe-area-inset-bottom))] " + (manual ? "" : height)}>
      <header className="mb-3 flex shrink-0 items-center justify-between">
        <h2 className="text-xl font-bold">{heading}</h2>
        <button type="button" className="grid size-11 shrink-0 place-items-center" aria-label="Закрыть" onClick={close}><X size={20}/></button>
      </header>
      {manual ? <div className="space-y-3 overflow-y-auto p-1">
        <label className="block">Код или название направления
          <input className="mt-2 min-h-12 w-full rounded-xl border border-line bg-canvas px-3" maxLength={160}
            placeholder="Введи код или название" value={custom} aria-invalid={!!problem}
            onChange={e => { setCustom(e.target.value); setProblem(""); }}/>
        </label>
        {problem && <p role="alert" className="font-normal text-red-800">{problem}</p>}
        <button className="min-h-12 w-full rounded-xl bg-brand text-white" type="button" onClick={save}>Выбрать</button>
        {!!choices.length && <button className="min-h-11 w-full text-brand" type="button" onClick={() => setManual(false)}>К списку</button>}
      </div> : <>
        <div className="shrink-0 pb-2 font-normal">
          <SearchField label="Поиск направления" placeholder="Код или название" value={query} onChange={setQuery}/>
        </div>
        <div key={term} className="grow space-y-0.5 overflow-y-auto overscroll-contain">
          {results.map(label => <button type="button" key={label} onClick={() => onPick(label)}
            aria-pressed={value === label}
            className="flex w-full items-center gap-2 rounded-xl px-2.5 py-3 text-left font-medium hover:bg-canvas aria-pressed:bg-brand-soft aria-pressed:text-brand-deep focus-visible:-outline-offset-2">
            <span className="min-w-0 grow">
              <span className="mb-0.5 block text-[13px] text-brand tabular-nums">
                {label.split(" ")[0]}
                {!course && (label.startsWith(".04.", 2) ? " · Магистратура" :
                  label.startsWith(".05.", 2) ? " · Специалитет" : " · Бакалавриат")}
              </span>
              <span className="block text-base leading-snug">{label.slice(label.indexOf(" ") + 1)}</span>
            </span>
            {value === label && <Check size={19} className="shrink-0 text-brand"/>}
          </button>)}
          {!results.length && <p className="py-5 text-center font-normal text-muted" role="status">Ничего не найдено</p>}
        </div>
        <button type="button" className="flex min-h-12 shrink-0 items-center gap-2 border-t border-line text-brand"
          onClick={() => { setManual(true); setCustom(query || custom); }}>
          <Pencil size={16}/>Нет в списке? Ввести вручную
        </button>
      </>}
    </div>
  </dialog>;
}

export function DirectionPicker({ id, error, ...props }: Props & { id: string; error?: string }) {
  const [open, setOpen] = useState(false);
  return <>
    <input type="hidden" name="direction" value={props.value}/>
    <button id={id} type="button" disabled={!props.institute} aria-haspopup="dialog" aria-invalid={!!error}
      aria-describedby={error ? id + "-error" : undefined}
      data-empty={!props.value}
      className="direction-picker min-h-12 w-full rounded-xl border border-[#d7dfeb] bg-[#fafbfd] text-base font-normal aria-invalid:border-red-600 aria-invalid:bg-red-50"
      onClick={() => setOpen(true)}>
      <span className="min-w-0 wrap-anywhere">{props.value || (props.institute ? "Выбери направление" : "Сначала выбери институт")}</span>
    </button>
    {open && <DirectionSheet {...props} close={() => setOpen(false)}
      onPick={value => { props.onPick(value); setOpen(false); }}/>}
  </>;
}
