"use client";

import { ArrowLeft } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent, type ReactNode } from "react";
import { AvailabilityFields } from "./availability-fields";
import { intervalError, type Availability } from "./availability";
import { consultationHref, formatLabels, type ConsultationFormat } from "./consultation";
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
  const { createRequest, ready } = useConsultations();
  const [directionQuery, setDirectionQuery] = useState("");
  const [direction, setDirection] = useState("");
  const normalizedQuery = directionQuery.trim().toLocaleLowerCase("ru");
  const visibleDirections = directions.filter((option) =>
    option === direction || option.toLocaleLowerCase("ru").includes(normalizedQuery)
  );

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!ready) return;
    const problem = intervals.length === 0
      ? "Добавь хотя бы один удобный интервал."
      : intervals.map((item, index) => intervalError(item, intervals.filter((_, other) => index !== other))).find(Boolean);
    setError(problem);
    if (problem) {
      document.getElementById("availability-section")?.focus();
      return;
    }
    const values = new FormData(event.currentTarget);
    const topic = String(values.get("topic") ?? "");
    const format = values.get("format") as ConsultationFormat;
    const id = createRequest({ topic, format, intervals });
    router.push(consultationHref(id));
  }

  return (
    <main className="space-y-5">
      <Link href="/" className="inline-flex min-h-10 items-center gap-2 text-sm font-semibold text-brand-deep">
        <ArrowLeft className="size-4" aria-hidden="true" /> Главная
      </Link>

      <header>
        <h1 className="text-4xl font-bold tracking-[-0.045em]">Новая заявка</h1>
        <p className="mt-2 leading-relaxed text-muted">
          Расскажи, с чем нужна помощь, и предложи удобное время для встречи.
        </p>
      </header>

      <form onSubmit={submit} className="space-y-5">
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
          <div className="grid gap-2">
            <Field label="Направление обучения">
              <select className={inputClass} name="direction" value={direction}
                onChange={(event) => setDirection(event.target.value)} required>
                <Options placeholder="Выбери направление" values={visibleDirections} />
              </select>
            </Field>
            <input type="search" className={inputClass} aria-label="Поиск направления" placeholder="Поиск по коду или названию"
              value={directionQuery} onChange={(event) => setDirectionQuery(event.target.value)} />
            {visibleDirections.length === 0 && <p className="text-sm text-muted">По этому запросу ничего не найдено.</p>}
          </div>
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

        <p className="text-sm text-muted">Демо-режим. Контакты, учебные данные и комментарий не сохраняются.</p>
        <button type="submit" disabled={!ready} className={primaryButton}>Отправить заявку</button>
      </form>
    </main>
  );
}
