"use client";

import { ArrowLeft, ArrowUpRight, Bell, BriefcaseBusiness, Check, ChevronDown, ChevronRight, Mail, MessagesSquare, ShieldCheck, Trash2, UserRound } from "lucide-react";
import { useLayoutEffect, useRef, useState, type FormEvent } from "react";
import { consent as consentPolicy } from "@contracts/options.json";
import { CampusArt } from "@/components/campus-art";
import { useUnsavedChanges } from "@/components/unsaved-changes";
import { StudentLink } from "@/components/student-link";
import { useStudentConsultations } from "../model/provider";
import { BackgroundFields, validFact } from "../../letters/background";
import { Notice, Status } from "../../letters/controls";
import { hasBackground, useRead, type ProfileData } from "../../letters/model";
import { StudentFields } from "../request/form";
import { FormError } from "../api/client";
import { focusInvalid, readRequest, validateStudent, type Errors } from "../request/validation";

const box = "divide-y divide-line border-y border-line";
const row = "flex min-h-14 w-full items-center gap-3 text-left text-[15px] font-medium [&>svg]:size-5 [&>svg]:shrink-0 [&>svg]:text-brand [&>svg:last-child]:ml-auto [&>svg:last-child]:size-4 [&>svg:last-child]:text-muted";
const primary = "min-h-12 w-full rounded-2xl bg-brand px-3 font-semibold text-white disabled:opacity-60";

export function StudentInitials({ name }: { name: string }) {
  const initials = name.trim().split(/\s+/).slice(0, 2).map(part => Array.from(part)[0]).join("");
  return initials ? initials.toUpperCase() : <UserRound size={20}/>;
}

function CareerFields({ value, change: setValue, attempted, busy }: {
  value?: ProfileData; change: (data?: ProfileData) => void; attempted: boolean; busy: boolean;
}) {
  const { data: saved, error, retry } = useRead<{ profile: ProfileData }>("/api/letters?section=profile");
  const data = value ?? saved?.profile;
  function change(next?: ProfileData) {
    const original = saved?.profile;
    const same = next && original && next.skills === original.skills && next.experience === original.experience &&
      next.education === original.education && next.noExperience === original.noExperience;
    setValue(same ? undefined : next);
  }
  const [choosing, setChoosing] = useState(false);
  const removingEducation = !!saved?.profile.education && !data?.education;
  const ready = data && validFact("skills", data.skills) && (data.noExperience || validFact("experience", data.experience));
  const clearing = saved && data && hasBackground(saved.profile) && !hasBackground(data);
  return <details className="group min-w-0 rounded-[1.375rem] border border-line bg-surface">
    <summary className="flex min-h-16 list-none items-center gap-3 rounded-[1.375rem] px-4 py-3 [&::-webkit-details-marker]:hidden">
      <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-brand-soft text-brand">
        <BriefcaseBusiness size={19}/>
      </span>
      <span className="min-w-0 grow">
        <span className="flex items-center gap-2 font-semibold">Навыки и опыт
          {ready && <span className="grid size-[18px] shrink-0 place-items-center rounded-full bg-success-soft text-success">
            <Check size={14} strokeWidth={3}/><span className="sr-only">Заполнено</span>
          </span>}
        </span>
        <span className="block text-sm text-muted">{clearing ? "Удалятся при сохранении" : removingEducation ? "Прежняя учёба будет удалена" : "Для сопроводительных писем"}</span>
      </span>
      <ChevronDown size={18} className="shrink-0 text-muted group-open:rotate-180 motion-safe:transition-transform"/>
    </summary>
    <div className="px-4 pb-4">
      <p className="mb-3 text-sm text-muted">Необязательно. Консультант эти данные не увидит.</p>
      {data ? <fieldset disabled={busy} className="grid min-w-0 gap-3">
        <BackgroundFields optional attempted={attempted} data={data} show={key => key !== "education"}
          patch={fields => change({ ...data, ...fields })}/>
        {data.noExperience && data.experience && <p className="text-sm text-muted">
          При сохранении прежнее описание опыта удалится. Сними отметку, чтобы оставить его.
        </p>}
        {saved && hasBackground(saved.profile) && <div className="text-sm">
          {clearing || removingEducation ? <>
            <p role="status" className="text-muted">{clearing
              ? "При сохранении данные для писем удалятся. Резюме и готовые письма останутся."
              : "При сохранении удалится только прежняя запись об учёбе."}</p>
            <button type="button" className="min-h-11 font-medium text-brand" onClick={() =>
              change(clearing ? undefined : { ...data, education: saved.profile.education })}>
              {clearing ? "Вернуть сохранённые данные" : "Отменить удаление"}
            </button>
          </> : choosing && data.education ? <div className="grid rounded-xl bg-canvas px-3 py-2">
            <p className="font-semibold">Что очистить при сохранении?</p>
            <p className="mt-1 wrap-anywhere text-muted">Прежняя запись об учёбе — {data.education}</p>
            <button type="button" className="min-h-11 text-left font-medium text-brand" onClick={() => {
              change({ ...data, education: "" });
              setChoosing(false);
            }}>Только прежнюю запись</button>
            <button type="button" className="min-h-11 text-left font-medium text-red-800" onClick={() => {
              change({ ...data, education: "", skills: "", experience: "", noExperience: false });
              setChoosing(false);
            }}>Все данные для писем</button>
            <button type="button" className="min-h-11 text-left font-medium text-muted" onClick={() => setChoosing(false)}>Отмена</button>
          </div> : <button type="button" className="inline-flex min-h-11 items-center gap-2 font-medium text-red-700" onClick={() => {
            if (data.education) setChoosing(true);
            else change({ ...data, skills: "", experience: "", noExperience: false });
          }}>
            <Trash2 size={16}/>Очистить данные для писем
          </button>}
        </div>}
      </fieldset> : error ? <Notice error="Не удалось загрузить навыки и опыт. При сохранении остальные данные обновятся, а эти останутся без изменений." retry={retry}/>
        : <Status>Загружаем навыки и опыт…</Status>}
    </div>
  </details>;
}

