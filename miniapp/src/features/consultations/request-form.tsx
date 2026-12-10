"use client";

import { ArrowLeft, CalendarPlus, Check, Pencil, Trash2 } from "lucide-react";
import Link from "next/link";
import { useState, type FormEvent, type ReactNode } from "react";
import { AvailabilityDialog } from "./availability-dialog";
import { intervalError, intervalLabel, maxIntervals, type Availability } from "./availability";
import { courses, directions, institutes, topics } from "./request-options";

const inputClass = "min-h-12 min-w-0 w-full rounded-xl border border-line bg-canvas px-3 text-base text-ink placeholder:text-muted";
const primaryButton = "flex min-h-14 w-full items-center justify-center rounded-2xl bg-brand px-4 font-semibold text-white hover:bg-brand-deep";
const intervalAction = "grid size-10 shrink-0 place-items-center rounded-xl text-brand-deep hover:bg-surface";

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
  const [editing, setEditing] = useState<number | "new" | null>(null);
  const [error, setError] = useState<string>();
  const [submitted, setSubmitted] = useState(false);
  const [directionQuery, setDirectionQuery] = useState("");
  const [direction, setDirection] = useState("");
  const normalizedQuery = directionQuery.trim().toLocaleLowerCase("ru");
  const visibleDirections = directions.filter((option) =>
    option === direction || option.toLocaleLowerCase("ru").includes(normalizedQuery)
  );

  function saveInterval(interval: Availability) {
    setIntervals((current) => editing === "new"
      ? [...current, interval]
      : current.map((item, index) => index === editing ? interval : item));
    setEditing(null);
    setError(undefined);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const problem = intervals.length === 0
      ? "Добавь хотя бы один удобный интервал."
      : intervals.map((item, index) => intervalError(item, intervals.filter((_, other) => index !== other))).find(Boolean);
    setError(problem);
    if (problem) {
      document.getElementById("availability-section")?.focus();
      return;
    }
    setSubmitted(true);
  }

  return (
    <main className="space-y-5">
      <Link href="/" className="inline-flex min-h-10 items-center gap-2 text-sm font-semibold text-brand-deep">
        <ArrowLeft className="size-4" aria-hidden="true" /> Главная
      </Link>

      {submitted ? (
        <section role="status" className="space-y-3 rounded-[1.375rem] border border-line bg-surface p-5">
          <span className="grid size-10 place-items-center rounded-xl bg-success-soft text-success">
            <Check className="size-5" aria-hidden="true" />
          </span>
          <h1 className="text-2xl font-bold tracking-tight">Форма заполнена</h1>
          <p className="leading-relaxed text-muted">Это предпросмотр. Заявка в Центр карьеры не отправлена.</p>
          <Link href="/" className={primaryButton}>На главную</Link>
        </section>
      ) : (
        <>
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
                  {["Онлайн", "Очно", "Любой"].map((format) => (
                    <label key={format} className="block">
                      <input type="radio" name="format" value={format} className="peer sr-only" defaultChecked={format === "Онлайн"} />
                      <span className="grid min-h-11 cursor-pointer place-items-center rounded-lg text-sm font-semibold text-muted peer-checked:bg-brand peer-checked:text-white peer-focus-visible:ring-2 peer-focus-visible:ring-brand">
                        {format}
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
                {intervals.length > 0 && (
                  <ul className="space-y-2" aria-label="Удобные интервалы">
                    {intervals.map((interval, index) => (
                      <li key={interval.date + interval.from} className="flex items-center gap-1 rounded-xl bg-canvas p-2">
                        <span className="min-w-0 grow pl-1 text-sm font-semibold">{intervalLabel(interval)}</span>
                        <button type="button" className={intervalAction} onClick={() => setEditing(index)} aria-label={"Изменить " + intervalLabel(interval)}>
                          <Pencil className="size-4" aria-hidden="true" />
                        </button>
                        <button type="button" className={intervalAction}
                          onClick={() => { setIntervals((current) => current.filter((_, itemIndex) => itemIndex !== index)); setError(undefined); }}
                          aria-label={"Удалить " + intervalLabel(interval)}>
                          <Trash2 className="size-4" aria-hidden="true" />
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
                {intervals.length < maxIntervals ? (
                  <button type="button" onClick={() => setEditing("new")}
                    className="flex min-h-12 items-center justify-center gap-2 rounded-xl border border-dashed border-brand px-3 font-semibold text-brand-deep hover:bg-brand-soft">
                    <CalendarPlus className="size-5" aria-hidden="true" />
                    {intervals.length ? "Добавить ещё вариант" : "Выбрать дату"}
                  </button>
                ) : <p className="text-sm text-muted">Добавлено 3 из 3 вариантов.</p>}
                {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
              </Section>
            </div>

            <button type="submit" className={primaryButton}>Отправить заявку</button>
          </form>

          {editing !== null && (
            <AvailabilityDialog
              initial={typeof editing === "number" ? intervals[editing] : undefined}
              existing={intervals.filter((_, index) => index !== editing)}
              onSave={saveInterval}
              onClose={() => setEditing(null)}
            />
          )}
        </>
      )}
    </main>
  );
}
