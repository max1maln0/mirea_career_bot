"use client";

import { ArrowLeft, CalendarDays, MessagesSquare, UserRound, type LucideIcon } from "lucide-react";
import { StudentLink } from "@/components/student-link";
import { useState, type FormEvent, type ReactNode } from "react";
import { ResumePicker } from "../ui/resume";
import { AvailabilityFields } from "../ui/availability-fields";
import { TimeOptions } from "../ui/time-options";
import { optionsError, type Availability } from "../model/availability";
import { consultationHref, formatLabels, type ConsultationFormat, type NewConsultation } from "../model/consultation";
import { FormError } from "../api/client";
import { useStudentConsultations, type StudentData } from "../model/provider";
import { courses, institutes, topics } from "./options";
import { DirectionPicker } from "./direction-picker";
import { programmes, studyLevel } from "./directions";

import { consent as consentPolicy, office } from "@contracts/options.json";
import { focusInvalid, normalizeBirthDate, normalizeGroup, normalizePhone, readRequest, validateRequest, type Errors } from "./validation";

const inputClass = "aria-invalid:border-red-600 aria-invalid:bg-red-50 min-h-12 min-w-0 w-full rounded-xl border border-[#d7dfeb] bg-[#fafbfd] px-3 text-base text-ink placeholder:text-muted";
const primaryButton = "flex min-h-14 w-full items-center justify-center rounded-2xl bg-brand px-4 font-semibold text-white hover:bg-brand-deep";
function Field({ label, children, name, error }: {
  label: string; children: ReactNode; name: string; error?: string;
}) {
  return (
    <div className="grid min-w-0 content-start gap-1.5 text-sm font-semibold">
      <label htmlFor={name}>{label}</label>
      {children}
      {error && <p id={name + "-error"} role="alert" className="font-normal text-red-800">{error}</p>}
    </div>
  );
}

function Options({ placeholder, values }: { placeholder: string; values: string[] }) {
  return (
    <>
      <option value="" disabled>{placeholder}</option>
      {values.map((value) => <option key={value} value={value}>{value}</option>)}
    </>
  );
}

function Section({ title, children, icon: Icon }: { title: string; children: ReactNode; icon: LucideIcon }) {
  return (
    <section className="grid gap-4 rounded-[1.375rem] border border-line bg-surface p-4 sm:p-5">
      <h2 className="flex items-center gap-2.5 text-[19px] leading-tight font-semibold">
        <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-brand-soft text-brand"><Icon size={19}/></span>
        {title}
      </h2>
      {children}
    </section>
  );
}

