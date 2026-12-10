"use client";

import { ArrowLeft, ArrowUpRight, Bell, ChevronRight, FilePlus2, MessagesSquare, ShieldCheck, UserRound } from "lucide-react";
import { useState, type FormEvent } from "react";
import { StudentLink } from "@/components/student-link";
import { useStudentConsultations } from "../model/provider";
import { StudentFields } from "../request/form";
import { readRequest, validateStudent, type Errors } from "../request/validation";

const box = "divide-y divide-line rounded-[1.375rem] border border-line bg-surface px-4";
const row = "flex min-h-14 w-full items-center gap-3 text-left text-[15px] [&>svg]:size-5 [&>svg]:shrink-0 [&>svg]:text-brand [&>svg:last-child]:ml-auto";
const primary = "min-h-12 w-full rounded-2xl bg-brand px-3 font-semibold text-white disabled:opacity-60";
const privacy = "https://www.mirea.ru/docs/256610/";

export function ProfileScreen() {
  const { profile, consultations, saveProfile, busy, firstName, channels, demo } = useStudentConsultations();
  const student = profile.data ?? consultations[0];
  const [section, setSection] = useState<"main" | "data" | "alerts">("main");
  const [draft, setDraft] = useState(profile);
  const [errors, setErrors] = useState<Errors>({});
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const name = student?.fullName || firstName;
  const telegram = channels.includes("telegram");

  function edit(section: "data" | "alerts") {
    setNotice(""); setError(""); setErrors({}); setDraft(profile); setSection(section);
    window.scrollTo(0, 0);
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (busy) return;
    setError("");
    try {
      if (section === "data") {
        const request = readRequest(e.currentTarget, []);
        const issues = validateStudent(request);
        setErrors(issues);
        if (Object.keys(issues).length) {
          const target = document.getElementById("profile-" + Object.keys(issues)[0]);
          target?.focus(); target?.scrollIntoView({ block: "center" }); return;
        }
        const { fullName, phone, email, institute, course, group, direction, consent } = request;
        await saveProfile({ version: draft.version, consent, data: { fullName, phone, email, institute, course, group, direction } });
        setNotice("Профиль сохранён. Данные подставятся в новые заявки.");
      } else {
        await saveProfile({ version: draft.version, updates: draft.updates, reminders: draft.reminders });
        setNotice("Настройки уведомлений сохранены.");
      }
      setSection("main"); window.scrollTo(0, 0);
    } catch (e) { setError(e instanceof Error ? e.message : "Не удалось сохранить изменения."); }
  }

  if (section !== "main") return <main className="space-y-4">
    <button className="flex min-h-10 items-center gap-2 font-semibold text-brand" disabled={busy}
      onClick={() => { setSection("main"); window.scrollTo(0, 0); }}><ArrowLeft size={18}/>К профилю</button>
    <h1 className="text-3xl font-bold tracking-tight">{section === "data" ? "Личные данные" : "Уведомления"}</h1>
    <form className="space-y-4" noValidate onSubmit={submit}>
      {section === "data" ? <>
        <p className="text-sm text-muted">Данные используются для новых заявок. В уже отправленных заявках и открытом черновике они останутся прежними.</p>
        {demo && <p className="rounded-xl bg-attention-soft p-3 text-sm text-attention">Тестовый режим. Используй вымышленные данные.</p>}
        <StudentFields prefix="profile-" defaults={draft.data ?? consultations[0]} errors={errors}/>
        <div className="flex items-start gap-2 text-sm">
          <input className="size-5 shrink-0 accent-brand" id="profile-consent" type="checkbox" name="consent"/>
          <span><label htmlFor="profile-consent">Даю согласие на </label>
            <a className="text-brand underline" href={privacy} target="_blank" rel="noopener noreferrer">обработку персональных данных</a></span>
        </div>
        {errors.consent && <p role="alert" className="text-sm text-red-800">{errors.consent}</p>}
      </> : <>
        <p className="text-sm text-muted">{telegram ? "Уведомления придут в личный чат с ботом." : "На этом стенде отправка в Telegram отключена."}</p>
        <div className={box}>
          {([["updates", "Статусы заявок, переносы и отмены"], ["reminders", "Напоминание за час до встречи"]] as const).map(([key,label]) =>
            <label key={key} className={row}>{label}<input className="ml-auto size-5 shrink-0 accent-brand" type="checkbox" checked={draft[key]}
              onChange={e => setDraft({ ...draft, [key]: e.target.checked })}/></label>)}
        </div>
        {telegram && <p className="text-sm text-muted">Ссылку на онлайн-встречу бот пришлёт независимо от этих настроек.</p>}
      </>}
      {error && <p role="alert" className="text-red-800">{error}</p>}
      <button className={primary} disabled={busy}>{busy ? "Сохраняем…" : "Сохранить"}</button>
    </form>
  </main>;

  return <main className="space-y-4">
    <div className="flex items-center justify-between"><h1 className="text-3xl font-bold tracking-tight">Профиль</h1>
      <StudentLink href="/" className="flex min-h-10 items-center gap-1 text-sm font-semibold text-brand">На главную<ArrowUpRight size={17}/></StudentLink></div>
    {notice && <p role="status" className="rounded-xl bg-success-soft p-3 text-sm text-success">{notice}</p>}
    <section className="flex items-center gap-3 rounded-[1.375rem] border border-line bg-surface p-4">
      <span className="grid size-14 shrink-0 place-items-center rounded-full bg-brand text-xl font-semibold text-white">
        {name ? name.split(/ +/).slice(0,2).map(s => Array.from(s)[0]).join("").toUpperCase() : <UserRound/>}
      </span>
      <div className="min-w-0 space-y-1 wrap-anywhere">
        <h2 className="text-xl font-semibold tracking-tight">{name || "Студент РТУ МИРЭА"}</h2>
        <p className="text-sm text-muted">{student ? [student.institute, student.course, student.group].join(" · ") : "Заполни профиль для быстрой записи."}</p>
      </div>
    </section>
    {student && !profile.data && <p className="text-sm text-muted">Показаны данные из последней заявки.</p>}
    <div className={box}>
      <button className={row + " py-3"} onClick={() => edit("data")}>
        <UserRound/>
        <span className="grid gap-0.5">
          <span className="font-semibold">Личные данные</span>
          <span className="text-[13px] text-muted">ФИО, учёба, телефон и почта</span>
        </span>
        <ChevronRight/>
      </button>
    </div>
    <section className="space-y-2"><h2 className="text-xl font-semibold tracking-tight">Моя карьера</h2>
      <div className={box}>
        <StudentLink className={row} href="/consultations"><MessagesSquare/>Мои консультации<ChevronRight/></StudentLink>
        <a className={row} href="https://hh.ru/applicant/resumes/new" target="_blank" rel="noopener noreferrer">
          <FilePlus2/>Создать резюме на hh.ru<ArrowUpRight/>
        </a>
      </div>
    </section>
    <section className="space-y-2"><h2 className="text-xl font-semibold tracking-tight">Настройки</h2>
      <div className={box}>
        <button className={row} onClick={() => edit("alerts")}><Bell/>Уведомления<ChevronRight/></button>
        <a className={row} href={privacy} target="_blank" rel="noopener noreferrer"><ShieldCheck/>Персональные данные<ArrowUpRight/></a>
      </div>
    </section>
  </main>;
}
