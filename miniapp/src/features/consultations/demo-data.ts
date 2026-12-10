import { moscowNow } from "./availability";
import type { Consultation } from "./consultation";

export function createDemoConsultations(): Consultation[] {
  const today = moscowNow().date;

  function daysFromNow(days: number) {
    const date = new Date(today + "T00:00:00Z");
    date.setUTCDate(date.getUTCDate() + days);
    return date.toISOString().slice(0, 10);
  }

  return [
    {
      id: "1042", topic: "Разбор резюме", status: "needs_reply", format: "online",
      intervals: [{ date: daysFromNow(4), from: "14:00", to: "17:00" }],
      proposal: { date: daysFromNow(5), from: "15:30", to: "16:00", format: "online" },
    },
    {
      id: "1039", topic: "Поиск стажировки", status: "in_review", format: "any",
      intervals: [
        { date: daysFromNow(6), from: "11:00", to: "13:00" },
        { date: daysFromNow(7), from: "15:00", to: "18:00" },
      ],
    },
    {
      id: "1031", topic: "Профориентация", status: "scheduled", format: "in_person",
      intervals: [{ date: daysFromNow(2), from: "11:00", to: "14:00" }],
      meeting: { date: daysFromNow(2), from: "12:00", to: "12:45", format: "in_person" },
    },
  ];
}
