import { ChevronDown, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { moscowNow } from "../model/availability";
import { button } from "./styles";

export const categories = { institute: "Институт", course: "Курс или статус", status: "Статус", format: "Формат", topic: "Тема" };
export type Category = keyof typeof categories;
export const keys = Object.keys(categories) as Category[];
export type Options = Record<Category, Record<string, string>>;
const periods = { all: "За всё время", today: "Сегодня", month: "Месяц", quarter: "Квартал",
  half: "Полугодие", year: "Год", custom: "Свой период", undated: "Без даты" };
type Period = keyof typeof periods;
export type Filters = Record<Category, string[]> & {
  basis: "submitted" | "meeting"; period: Period; year: number; month: number; start: string; end: string;
};
export function defaults(): Filters {
  const { date } = moscowNow();
  return { basis: "submitted", period: "all", year: Number(date.slice(0, 4)), month: Number(date.slice(5, 7)),
    start: date, end: date, institute: [], course: [], status: [], format: [], topic: [] };
}

const sizes = { month: 1, quarter: 3, half: 6, year: 12 };
const months = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"];
function segment(period: keyof typeof sizes, index: number) {
  if (period === "month") return months[index];
  return (index + 1) + (period === "half" ? "-е полугодие" : "-й квартал");
}

export function range({ period, year, month, start, end }: Filters) {
  if (period === "custom") return { start, end };
  if (period === "today") return { start: moscowNow().date, end: moscowNow().date };
  if (period === "all" || period === "undated") return { undated: period === "undated" };
  const size = sizes[period];
  const first = Math.floor((month - 1) / size) * size;
  const day = (offset: number, date: number) => new Date(Date.UTC(year, offset, date)).toISOString().slice(0, 10);
  return { start: day(first, 1), end: day(first + size, 0) };
}

export function periodLabel({ period, year, month, start, end }: Filters) {
  if (period === "year") return String(year) + " год";
  if (period === "custom") return [start, end].map(d => d.split("-").reverse().join(".")).join(" – ");
  if (period === "month" || period === "quarter" || period === "half")
    return segment(period, Math.floor((month - 1) / sizes[period])) + " " + year;
  return periods[period];
}

const field = "mt-1 block min-h-12 w-full min-w-0 rounded-xl border border-line bg-canvas px-2 text-base font-normal";
export function ReportFilters({ initial, options, years, apply, close }: {
  initial: Filters; options: Options; years: number[]; apply: (value: Filters) => void; close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [draft, set] = useState(initial);
  const { period, year, month, start, end } = draft;
  const invalid = period === "custom" && (
    start.length !== 10 || end.length !== 10 || start < "1900-01-01" || end > "9999-12-31" || start > end
  );
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  const currentYear = defaults().year;
  const size = period in sizes ? sizes[period as keyof typeof sizes] : 0;
  return <dialog ref={ref} aria-label="Фильтры отчёта" onCancel={close}
    className="fixed inset-x-0 top-auto bottom-0 mx-auto mb-0 max-h-[91dvh] w-full max-w-lg rounded-t-3xl bg-surface text-ink backdrop:bg-black/40">
    <form className="flex max-h-[90dvh] flex-col" onSubmit={e => { e.preventDefault(); if (!invalid) apply(draft); }}>
      <header className="flex items-center justify-between border-b border-line px-5 py-2">
        <h2 className="text-xl font-bold">Фильтры отчёта</h2>
        <button type="button" onClick={close} aria-label="Закрыть" className="grid size-11 place-items-center"><X size={21}/></button>
      </header>
      <div className="space-y-4 overflow-y-auto overscroll-contain px-5 py-4 text-sm font-semibold">
        <label className="block">Учитывать по дате
          <select className={field} value={draft.basis} onChange={e => set({ ...draft, basis: e.target.value as Filters["basis"] })}>
            <option value="submitted">Подачи заявки</option><option value="meeting">Встречи</option>
          </select>
        </label>
        <div className="grid grid-cols-2 gap-3">
          <label className={!size ? "col-span-2" : "max-[359px]:col-span-2"}>Период
            <select className={field} value={period} onChange={e => set({ ...draft, period: e.target.value as Period })}>
              {Object.entries(periods).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
            </select>
          </label>
          {!!size && <label className="max-[359px]:col-span-2">Год
            <select className={field} value={year} onChange={e => set({ ...draft, year: Number(e.target.value) })}>
              {[...new Set([...years, year, ...Array.from({ length: 7 }, (_, i) => currentYear + 1 - i)])]
                .sort((a,b) => b - a).map(y => <option key={y}>{y}</option>)}
            </select>
          </label>}
          {!!size && size < 12 && <label className="col-span-2">{periods[period]}
            <select className={field} value={Math.floor((month - 1) / size)}
              onChange={e => set({ ...draft, month: Number(e.target.value) * size + 1 })}>
              {Array.from({ length: 12 / size }, (_, i) =>
                <option key={i} value={i}>{segment(period as keyof typeof sizes, i)}</option>)}
            </select>
          </label>}
          {period === "custom" && <>
            <label className="min-w-0 max-[389px]:col-span-2">С<input className={field} type="date" required min="1900-01-01" max="9999-12-31"
              value={start} onChange={e => set({ ...draft, start: e.target.value })}/></label>
            <label className="min-w-0 max-[389px]:col-span-2">По<input className={field} type="date" required min="1900-01-01" max="9999-12-31"
              value={end} onChange={e => set({ ...draft, end: e.target.value })}/></label>
            {invalid && <p role="alert" className="col-span-2 text-red-800">{start && end && start > end ? "Дата окончания раньше даты начала." : "Укажите обе даты с 1900 по 9999 год."}</p>}
          </>}
        </div>
        {keys.map(key => <details key={key} className="group border-t border-line">
          <summary className="flex min-h-12 cursor-pointer items-center gap-2 text-base">{categories[key]}
            <span className="ml-auto text-sm font-normal text-muted">{draft[key].length || "Все"}</span>
            <ChevronDown size={18} className="text-muted group-open:rotate-180"/>
          </summary>
          {key === "format" && <p className="mb-2 font-normal text-muted">До назначения встречи учитывается пожелание студента.</p>}
          {Object.entries(options[key]).map(([id, label]) => <label key={id} className="flex min-h-11 items-center gap-3 py-1 font-normal">
            <input type="checkbox" className="size-5 shrink-0 accent-brand" checked={draft[key].includes(id)}
              onChange={e => set({ ...draft, [key]: e.target.checked ? [...draft[key], id] : draft[key].filter(v => v !== id) })}/>
            {label}
          </label>)}
        </details>)}
      </div>
      <footer className="flex items-center gap-5 border-t border-line px-5 pt-3 pb-[max(1rem,env(safe-area-inset-bottom))]">
        <button type="button" className="min-h-11 text-brand" onClick={() => set(defaults())}>Сбросить</button>
        <button className={button} disabled={invalid}>Применить</button>
      </footer>
    </form>
  </dialog>;
}
