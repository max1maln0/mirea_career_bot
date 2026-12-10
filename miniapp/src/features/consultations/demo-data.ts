import type { Consultation } from "./consultation";

export const demoConsultations: Consultation[] = [
  { id: "1042", topic: "Разбор резюме", status: "needs_reply", format: "online", date: "2026-12-16", from: "15:30", to: "16:00" },
  { id: "1039", topic: "Поиск стажировки", status: "in_review", format: "any", date: "2026-12-17", from: "11:00", to: "13:00", extraIntervals: 1 },
  { id: "1031", topic: "Профориентация", status: "scheduled", format: "in_person", date: "2026-12-11", from: "12:00", to: "12:45" },
];