export function RequestForm({ onSubmitted }: { onSubmitted: () => void }) {
  const [resume, setResume] = useState<File>();
  const [readingResume, setReadingResume] = useState(false);
  const [intervals, setIntervals] = useState<Availability[]>([]);
  const [errors, setErrors] = useState<Errors>({});
  const [showOffice, setShowOffice] = useState(false);
  const [customTopic, setCustomTopic] = useState(false);
  const { createRequest, busy, profile, consultations, closures } = useStudentConsultations();
  const [personalEdited, setPersonalEdited] = useState(false);
  const [prefill, setPrefill] = useState(() => ({
    profile: profile.data,
    revision: 0,
    data: profile.data ?? consultations[0],
    source: profile.data ? "профиля" : consultations[0] ? "последней заявки" : "",
  }));
  const [review, setReview] = useState<NewConsultation>();

  // The form stays mounted behind other tabs. Ignore notification-only changes.
  const profileChanged = !!profile.data && (Object.keys(profile.data) as (keyof StudentData)[])
    .some(field => profile.data?.[field] !== prefill.profile?.[field]);
  const confirmProfile = profileChanged && (personalEdited || !!review);

  function applyProfileData() {
    if (!profile.data) return;
    setPrefill({ profile: profile.data, data: profile.data, source: "профиля", revision: prefill.revision + 1 });
    setPersonalEdited(false);
    setReview(undefined);
    setErrors(old => ({ topic: old.topic, format: old.format, comment: old.comment, intervals: old.intervals, resume: old.resume }));
  }

  if (profileChanged && !confirmProfile) applyProfileData();

  function field(name: keyof NewConsultation) {
    return {
      id: name, name, "aria-invalid": !!errors[name],
      "aria-describedby": errors[name] ? name + "-error" : undefined,
    };
  }

  function updateField(form: HTMLFormElement, name: string, blur = false) {
    if (!name || review) return;
    const key = name as keyof NewConsultation;
    if (name === "format") setShowOffice(new FormData(form).get("format") !== "online");
    if (!blur && !errors[key] && key !== "topic" && !(key === "course" && errors.group)) return;
    const data = readRequest(form, intervals);
    const next = validateRequest(data, closures);
    if (key === "topic") setCustomTopic(data.topic === "Другое");
    setErrors((old) => ({
      ...old, [key]: next[key],
      ...(key === "course" && old.group ? { group: next.group } : {}),
      ...(key === "topic" && data.topic !== "Другое" ? { comment: undefined } : {}),
    }));
  }

  function showErrors(form: HTMLFormElement, next: Errors) {
    setReview(undefined);
    setErrors(next);
    focusInvalid(form);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    if (busy || confirmProfile || readingResume || form.querySelector("dialog[open]")) return;
    const data = review ?? readRequest(form, intervals);
    const next = validateRequest(data, closures);
    if (errors.resume) next.resume = errors.resume;
    if (Object.keys(next).length) return showErrors(form, next);
    if (!review) {
      setErrors({});
      setReview({ ...data, id: crypto.randomUUID() });
      window.scrollTo(0, 0);
      return;
    }
    try {
      const item = await createRequest(review, resume);
      if (item) {
        onSubmitted();
        if (location.pathname === "/request") {
          window.history.replaceState(null, "", consultationHref(item.id));
          window.scrollTo(0, 0);
        }
      }
    } catch (error) {
      if (error instanceof FormError) showErrors(form, error.fields);
      else throw error;
    }
  }

  return (
    <main className="space-y-4">
      <div className="flex items-center justify-between text-sm font-semibold text-brand-deep">
        {review ? (
          <button type="button" disabled={busy} onClick={() => setReview(undefined)} className="inline-flex min-h-10 items-center gap-2">
            <ArrowLeft size={16} aria-hidden="true" /> К форме
          </button>
        ) : (
          <StudentLink href="/consultations" className="inline-flex min-h-10 items-center gap-2">
            <ArrowLeft size={16} aria-hidden="true" /> Консультации
          </StudentLink>
        )}
        <span className="text-[13px] font-medium text-muted">Шаг {review ? 2 : 1} из 2</span>
      </div>
      <div className="flex gap-1.5" aria-hidden="true">
        <div className="h-1 flex-1 rounded-full bg-brand" />
        <div className={"h-1 flex-1 rounded-full " + (review ? "bg-brand" : "bg-line")} />
      </div>

      <header>
        <h1 className="text-4xl font-bold tracking-[-0.045em]">{review ? "Проверь заявку" : "Новая заявка"}</h1>
        {!review && <p className="mt-2 text-[15px] leading-snug text-muted">
          Выбери тему и предложи время минимум в два разных рабочих дня.
        </p>}
      </header>

      {confirmProfile && (
        <aside role="alert" className="space-y-3 rounded-2xl bg-brand-soft p-4 text-sm">
          <p>Личные данные в профиле изменились. Обновить их в заявке? Тема, даты и резюме сохранятся.</p>
          <div className="flex flex-wrap gap-3 font-semibold text-brand-deep">
            <button type="button" className="min-h-11" onClick={applyProfileData}>Обновить из профиля</button>
            <button type="button" className="min-h-11" onClick={() => setPrefill({ ...prefill, profile: profile.data, source: "" })}>Оставить как есть</button>
          </div>
        </aside>
      )}
      <form hidden={confirmProfile} method="post" noValidate onSubmit={submit} className="space-y-5"
        onBlur={(e) => !e.relatedTarget && updateField(e.currentTarget, e.target.getAttribute("name") ?? "", true)}
        onChange={(e) => updateField(e.currentTarget, e.target.getAttribute("name") ?? "")}>
        <fieldset hidden={!!review} disabled={!!review} className="min-w-0 space-y-5">
          <Section title="Тема и формат" icon={MessagesSquare}>
            <Field name="topic" error={errors.topic} label="Что хочешь обсудить?">
              <select className={inputClass} {...field("topic")} defaultValue="" required>
                <Options placeholder="Выбери тему" values={topics} />
              </select>
            </Field>
            <fieldset>
              <legend className="mb-2 text-sm font-semibold">Формат встречи</legend>
              <div className="grid grid-cols-3 gap-2">
                {(Object.entries(formatLabels) as [ConsultationFormat, string][]).map(([format, label]) => (
                  <label key={label} className="block">
                    <input type="radio" name="format" value={format} className="peer sr-only" defaultChecked={format === "online"} />
                    <span className="grid min-h-11 cursor-pointer place-items-center rounded-xl border border-line text-sm font-medium text-muted peer-checked:border-brand peer-checked:bg-brand-soft peer-checked:font-semibold peer-checked:text-brand-deep peer-focus-visible:ring-2 peer-focus-visible:ring-brand">
                      {label}
                    </span>
                  </label>
                ))}
              </div>
              {showOffice && <p className="mt-2 text-sm text-muted">{office}</p>}
              {errors.format && <p role="alert" className="text-sm text-red-800">{errors.format}</p>}
            </fieldset>
            <Field name="comment" error={errors.comment} label={customTopic ? "Какой вопрос хочешь обсудить?" : "Комментарий (необязательно)"}>
              <textarea className={inputClass + " resize-y py-3"} {...field("comment")} rows={3} required={customTopic}
                maxLength={1000} placeholder="Например, хочу разобрать резюме перед стажировкой" />
            </Field>
            <ResumePicker file={resume} error={errors.resume} reading={setReadingResume} change={(file, error) => {
              setResume(file);
              setErrors(old => ({ ...old, resume: error }));
            }}/>
          </Section>

          <div aria-invalid={!!errors.intervals} aria-describedby={errors.intervals ? "intervals-error" : undefined} id="availability-section" tabIndex={-1} className="scroll-mt-4">
            <Section title="Когда тебе удобно?" icon={CalendarDays}>
              <p className="text-sm leading-relaxed text-muted">
                Выбери минимум два разных рабочих дня. Можно добавить до трёх интервалов по московскому времени.
              </p>
              <AvailabilityFields intervals={intervals} onChange={(next) => { setIntervals(next); setErrors((old) => ({ ...old, intervals: old.intervals ? optionsError(next, closures) : undefined })); }} />
              {errors.intervals && <p id="intervals-error" role="alert" className="text-sm text-red-800">{errors.intervals}</p>}
            </Section>
          </div>

          <div onChange={() => setPersonalEdited(true)}>
            <StudentFields key={prefill.revision} defaults={prefill.data} source={prefill.source} errors={errors}
              clearDirectionError={() => {
                setPersonalEdited(true);
                setErrors(old => ({ ...old, direction: undefined }));
              }}/>
          </div>

          <div className="space-y-1 text-sm leading-relaxed">
            <div className="flex items-start gap-3 px-1 py-2">
              <input key={prefill.revision} type="checkbox" {...field("consent")} required aria-labelledby="consent-label"
                className="mt-0.5 size-5 shrink-0 cursor-pointer accent-brand" />
              <span id="consent-label">
                <label htmlFor="consent" className="cursor-pointer">Даю согласие на </label>
                <a href={consentPolicy.url} target="_blank" rel="noopener noreferrer"
                  className="font-medium text-brand-deep underline underline-offset-2">
                  обработку персональных данных
                </a>
              </span>
            </div>
            {errors.consent && <p id="consent-error" role="alert" className="text-red-800">{errors.consent}</p>}
          </div>
        </fieldset>
        {review && (
          <div className="space-y-3 wrap-anywhere">
            <Section title={review.topic} icon={MessagesSquare}>
              <div className="space-y-1 text-sm">
                <p className="font-semibold text-brand-deep">
                  {review.format === "any" ? "Онлайн или очно" : formatLabels[review.format]}
                </p>
                {review.format !== "online" && <p>{office}</p>}
              </div>
              <div className="space-y-2">
                <p className="text-sm font-medium text-muted">Удобное время (МСК)</p>
                <TimeOptions times={intervals} closures={closures}/>
              </div>
              {resume && <p className="rounded-xl bg-canvas p-3 text-sm">Резюме · {resume.name}</p>}
              {review.comment && <p className="whitespace-pre-wrap">{review.comment}</p>}
            </Section>
            <Section title="Личные данные" icon={UserRound}>
              <div className="space-y-1 text-[15px]">
                <p className="font-semibold">{review.fullName}</p>
                {review.birthDate && <p>Дата рождения · {review.birthDate}</p>}
                <p>{review.email}</p><p>{review.phone}</p>
                <p>{[review.institute, review.course, review.group].filter(Boolean).join(" · ")}</p>
                <p>{review.direction}</p>
              </div>
            </Section>
            <button type="button" disabled={busy} className="min-h-11 w-full rounded-xl border border-line bg-surface font-semibold text-brand"
              onClick={() => { setReview(undefined); window.scrollTo(0, 0); }}>Исправить данные</button>
            <p className="text-sm text-muted">Встречу подтвердит консультант.</p>
          </div>
        )}
        <button type="submit" disabled={busy || readingResume} className={primaryButton}>
          {readingResume ? "Проверяем резюме…" : busy ? "Отправляем…" : review ? "Отправить заявку" : "Проверить заявку"}
        </button>
      </form>
    </main>
  );
}

