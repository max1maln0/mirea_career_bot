import { daysOff, holidays } from "@contracts/options.json";
import type { StaffSummary } from "./consultation";

export function bookable(date: string) {
  const value = new Date(date + "T00:00:00Z");
  if (!Number.isFinite(value.getTime()) || value.toISOString().slice(0, 10) !== date) return false;
  const day = value.getUTCDay();
  return day >= 1 && day <= 5 && !holidays.includes(date.slice(5)) && !daysOff.includes(date);
}

export type Availability = {
  date: string;
  from: string;
  to: string;
};

export type Hours = Pick<Availability, "from" | "to">;
export type DayClosure = { version: string; periods: Hours[] | null };
export type Closures = Record<string, DayClosure | undefined>;
export type ScheduleEdit = { date: string; version: string | null; periods: Hours[] | null; confirmation?: string };
export type ScheduleImpact = { affected: number; lost: number; notifications: number; confirmation: string };

// A shorter meeting inside the original window is allowed.
export function availableParts(slot: Availability, closures: Closures, busy: Hours[] = []): Availability[] {
  const day = closures[slot.date];
  if (day?.periods === null) return [];
  const pauses = day?.periods ?? [];
  const blocked = busy.length ? [...pauses, ...busy].sort((a, b) => a.from.localeCompare(b.from)) : pauses;
  const parts: Availability[] = [];
  let start = slot.from;
  for (const pause of blocked) {
    if (pause.from >= slot.to) break;
    if (pause.from > start) parts.push({ date: slot.date, from: start, to: pause.from });
    if (pause.to > start) start = pause.to;
    if (start >= slot.to) return parts;
  }
  return [...parts, { ...slot, from: start }];
}

type Reservations = Map<string, { id: string; slot: Availability }[]>;

export function reservations(items: StaffSummary[], now: ReturnType<typeof moscowNow>): Reservations {
  const days: Reservations = new Map();
  const current = now.date + now.time;
  for (const item of items) {
    if (item.outcome || item.status === "cancelled") continue;
    for (const slot of [item.meeting, item.proposal]) {
      if (!slot || slot.date + slot.to <= current) continue;
      if (slot === item.proposal && slot.date + slot.from <= current) continue;
      const taken = days.get(slot.date) ?? [];
      taken.push({ id: item.id, slot });
      days.set(slot.date, taken);
    }
  }
  return days;
}

export function staffWindows(slot: Availability, closures: Closures, taken: Reservations, id: string,
  now: ReturnType<typeof moscowNow>) {
  if (slot.date < now.date || !bookable(slot.date)) return [];
  let from = slot.from;
  if (slot.date === now.date && from <= now.time) {
    const [hour, minute] = now.time.split(":").map(Number);
    const next = hour * 60 + minute + 1;
    from = String(Math.floor(next / 60)).padStart(2, "0") + ":" + String(next % 60).padStart(2, "0");
    if (from >= slot.to) return [];
  }
  const busy = (taken.get(slot.date) ?? []).filter(entry => entry.id !== id).map(entry => entry.slot);
  return availableParts({ ...slot, from }, closures, busy);
}

export function closureIssue(slot: Availability, closures: Closures) {
  const day = closures[slot.date];
  if (!day) return;
  if (day.periods === null) return readableDate(slot.date) + " приёма нет.";
  const overlap = day.periods.find(part => slot.from < part.to && part.from < slot.to);
  if (overlap) return readableDate(slot.date) + " нет приёма с " + overlap.from + " до " + overlap.to + ".";
}

const moscowClock = new Intl.DateTimeFormat("sv-SE", {
  timeZone: "Europe/Moscow",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

const displayDate = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "long",
  timeZone: "UTC",
});

export const maxIntervals = 3;

export function dateCount(slots: Availability[]) {
  return new Set(slots.map((slot) => slot.date)).size;
}

export function optionsError(slots: Availability[], closures: Closures) {
  if (dateCount(slots) < 2) return "Выбери минимум два разных рабочих дня.";
  if (slots.length > maxIntervals) return "Можно добавить до трёх интервалов.";
  for (const [i, slot] of slots.entries()) {
    const problem = intervalError(slot, slots.filter((_, j) => i !== j)) ?? closureIssue(slot, closures);
    if (problem) return problem;
  }
}

export function moscowNow() {
  const parts = moscowClock.formatToParts(new Date());
  const get = (type: Intl.DateTimeFormatPartTypes) => parts.find((part) => part.type === type)?.value;
  return {
    date: [get("year"), get("month"), get("day")].join("-"),
    time: [get("hour"), get("minute")].join(":"),
  };
}

export function readableDate(date: string): string {
  return displayDate.format(new Date(date + "T00:00:00Z"));
}

export function intervalLabel({ date, from, to }: Availability): string {
  return readableDate(date) + " · " + from + "–" + to;
}

export function intervalError(interval: Availability, existing: Availability[]): string | undefined {
  const now = moscowNow();
  if (!bookable(interval.date)) return "Выбери будний день без праздников и перенесённых выходных.";
  const clock = /^([01]\d|2[0-3]):[0-5]\d$/;
  if (!clock.test(interval.from) || !clock.test(interval.to)) return "Укажи время начала и конца.";
  if (interval.date < now.date || (interval.date === now.date && interval.from <= now.time)) {
    return "Выбери время, которое ещё не прошло.";
  }
  if (interval.from >= interval.to) return "Время окончания должно быть позже начала.";
  if (existing.some((other) =>
    other.date === interval.date && interval.from < other.to && other.from < interval.to
  )) {
    return "Этот интервал пересекается с уже добавленным.";
  }
}
