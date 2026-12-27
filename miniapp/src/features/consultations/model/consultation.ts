import { moscowNow, type Availability } from "./availability";

export type ConsultationStatus = "needs_reply" | "in_review" | "scheduled" | "cancelled";
export type ConsultationFormat = "online" | "in_person" | "any";

export type Appointment = Availability & {
  location: string;
  format: Exclude<ConsultationFormat, "any">;
};

export type Consultation = {
  id: string;
  version: number;
  fullName: string;
  birthDate?: string;
  phone: string;
  email: string;
  course: string;
  group: string;
  institute: string;
  direction: string;
  comment: string;
  topic: string;
  status: ConsultationStatus;
  cancellationReason?: string;
  cancelledMeeting?: Omit<Appointment, "location">;
  outcome?: "conducted" | "no_show";
  staffNote?: string;
  hasResume?: boolean;
  needsNewDates?: boolean;
  format: ConsultationFormat;
  intervals: Availability[];
  proposal?: Appointment;
  meeting?: Appointment;
  rescheduleOptions?: Availability[];
};

// The staff inbox intentionally excludes contacts, comments and meeting URLs.
export type StaffSummary = Pick<Consultation,
  "id" | "version" | "fullName" | "group" | "topic" | "outcome" | "status" | "format" | "intervals" | "rescheduleOptions" | "cancelledMeeting" | "needsNewDates"
> & {
  submitted?: string | null;
  hasMeetingLink?: boolean;
  proposal?: Omit<Appointment, "location">;
  meeting?: Omit<Appointment, "location">;
};

export type NewConsultation = Omit<Consultation, "version" | "status" | "staffNote" | "hasResume" | "outcome" | "cancellationReason" | "cancelledMeeting" | "meeting" | "proposal" | "rescheduleOptions" | "needsNewDates"> & { consent: boolean };

export const statusLabels: Record<ConsultationStatus, string> = {
  needs_reply: "Нужен твой ответ",
  in_review: "На рассмотрении",
  scheduled: "Встреча назначена",
  cancelled: "Отменена",
};

export const formatLabels: Record<ConsultationFormat, string> = {
  online: "Онлайн",
  in_person: "Очно",
  any: "Любой",
};

const statusOrder: Record<ConsultationStatus, number> = {
  needs_reply: 0,
  scheduled: 1,
  in_review: 2,
  cancelled: 3,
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

export function meetingEnded(meeting: Availability, now = moscowNow()) {
  return meeting.date + meeting.to <= now.date + now.time;
}

export function primaryInterval(item: Consultation, now = moscowNow()): Appointment | undefined {
  if (item.proposal) return item.proposal;
  if (item.meeting && item.rescheduleOptions && meetingEnded(item.meeting, now)) return;
  return item.meeting;
}

export function pastLabel(item: Consultation) {
  return item.outcome === "conducted" ? "Консультация проведена" :
    item.outcome === "no_show" ? "Неявка" : "Время встречи прошло";
}

export function isPastMeeting(item: StaffSummary, now = moscowNow()) {
  if (item.status !== "scheduled" || !item.meeting || item.rescheduleOptions) return false;
  return meetingEnded(item.meeting, now);
}

export function sortConsultations(consultations: Consultation[]) {
  const now = moscowNow();
  return [...consultations].sort((a, b) => {
    const difference = (a.needsNewDates ? 0 : statusOrder[a.status]) - (b.needsNewDates ? 0 : statusOrder[b.status]);
    if (difference) return difference;
    const first = primaryInterval(a, now);
    const second = primaryInterval(b, now);
    if (!first || !second) return Number(!!second) - Number(!!first);
    return (first.date + first.from).localeCompare(second.date + second.from);
  });
}

export function consultationHref(id: string) {
  return "/consultations/" + encodeURIComponent(id);
}

export function consultationListHref(history: boolean) {
  return history ? "/consultations?tab=history" : "/consultations";
}
