import { ChevronLeft, ChevronRight } from "lucide-react";
const weekdays = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"];
const caption = new Intl.DateTimeFormat("ru-RU", { month: "long", year: "numeric", timeZone: "UTC" });
const longDate = new Intl.DateTimeFormat("ru-RU", { dateStyle: "full", timeZone: "UTC" });
const arrow = "grid size-10 place-items-center rounded-xl text-brand-deep hover:bg-brand-soft disabled:opacity-30";

type Props = {
  month: string;
  move: (month: string) => void;
  select: (date: string) => void;
  selected?: string;
  today: string;
  dayState?: (date: string) => { disabled: boolean; closed: boolean; limited: boolean };
};

export function MonthGrid({ month, move, select, selected, today, dayState }: Props) {
  const first = new Date(month + "-01T00:00:00Z");
  const year = first.getUTCFullYear(), index = first.getUTCMonth();
  const days = new Date(Date.UTC(year, index + 1, 0)).getUTCDate();
  const shift = (delta: number) => move(new Date(Date.UTC(year, index + delta, 1)).toISOString().slice(0, 7));
  return <div className="space-y-3">
    <div className="flex items-center justify-between">
      <button type="button" className={arrow} disabled={month <= today.slice(0, 7)}
        onClick={() => shift(-1)} aria-label="Предыдущий месяц"><ChevronLeft size={20}/></button>
      <p className="font-semibold capitalize" aria-live="polite">{caption.format(first)}</p>
      <button type="button" className={arrow} onClick={() => shift(1)} aria-label="Следующий месяц">
        <ChevronRight size={20}/>
      </button>
    </div>
    <div className="grid grid-cols-7 gap-1" role="group" aria-label="Календарь">
      {weekdays.map(name => <span key={name} className="pb-1 text-center text-xs font-medium text-muted">{name}</span>)}
      {Array.from({ length: (first.getUTCDay() + 6) % 7 }, (_, i) => <span key={i}/>)}
      {Array.from({ length: days }, (_, i) => {
        const date = month + "-" + String(i + 1).padStart(2, "0");
        const day = dayState?.(date);
        const disabled = date < today || day?.disabled;
        const active = selected === date && !disabled;
        const style = day?.closed ? "bg-canvas text-muted line-through decoration-2" :
          disabled ? "text-muted opacity-40" : active ? "bg-brand text-white" :
          "bg-[#edf3ff] text-brand-deep hover:bg-blue-100";
        const description = day?.closed ? ", нет приёма" : day?.limited ? ", приём ограничен" : "";
        return <button type="button" key={date} disabled={disabled} aria-pressed={active}
          aria-current={date === today ? "date" : undefined}
          aria-label={longDate.format(new Date(date + "T00:00:00Z")) + description}
          className={"relative grid min-h-10 place-items-center rounded-xl text-sm font-semibold " + style +
            (date === today && !disabled ? " ring-1 ring-inset ring-brand" : "")}
          onClick={() => select(date)}>
          {i + 1}
          {day?.limited && <span className="absolute bottom-1 size-1.5 rounded-full bg-current"/>}
        </button>;
      })}
    </div>
  </div>;
}
