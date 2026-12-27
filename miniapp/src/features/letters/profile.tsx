import { ChevronRight } from "lucide-react";
import { useEffect, useState } from "react";
import { consent as policy } from "@contracts/options.json";
import { Field, Form, Generating, input, Notice, primary, Status } from "./controls";
import { availableAi, hasBackground, styles, useAction, type AiProvider, type Background, type Catalog, type Facts, type Style } from "./model";
import type { Job } from "./vacancy";

export type Options = { style: Style; aiId?: string };
export type Candidate = Background & { motivation: string };

type Settings = {
  ai: AiProvider | null; options: Options; change: (options: Options) => void;
};

export function StylePicker({ ai, options, change }: Settings) {
  return <>
    <fieldset className="min-w-0">
      <legend className="mb-2 text-[15px] font-semibold">Стиль письма</legend>
      <div className="grid gap-1 rounded-xl bg-surface p-1 min-[310px]:grid-cols-[1fr_1.5fr_1fr]">
        {(Object.keys(styles) as Style[]).map(style => <label key={style}>
          <input className="peer sr-only" type="radio" name="style" checked={options.style === style}
            onChange={() => change({ ...options, style })}/>
          <span className="grid min-h-11 cursor-pointer place-items-center rounded-lg text-[13px] font-medium text-muted peer-checked:bg-brand-soft peer-checked:font-semibold peer-checked:text-brand-deep peer-focus-visible:ring-2 peer-focus-visible:ring-brand min-[375px]:text-sm">
            {styles[style]}
          </span>
        </label>)}
      </div>
    </fieldset>
    {ai && <label className="flex items-start gap-2.5 text-sm">
      <input type="checkbox" className="size-5 shrink-0 accent-brand" checked={options.aiId === ai.id}
        onChange={event => change({ ...options, aiId: event.target.checked ? ai.id : undefined })}/>
      <span className="min-w-0 wrap-anywhere"><strong className="font-semibold">Использовать {ai.name} один раз</strong>
        <span className="mt-1 block text-muted">На {ai.host} отправим только тему задачи, стиль и акцент письма. Поля анкеты и текст вакансии останутся в сервисе.</span>
      </span>
    </label>}
  </>;
}

type BackgroundProps = {
  data: Background; attempted: boolean; patch: (fields: Partial<Background>) => void; optional?: boolean;
};

export function BackgroundFields({ data, attempted, patch, optional }: BackgroundProps) {
  return <>
    <Field label="Место учёбы" hint="РТУ МИРЭА, прикладная информатика, 2 курс" max={300} rows={2}
      optional={optional} attempted={attempted} value={data.education} change={education => patch({ education })}/>
    <Field label="Навыки" hint="SQL, Excel, анализ данных" max={500} rows={2}
      optional={optional} attempted={attempted} value={data.skills} change={skills => patch({ skills })}/>
    <div>
      {!data.noExperience && <Field label="Опыт, практика или учебные проекты" hint="На практике подготовил отчёт в Excel и автоматизировал сверку данных."
        max={1200} rows={4} optional={optional} attempted={attempted} value={data.experience} change={experience => patch({ experience })}/>}
      <label className="flex min-h-11 items-center gap-2.5 text-[15px]">
        <input className="size-5 shrink-0 accent-brand" type="checkbox" checked={data.noExperience}
          onChange={event => patch({ noExperience: event.target.checked })}/>
        Опыта пока нет
      </label>
    </div>
  </>;
}

type Props = {
  job?: Job; catalog: Catalog; generate: (data: Candidate, options: Options) => void; busy: boolean;
  error: string; edit: () => void; back: () => void; loading: (busy: boolean) => void;
};

