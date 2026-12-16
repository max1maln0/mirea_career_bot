import { courses, institutes, topics } from "./options";
import { directionError } from "./directions";
import type { StudentData } from "../model/provider";
import type { NewConsultation } from "../model/consultation";
import { moscowNow, optionsError, type Availability, type Closures } from "../model/availability";

export type Errors = Partial<Record<keyof NewConsultation | "resume", string>>;

export function focusInvalid(form: HTMLFormElement) {
  requestAnimationFrame(() => {
    const target = form.querySelector<HTMLElement>('[aria-invalid="true"]');
    if (!target?.getClientRects().length) return;
    target.focus({ preventScroll: true });
    target.scrollIntoView({ block: "center" });
  });
}

export function normalizeBirthDate(value: string) {
  return value.trim().replace(/^(\d{2})(\d{2})(\d{4})$/, "$1.$2.$3");
}

function validBirthDate(value: string) {
  if (!/^\d{2}\.\d{2}\.\d{4}$/.test(value)) return false;
  const iso = value.split(".").reverse().join("-");
  const day = new Date(iso);
  return iso >= "1900-01-01" && iso < moscowNow().date &&
    !Number.isNaN(day.getTime()) && day.toISOString().slice(0, 10) === iso;
}

export function normalizeGroup(value: string) {
  return value.trim().toUpperCase().replace(/\s*[-\u2010-\u2014\u2212]\s*/g, "-");
}

function emailValid(value: string) {
  const [local, domain, ...extra] = value.split("@");
  if (!domain || extra.length || value.length > 254 ||
      !/^[a-zA-Z0-9!#$%&'*+/=?^_\x60{|}~.-]{1,64}$/.test(local) ||
      local.startsWith(".") || local.endsWith(".") || local.includes("..")) return false;
  const parts = domain.split(".");
  return parts.length >= 2 && /^[a-zA-Z]{2,63}$/.test(parts.at(-1)!) &&
    parts.every((part) => /^[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?$/.test(part));
}

export function normalizePhone(value: string) {
  const compact = value.trim().replace(/[ \u00a0\u202f\u2010-\u2014\u2212-]/g, "");
  const match = compact.match(/^(?:\+?7|8)?\(?([0-9]{3})\)?([0-9]{7})$/);
  if (!match || compact.includes("(") !== compact.includes(")")) return;
  const digits = match[1] + match[2];
  if (digits[0] !== "0" && new Set(digits).size > 1) return "+7" + digits;
}

export function readRequest(form: HTMLFormElement, intervals: Availability[]): NewConsultation {
  const data = new FormData(form);
  const read = (name: string) => String(data.get(name) ?? "").trim();
  return {
    id: "", consent: data.has("consent"), fullName: read("fullName").replace(/\s+/g, " "), email: read("email"), phone: normalizePhone(read("phone")) ?? read("phone"),
    birthDate: normalizeBirthDate(read("birthDate")),
    group: normalizeGroup(read("group")), institute: read("institute"), course: read("course"),
    direction: read("direction"), topic: read("topic"), comment: read("comment"),
    format: read("format") as NewConsultation["format"], intervals,
  };
}

export function validateStudent(request: StudentData & { consent: boolean }): Errors {
  const errors: Errors = {};
  const { fullName, phone, email, group, institute, course, direction } = request;
  if (fullName.length > 150 || fullName.split(" ").length < 2 ||
      !fullName.split(" ").every((word) => /^\p{L}+(?:[-'’]\p{L}+)*$/u.test(word))) {
    errors.fullName = "Укажи фамилию и имя буквами. Отчество добавь, если оно есть.";
  }
  if (request.birthDate && !validBirthDate(request.birthDate)) {
    errors.birthDate = "Проверь дату рождения. Введи прошедшую дату в формате ДД.ММ.ГГГГ.";
  }
  if (!emailValid(email)) errors.email = "Укажи адрес почты, например student@example.org.";
  if (!request.consent) errors.consent = "Подтверди согласие на обработку персональных данных.";
  if (!normalizePhone(phone)) errors.phone = "Проверь номер. Пример +7 (999) 123-45-67.";
  if (!institutes.includes(institute)) errors.institute = "Выбери институт.";
  if (!courses.includes(course)) errors.course = "Выбери курс или статус.";
  if ((course !== "Выпускник" || group) && !/^[А-ЯЁA-Z]{2,10}-\d{1,3}-\d{2}$/.test(group)) errors.group = "Пример группы — ИКБО-12-23.";
  const problem = directionError(direction, institute, course);
  if (problem && institute) errors.direction = problem;
  return errors;
}

export function validateRequest(request: NewConsultation, closures: Closures): Errors {
  const errors = validateStudent(request);
  const { topic, comment, format, intervals } = request;
  if (!topics.includes(topic)) errors.topic = "Выбери тему.";
  if (!["online", "in_person", "any"].includes(format)) errors.format = "Выбери формат.";
  if (topic === "Другое" && (comment.match(/\p{L}/gu)?.length ?? 0) < 3) {
    errors.comment = "Опиши, какой вопрос хочешь обсудить.";
  }
  if (/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]/.test(comment)) {
    errors.comment = "Убери скрытые управляющие символы из комментария.";
  }
  if (comment.length > 1000) errors.comment = "Максимум 1000 символов.";
  const problem = optionsError(intervals, closures);
  if (problem) errors.intervals = problem;
  return errors;
}