export function StudentFields({ defaults, errors, prefix = "", source, clearDirectionError }: {
  defaults?: StudentData; errors: Errors; prefix?: string; source?: string; clearDirectionError: () => void;
}) {
  const [institute, setInstitute] = useState(defaults?.institute ?? "");
  const [course, setCourse] = useState(defaults?.course ?? "");
  const [direction, setDirection] = useState(defaults?.direction ?? "");
  function choose(value: string) {
    setDirection(value);
    clearDirectionError();
  }
  function updateStudies(unit: string, year: string) {
    const changed = unit !== institute || (course && studyLevel(course) !== studyLevel(year));
    const incompatible = changed || (!course && programmes(unit, "").includes(direction));
    if (direction && incompatible && !programmes(unit, year).includes(direction)) choose("");
    setInstitute(unit);
    setCourse(year);
  }

  function field(name: keyof StudentData) {
    const id = prefix + name;
    return { id, name, defaultValue: defaults?.[name] ?? "", "aria-invalid": !!errors[name],
      "aria-describedby": errors[name] ? id + "-error" : undefined };
  }
  return (
    <Section title={prefix === "profile-" ? "Контакты и учёба" : "Личные данные"} icon={UserRound}>
      {source && <p className="text-sm text-muted">Данные из {source}. Изменения останутся только в этой заявке.</p>}
      <Field name={prefix + "fullName"} error={errors.fullName} label="ФИО">
        <input className={inputClass} {...field("fullName")} autoComplete="name" placeholder="Иванов Иван Иванович" maxLength={150} required />
      </Field>
      <Field name={prefix + "birthDate"} error={errors.birthDate} label="Дата рождения (необязательно)">
        <input className={inputClass} {...field("birthDate")} autoComplete="bday" inputMode="numeric"
          placeholder="ДД.ММ.ГГГГ" maxLength={10}
          onBlur={e => { e.currentTarget.value = normalizeBirthDate(e.currentTarget.value); }} />
      </Field>
      <Field name={prefix + "email"} error={errors.email} label="Электронная почта">
        <input className={inputClass} {...field("email")} type="email" autoComplete="email" placeholder="name@edu.mirea.ru" maxLength={254} required />
      </Field>
      <Field name={prefix + "phone"} error={errors.phone} label="Телефон">
        <input className={inputClass} {...field("phone")} type="tel" autoComplete="tel"
          placeholder="+7 (999) 123-45-67" inputMode="tel" required
          onBlur={(event) => {
            const number = normalizePhone(event.currentTarget.value);
            if (number) event.currentTarget.value = number;
          }}
        />
      </Field>
      <Field name={prefix + "institute"} error={errors.institute} label="Институт">
        <select className={inputClass} {...field("institute")} required onChange={e => updateStudies(e.target.value, course)}>
          <Options placeholder="Выбери институт" values={institutes} />
        </select>
      </Field>
      <div className="grid min-[430px]:grid-cols-[1.4fr_1fr] gap-3">
        <Field name={prefix + "course"} error={errors.course} label="Курс или статус">
          <select className={inputClass} {...field("course")} required onChange={e => updateStudies(institute, e.target.value)}>
            <Options placeholder="Выбери курс или статус" values={courses} />
          </select>
        </Field>
        <Field name={prefix + "group"} error={errors.group} label={course === "Выпускник" ? "Группа (необязательно)" : "Группа"}>
          <input className={inputClass} {...field("group")} placeholder="ИКБО-12-23" onBlur={e => { e.currentTarget.value = normalizeGroup(e.currentTarget.value); }} maxLength={40} required={course !== "Выпускник"} />
        </Field>
      </div>
      <Field name={prefix + "direction"} error={errors.direction} label="Направление обучения">
        <DirectionPicker id={prefix + "direction"} institute={institute} course={course}
          value={direction} onPick={choose} error={errors.direction}/>
      </Field>
    </Section>
  );
}