function contactSnapshot(form: HTMLFormElement) {
  return JSON.stringify({ ...readRequest(form, []), consent: false });
}

export function ProfileScreen() {
  const { profile, consultations, saveProfile, busy, channels } = useStudentConsultations();
  const student = profile.data;
  const [section, setSection] = useState<"main" | "data" | "alerts">("main");
  const [draft, setDraft] = useState(profile);
  const [career, setCareer] = useState<ProfileData>();
  const [attempted, setAttempted] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const name = student?.fullName ?? "";
  const telegram = channels.includes("telegram");
  const formRef = useRef<HTMLFormElement>(null);
  const initialContacts = useRef("");
  const [contactsChanged, setContactsChanged] = useState(false);
  const alertsChanged = draft.updates !== profile.updates || draft.reminders !== profile.reminders;
  const dirty = section === "data" ? contactsChanged || !!career : section === "alerts" && alertsChanged;
  const leave = useUnsavedChanges(dirty, section !== "main" && busy);

  useLayoutEffect(() => {
    if (section === "data" && formRef.current) initialContacts.current = contactSnapshot(formRef.current);
  }, [section]);

  function checkContacts() {
    // The direction picker writes its selection to a hidden field on the next render.
    queueMicrotask(() => {
      if (formRef.current) setContactsChanged(contactSnapshot(formRef.current) !== initialContacts.current);
    });
  }

  function edit(section: "data" | "alerts") {
    setNotice(""); setError(""); setErrors({}); setDraft(profile); setSection(section);
    setCareer(undefined); setAttempted(false); setContactsChanged(false);
    window.scrollTo(0, 0);
  }

  function updateField(form: HTMLFormElement, name: string, blur = false) {
    if (section !== "data" || !name) return;
    checkContacts();
    const key = name as keyof Errors;
    if (!blur && !errors[key] && !(key === "course" && errors.group)) return;
    const next = validateStudent(readRequest(form, []));
    setErrors(old => ({
      ...old, [key]: next[key],
      ...(key === "course" && old.group ? { group: next.group } : {}),
    }));
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    const form = e.currentTarget;
    setError("");
    try {
      if (section === "data") {
        const onlyCareer = (e.nativeEvent as SubmitEvent).submitter?.id === "save-career";
        const request = readRequest(form, []);
        const issues = validateStudent(request);
        const invalid = onlyCareer ? (issues.consent ? { consent: issues.consent } : {}) : issues;
        setErrors(invalid);
        setAttempted(true);
        const invalidField = form.querySelector('[data-invalid="true"]');
        if (invalidField || Object.keys(invalid).length) {
          invalidField?.closest("details")?.setAttribute("open", "");
          focusInvalid(form);
          return;
        }
        const { fullName, birthDate, phone, email, institute, course, group, direction, consent } = request;
        const background = career && { ...career, experience: career.noExperience ? "" : career.experience };
        if (onlyCareer) {
          if (!background) return;
          await saveProfile({ version: draft.version, consent, career: background });
          setNotice("Данные для писем сохранены. Личные данные не изменились.");
        } else {
          await saveProfile({ version: draft.version, consent, career: background,
            data: { fullName, birthDate, phone, email, institute, course, group, direction } });
          setNotice("Профиль сохранён. Новые заявки и письма будут использовать актуальные данные.");
        }
      } else {
        await saveProfile({ version: draft.version, updates: draft.updates, reminders: draft.reminders });
        setNotice("Настройки уведомлений сохранены.");
      }
      setSection("main"); window.scrollTo(0, 0);
    } catch (e) {
      if (e instanceof FormError) {
        setErrors(e.fields);
        focusInvalid(form);
      } else setError(e instanceof Error ? e.message : "Не удалось сохранить изменения.");
    }
  }

  if (section !== "main") return <main className="space-y-4">
    <button className="flex min-h-10 items-center gap-2 font-semibold text-brand" disabled={busy}
      onClick={() => leave(() => { setSection("main"); window.scrollTo(0, 0); })}><ArrowLeft size={18}/>К профилю</button>
    <h1 className="text-3xl font-bold tracking-tight">{section === "data" ? "Личные данные" : "Уведомления"}</h1>
    <form ref={formRef} className="space-y-4" noValidate onSubmit={submit}
      onBlur={e => !e.relatedTarget && updateField(e.currentTarget, e.target.getAttribute("name") ?? "", true)}
      onChange={e => updateField(e.currentTarget, e.target.getAttribute("name") ?? "")}>
      {section === "data" ? <>
        <p className="text-sm text-muted">{!draft.data && consultations.length
          ? "Мы подставили данные из последней заявки. Проверь их перед сохранением."
          : "Данные подставятся в новые заявки и письма."}</p>
        <StudentFields prefix="profile-" defaults={draft.data ?? consultations[0]} errors={errors}
          clearDirectionError={() => { setErrors(old => ({ ...old, direction: undefined })); checkContacts(); }}/>
        <CareerFields value={career} change={setCareer} attempted={attempted} busy={busy}/>
        <div className="flex items-start gap-2 text-sm">
          <input className="size-5 shrink-0 accent-brand" id="profile-consent" type="checkbox" name="consent" required
            aria-labelledby="profile-consent-label" aria-invalid={!!errors.consent}
            aria-describedby={errors.consent ? "profile-consent-error" : undefined}/>
          <span id="profile-consent-label"><label htmlFor="profile-consent">Даю согласие на </label>
            <a className="text-brand underline" href={consentPolicy.url} target="_blank" rel="noopener noreferrer">обработку персональных данных</a></span>
        </div>
        {errors.consent && <p id="profile-consent-error" role="alert" className="text-sm text-red-800">{errors.consent}</p>}
      </> : <>
        <p className="text-sm text-muted">{telegram ? "Уведомления придут в личный чат с ботом." : "Отправка в Telegram отключена."}</p>
        <div className={box}>
          {([["updates", "Статусы заявок, переносы и отмены"], ["reminders", "Напоминания о встречах и подтверждении времени"]] as const).map(([key,label]) =>
            <label key={key} className={row}>{label}<input className="ml-auto size-5 shrink-0 accent-brand" type="checkbox" checked={draft[key]}
              onChange={e => setDraft({ ...draft, [key]: e.target.checked })}/></label>)}
        </div>
        {telegram && draft.reminders && <p className="text-sm text-muted">Бот напомнит о встрече за час, если её назначили заранее.{draft.updates && " Если консультант предложил время больше чем за сутки и ты ещё не ответил, напомним за 24 часа до встречи."}</p>}
        {telegram && <p className="text-sm text-muted">Ссылку на онлайн-встречу бот пришлёт независимо от этих настроек.</p>}
      </>}
      {error && <p role="alert" className="text-red-800">{error}</p>}
      <button className={primary} disabled={busy}>{busy ? "Сохраняем…" : "Сохранить"}</button>
      {section === "data" && !draft.data && career && <button type="submit" id="save-career"
        className="min-h-11 w-full text-sm font-semibold text-brand" disabled={busy}>Сохранить только данные для писем</button>}
    </form>
  </main>;

  return <main className="space-y-4">
    <h1 className="text-3xl font-bold tracking-tight">Профиль</h1>
    {notice && <p role="status" className="rounded-xl bg-success-soft p-3 text-sm text-success">{notice}</p>}
    {student ? <button className="profile-pass grid w-full gap-4 rounded-2xl p-5 text-left" onClick={() => edit("data")}>
      <span className="flex items-center gap-3.5">
        <span className="grid size-14 shrink-0 place-items-center rounded-full bg-brand text-xl font-semibold text-white">
          <StudentInitials name={name}/>
        </span>
        <span className="grid min-w-0 grow gap-1 wrap-anywhere">
          <strong className="text-[19px] leading-tight">{name}</strong>
          <span className="text-sm text-[#405777]">{[student.institute, student.course, student.group].filter(Boolean).join(" · ")}</span>
        </span>
      </span>
      <span className="flex items-center justify-between border-t border-dashed border-[#b2c4e6] pt-3 text-sm font-semibold text-brand">
        Изменить личные данные <ChevronRight size={17}/>
      </span>
    </button> : <section className="profile-pass rounded-2xl p-4 min-[385px]:p-5">
      <div className="flex items-center gap-1">
        <div className="grow">
          <h2 className="text-xl font-bold">Быстрая запись</h2>
          <p className="mt-2 text-sm leading-snug text-[#405777]">{consultations.length
            ? "Проверь данные из последней заявки и сохрани их для новых записей."
            : "Профиль необязателен. С ним данные в заявке заполнятся автоматически."}</p>
        </div>
        <CampusArt subject="profile" className="-mr-2 w-[31%] shrink-0"/>
      </div>
      <button className={primary + " mt-4 text-[15px]"} onClick={() => edit("data")}>
        {consultations.length ? "Проверить и сохранить данные" : "Заполнить профиль"}
      </button>
    </section>}
    <section className="space-y-3 pt-1"><h2 className="text-lg font-semibold">Моя карьера</h2>
      <div className={box}>
        <StudentLink className={row} href="/consultations"><MessagesSquare/>Мои консультации<ChevronRight/></StudentLink>
        <StudentLink className={row} href="/letters?library=1"><Mail/>Мои письма<ChevronRight/></StudentLink>
      </div>
    </section>
    <section className="space-y-3 pt-1"><h2 className="text-lg font-semibold">Настройки</h2>
      <div className={box}>
        <button className={row} onClick={() => edit("alerts")}><Bell/>Уведомления<ChevronRight/></button>
        <a className={row} href={consentPolicy.url} target="_blank" rel="noopener noreferrer"><ShieldCheck/>Персональные данные<ArrowUpRight/></a>
      </div>
    </section>
  </main>;
}
