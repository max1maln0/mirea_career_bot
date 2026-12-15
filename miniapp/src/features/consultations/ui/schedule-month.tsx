import { MonthGrid } from "@/components/month-grid";
import { bookable, moscowNow } from "../model/availability";
import { useClosures } from "../model/provider";

type Props = {
  month: string;
  move: (month: string) => void;
  select: (date: string) => void;
  selected?: string;
  exclude?: string;
  manage?: boolean;
};

export function ScheduleMonth({ month, move, select, selected, exclude, manage }: Props) {
  const closures = useClosures();
  const today = moscowNow().date;
  const marked = Object.keys(closures).some(date => date.startsWith(month) && date >= today);
  return <div className="space-y-3">
    <MonthGrid month={month} move={move} select={select} selected={selected} today={today}
      dayState={date => {
        const day = date >= today ? closures[date] : undefined;
        const closed = day?.periods === null;
        return { closed, limited: !!day?.periods,
          disabled: !bookable(date) || date === exclude || (!manage && closed) };
      }}/>
    {marked && <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
      <span className="flex items-center gap-1.5"><span className="h-0.5 w-3 rounded bg-muted"/>Нет приёма</span>
      <span className="flex items-center gap-1.5"><span className="size-1.5 rounded-full bg-brand"/>Часть дня закрыта</span>
    </div>}
  </div>;
}
