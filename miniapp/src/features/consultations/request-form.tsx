"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent, type ReactNode } from "react";
import { AvailabilityFields } from "./availability-fields";
import { intervalError, intervalLabel, type Availability } from "./availability";
import { consultationHref, formatLabels, type ConsultationFormat, type NewConsultation } from "./consultation";
import { useConsultations } from "./consultation-store";
import { courses, directions, institutes, topics } from "./request-options";

const inputClass = "min-h-12 min-w-0 w-full rounded-xl border border-line bg-canvas px-3 text-base text-ink placeholder:text-muted";
const primaryButton = "flex min-h-14 w-full items-center justify-center rounded-2xl bg-brand px-4 font-semibold text-white hover:bg-brand-deep";
function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="grid min-w-0 gap-1.5 text-sm font-semibold">{label}{children}</label>;
}

function Options({ placeholder, values }: { placeholder: string; values: string[] }) {
  return (
    <>
      <option value="" disabled>{placeholder}</option>
      {values.map((value) => <option key={value} value={value}>{value}</option>)}
    </>
  );
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="grid gap-4 rounded-[1.375rem] border border-line bg-surface p-4 sm:p-5">
      <h2 className="text-lg font-semibold tracking-tight">{title}</h2>
      {children}
    </section>
  );
}

