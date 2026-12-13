import { readableDate, type Availability } from "../model/availability";
import { consultationDate } from "../model/consultation";

export function IntervalText({ slot }: { slot: Availability }) {
  return (
    <span className="flex flex-wrap items-baseline gap-x-2 py-1 text-left text-sm">
      <span>{readableDate(slot.date)}</span>
      <span className="whitespace-nowrap tabular-nums">{slot.from}–{slot.to}</span>
    </span>
  );
}

export function TimeOptions({ times }: { times: Availability[] }) {
  return (
    <ul className="divide-y divide-[#d4e0fa] rounded-xl bg-[#f0f5ff] px-3 text-sm text-ink">
      {times.map(({ date, from, to }) => (
        <li key={date + from} className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1 py-3">
          <time dateTime={date}>{readableDate(date)}, {consultationDate(date).weekday}</time>
          <strong className="font-semibold whitespace-nowrap text-brand-deep tabular-nums">{from}–{to}</strong>
        </li>
      ))}
    </ul>
  );
}