export function Profile({ job, catalog, generate, busy, error, edit, back, loading }: Props) {
  const [id, setId] = useState("");
  const ai = availableAi(catalog);
  const profile = catalog.profile;
  const filled = hasBackground(profile);
  const fallback = { ...profile, education: profile.education || catalog.education };
  const [records, setRecords] = useState<Record<string, Background>>({ "": fallback });
  // Keep the student's background across vacancies, but never reuse a reason for a different opening.
  const [reason, setReason] = useState<{ job: Job; text: string }>();
  const motivation = job && reason?.job === job ? reason.text : "";
  const [options, setOptions] = useState<Options>({ style: "business" });
  const [consent, setConsent] = useState(false);
  const resume = useAction();
  const data = records[id];
  useEffect(() => {
    setOptions(old => ({ style: old.style }));
    setConsent(false);
  }, [job, ai]);

  async function select(key: string) {
    resume.clear();
    setOptions(old => ({ style: old.style }));
    setConsent(false);
    if (records[key]) { setId(key); return; }
    loading(true);
    await resume.send<Facts>({ action: "resume", id: key }, record => {
      setRecords(old => ({ ...old, [key]: {
        education: record.education || fallback.education,
        skills: record.skills || fallback.skills,
        experience: record.experience || fallback.experience,
        noExperience: !record.experience && fallback.noExperience,
      } }));
      setId(key);
    });
    loading(false);
  }

  function patch(fields: Partial<typeof data>) {
    edit();
    setRecords({ ...records, [id]: { ...data, ...fields } });
  }

  return <Form submit={() => {
    if (!consent) return;
    generate({ ...data, experience: data.noExperience ? "" : data.experience, noExperience: !!data.noExperience, motivation }, options);
    setOptions({ style: options.style });
  }}>{attempted =>
    <fieldset className="min-w-0 space-y-4" disabled={busy || resume.busy}>
      {job && <button type="button" className="profile-pass flex w-full items-center gap-2 rounded-2xl px-4 py-3 text-left" onClick={back}>
        <span className="grid min-w-0 grow gap-0.5 wrap-anywhere">
          <strong className="line-clamp-2 font-semibold">{job.title}</strong>
          {job.company && <span className="line-clamp-1 text-sm text-muted">{job.company}</span>}
        </span>
        <ChevronRight className="shrink-0 text-brand" size={18}/><span className="sr-only">Изменить вакансию</span>
      </button>}
      {catalog.resumes.length > 0 && <div>
        <label className="block text-[15px] font-semibold">Откуда взять данные?
          <select className={input + " mt-1.5"} value={id} onChange={event => void select(event.target.value)}>
            <option value="">{filled ? "Моя анкета" : "Короткая анкета"}</option>
            {catalog.resumes.map(item => <option key={item.id} value={item.id}>{item.title} · {item.date}</option>)}
          </select>
        </label>
        {resume.busy ? <Status>Загружаем резюме…</Status> : <p className="mt-1.5 text-sm text-muted">
          {id ? "Проверь данные. Правки не изменят резюме или профиль." : filled ? "Правки здесь не изменят профиль." : "Можно выбрать готовое резюме из бота."}
        </p>}
        <Notice error={resume.error}/>
      </div>}
      <BackgroundFields data={data} patch={patch} attempted={attempted}/>
      <Field label="Почему эта вакансия?" hint="Хочу поработать с данными о поведении пользователей." optional showOptional min={1} max={400}
        rows={2} value={motivation} change={text => { if (job) { edit(); setReason({ job, text }); } }}/>
      <StylePicker ai={ai} options={options} change={setOptions}/>
      <div>
        <div className="flex items-start gap-2.5 text-sm">
          <input type="checkbox" className="mt-0.5 size-5 shrink-0 accent-brand" id="compose-consent"
            checked={consent} required onChange={event => setConsent(event.target.checked)}
            aria-labelledby="compose-consent-label" data-invalid={!consent} aria-invalid={attempted && !consent}/>
          <span id="compose-consent-label">
            <label htmlFor="compose-consent">Даю согласие на </label>
            <a href={policy.url} target="_blank" rel="noopener noreferrer" className="font-medium text-brand underline">обработку данных</a>
            <label htmlFor="compose-consent"> для составления письма.</label>
          </span>
        </div>
        {attempted && !consent && <p role="alert" className="mt-1 text-sm text-red-800">Для составления письма нужно согласие.</p>}
      </div>
      <Notice error={error}/>
      <button className={primary}>{busy ? <Generating/> : options.aiId ? (error ? "Повторить с ИИ" : "Составить с ИИ")
        : ai ? "Составить без ИИ" : "Составить письмо"}</button>
    </fieldset>}
  </Form>;
}