export function RequestForm() {
  const [intervals, setIntervals] = useState<Availability[]>([]);
  const [error, setError] = useState<string>();
  const router = useRouter();
  const { createRequest, ready, busy, demo } = useConsultations();
  const [review, setReview] = useState<NewConsultation>();

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ready || busy) return;
    if (review) {
      const item = await createRequest(review);
      if (item) router.replace(consultationHref(item.id));
      return;
    }
    const problem = intervals.length === 0
      ? "Добавь хотя бы один удобный интервал."
      : intervals.map((item, index) => intervalError(item, intervals.filter((_, other) => index !== other))).find(Boolean);
    setError(problem);
    if (problem) {
      document.getElementById("availability-section")?.focus();
      return;
    }
    const values = new FormData(event.currentTarget);
    const read = (key: string) => String(values.get(key) ?? "").trim();
    setReview({
      id: crypto.randomUUID(), fullName: read("fullName"), phone: read("phone"), email: read("email"),
      institute: read("institute"), course: read("course"), group: read("group"), direction: read("direction"),
      topic: read("topic"), format: read("format") as ConsultationFormat, comment: read("comment"), intervals,
    });
    window.scrollTo(0, 0);
  }

  return (
    <main className="space-y-5">
      <div className="flex items-center justify-between text-sm font-semibold text-brand-deep">
        {review ? (
          <button type="button" disabled={busy} onClick={() => setReview(undefined)} className="inline-flex min-h-10 items-center gap-2">
            <ArrowLeft size={16} aria-hidden="true" /> К форме
          </button>
        ) : (
          <Link href="/" className="inline-flex min-h-10 items-center gap-2">
            <ArrowLeft size={16} aria-hidden="true" /> Главная
          </Link>
        )}
        <span>Шаг {review ? 2 : 1} из 2</span>
      </div>
      <div className="flex gap-1.5" aria-hidden="true">
        <div className="h-1 flex-1 rounded-full bg-brand" />
        <div className={"h-1 flex-1 rounded-full " + (review ? "bg-brand" : "bg-line")} />
      </div>

      <header>
        <h1 className="text-4xl font-bold tracking-[-0.045em]">{review ? "Проверь заявку" : "Новая заявка"}</h1>
        <p className="mt-2 leading-relaxed text-muted">
          {review ? "Проверь контакты и удобное время перед отправкой." : "Расскажи, с чем нужна помощь, и предложи время для встречи."}
        </p>
      </header>

      {demo && <p className="rounded-xl bg-attention-soft p-3 text-sm text-attention">Тестовый режим. Используй вымышленные данные. Заявку увидят в локальном кабинете сотрудника.</p>}
      <form method="post" onSubmit={submit} className="space-y-5">
        <fieldset hidden={!!review} disabled={!!review} className="min-w-0 space-y-5">
          <Section title="Данные студента">
            <Field label="ФИО">
              <input className={inputClass} name="fullName" autoComplete="name" placeholder="Фамилия Имя Отчество" maxLength={150} required />
            </Field>
            <Field label="Электронная почта">
              <input className={inputClass} name="email" type="email" autoComplete="email" placeholder="name@edu.mirea.ru" maxLength={254} required />
            </Field>
            <Field label="Телефон">
              <input className={inputClass} name="phone" type="tel" autoComplete="tel"
                placeholder="+7 (___) ___-__-__" maxLength={24} required
                onChange={(event) => {
                  const digits = event.currentTarget.value.replace(/\D/g, "");
                  event.currentTarget.setCustomValidity(
                    !event.currentTarget.value || /^(?:[78])?\d{10}$/.test(digits)
                      ? "" : "Укажи номер телефона целиком.",
                  );
                }}
              />
            </Field>
            <Field label="Институт">
              <select className={inputClass} name="institute" defaultValue="" required>
                <Options placeholder="Выбери институт" values={institutes} />
              </select>
            </Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Курс">
                <select className={inputClass} name="course" defaultValue="" required>
                  <Options placeholder="Выбери курс" values={courses} />
                </select>
              </Field>
              <Field label="Группа">
                <input className={inputClass} name="group" placeholder="ИКБО-12-23" maxLength={40} required />
              </Field>
            </div>
            <Field label="Направление обучения">
              <input className={inputClass} name="direction" list="directions" maxLength={160}
                placeholder="Введи код или название" required />
            </Field>
            <datalist id="directions">
              {directions.map((option) => <option key={option} value={option} />)}
            </datalist>
          </Section>

          <Section title="О консультации">
            <Field label="По какому вопросу нужна помощь?">
              <select className={inputClass} name="topic" defaultValue="" required>
                <Options placeholder="Выбери тему" values={topics} />
              </select>
            </Field>
            <fieldset>
              <legend className="mb-2 text-sm font-semibold">Формат встречи</legend>
              <div className="grid grid-cols-3 gap-1 rounded-xl bg-canvas p-1">
                {(Object.entries(formatLabels) as [ConsultationFormat, string][]).map(([format, label]) => (
                  <label key={label} className="block">
                    <input type="radio" name="format" value={format} className="peer sr-only" defaultChecked={format === "online"} />
                    <span className="grid min-h-11 cursor-pointer place-items-center rounded-lg text-sm font-semibold text-muted peer-checked:bg-brand peer-checked:text-white peer-focus-visible:ring-2 peer-focus-visible:ring-brand">
                      {label}
                    </span>
                  </label>
                ))}
              </div>
            </fieldset>
            <Field label="Комментарий (необязательно)">
              <textarea className={inputClass + " resize-y py-3"} name="comment" rows={3}
                maxLength={1000} placeholder="Например, хочу разобрать резюме перед стажировкой" />
            </Field>
          </Section>

          <div id="availability-section" tabIndex={-1} className="scroll-mt-4">
            <Section title="Когда тебе удобно?">
              <p className="text-sm leading-relaxed text-muted">
                Укажи до трёх интервалов по московскому времени. Консультант подтвердит встречу или предложит другой вариант.
              </p>
              <AvailabilityFields intervals={intervals} onChange={(next) => { setIntervals(next); setError(undefined); }} />
              {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
            </Section>
          </div>

        </fieldset>
        {review && (
          <div className="space-y-4 wrap-anywhere">
            <Section title={review.topic}>
              <p className="font-semibold text-brand-deep">{formatLabels[review.format]} · Время московское</p>
              <ul className="grid gap-2">
                {intervals.map((slot) => <li key={slot.date + slot.from} className="rounded-xl bg-brand-soft p-3 font-semibold">{intervalLabel(slot)}</li>)}
              </ul>
              {review.comment && <p className="whitespace-pre-wrap">{review.comment}</p>}
            </Section>
            <Section title="Данные студента">
              <div className="space-y-1">
                <p className="font-semibold">{review.fullName}</p>
                <p>{review.email}</p><p>{review.phone}</p>
                <p>{review.institute} · {review.course} · {review.group}</p>
                <p>{review.direction}</p>
              </div>
            </Section>
            <button type="button" disabled={busy} className="min-h-11 w-full rounded-xl border border-line bg-surface font-semibold text-brand"
              onClick={() => { setReview(undefined); window.scrollTo(0, 0); }}>Исправить данные</button>
            <p className="text-sm text-muted">Встреча появится в расписании после согласования с консультантом.</p>
          </div>
        )}
        <button type="submit" disabled={!ready || busy} className={primaryButton}>
          {busy ? "Отправляем…" : review ? "Отправить заявку" : "Проверить заявку"}
        </button>
      </form>
    </main>
  );
}
