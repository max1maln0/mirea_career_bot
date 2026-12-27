"use client";

import { ArrowLeft, ArrowUpRight, Bell, ChevronRight, Mail, MessagesSquare, ShieldCheck, UserRound } from "lucide-react";
import { useState, type FormEvent } from "react";
import { consent as consentPolicy } from "@contracts/options.json";
import { CampusArt } from "@/components/campus-art";
import { StudentLink } from "@/components/student-link";
import { useStudentConsultations } from "../model/provider";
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

export function ProfileScreen() {
  const { profile, consultations, saveProfile, busy, channels } = useStudentConsultations();
  const student = profile.data;
  const [section, setSection] = useState<"main" | "data" | "alerts">("main");
  const [draft, setDraft] = useState(profile);
  const [errors, setErrors] = useState<Errors>({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const name = student?.fullName ?? "";
  const telegram = channels.includes("telegram");

  function edit(section: "data" | "alerts") {
    setNotice(""); setError(""); setErrors({}); setDraft(profile); setSection(section);
    window.scrollTo(0, 0);
  }

  function updateField(form: HTMLFormElement, name: string, blur = false) {
    if (section !== "data" || !name) return;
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
        const request = readRequest(e.currentTarget, []);
        const issues = validateStudent(request);
        setErrors(issues);
        if (Object.keys(issues).length) {
          focusInvalid(form);
          return;
        }
        const { fullName, birthDate, phone, email, institute, course, group, direction, consent } = request;
        await saveProfile({ version: draft.version, consent, data: { fullName, birthDate, phone, email, institute, course, group, direction } });
        setNotice("Профиль сохранён. Данные подставятся в новые заявки.");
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
      onClick={() => { setSection("main"); window.scrollTo(0, 0); }}><ArrowLeft size={18}/>К профилю</button>
    <h1 className="text-3xl font-bold tracking-tight">{section === "data" ? "Личные данные" : "Уведомления"}</h1>
    <form className="space-y-4" noValidate onSubmit={submit}
      onBlur={e => !e.relatedTarget && updateField(e.currentTarget, e.target.getAttribute("name") ?? "", true)}
      onChange={e => updateField(e.currentTarget, e.target.getAttribute("name") ?? "")}>
      {section === "data" ? <>
        <p className="text-sm text-muted">{!draft.data && consultations.length
          ? "Мы подставили данные из последней заявки. Проверь их перед сохранением."
          : "Данные обновятся в новых заявках и черновике. Если ты уже редактировал черновик, сможешь выбрать, какие данные оставить. Отправленные заявки не изменятся."}</p>
        <StudentFields prefix="profile-" defaults={draft.data ?? consultations[0]} errors={errors}
          clearDirectionError={() => setErrors(old => ({ ...old, direction: undefined }))}/>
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
        {telegram && draft.reminders && <p className="text-sm text-muted">Бот напомнит о встрече за час.{draft.updates && " Если ты ещё не подтвердил предложенное время, бот напомнит об этом за сутки до встречи."}</p>}
        {telegram && <p className="text-sm text-muted">Ссылку на онлайн-встречу бот пришлёт независимо от этих настроек.</p>}
      </>}
      {error && <p role="alert" className="text-red-800">{error}</p>}
      <button className={primary} disabled={busy}>{busy ? "Сохраняем…" : "Сохранить"}</button>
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
        <StudentLink className={row} href="/letters?profile=1"><Mail/>Для сопроводительных писем<ChevronRight/></StudentLink>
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
