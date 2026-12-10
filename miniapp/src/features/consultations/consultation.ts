export type ConsultationStatus = "needs_reply" | "in_review" | "scheduled";
export type ConsultationFormat = "online" | "in_person" | "any";

export type Consultation = {
  id: string;
  topic: string;
  status: ConsultationStatus;
  format: ConsultationFormat;
  date: string;
  from: string;
  to: string;
  extraIntervals?: number;
};

export const statusLabels: Record<ConsultationStatus, string> = {
  needs_reply: "Нужен твой ответ",
  in_review: "На рассмотрении",
  scheduled: "Встреча назначена",
};

export const formatLabels: Record<ConsultationFormat, string> = {
  online: "Онлайн",
  in_person: "Очно",
  any: "Любой",
};

const shortDate = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric",
  month: "short",
  timeZone: "Europe/Moscow",
});
const weekday = new Intl.DateTimeFormat("ru-RU", {
  weekday: "short",
  timeZone: "Europe/Moscow",
});

export function consultationDate(date: string) {
  const atNoon = new Date(date + "T12:00:00+03:00");
  const parts = shortDate.formatToParts(atNoon);
  return {
    day: parts.find(({ type }) => type === "day")?.value,
    month: parts.find(({ type }) => type === "month")?.value.replace(".", ""),
    weekday: weekday.format(atNoon),
  };
}
