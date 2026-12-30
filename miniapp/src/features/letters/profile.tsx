import { BriefcaseBusiness, Check, GraduationCap, Pencil, Wrench } from "lucide-react";
import { useEffect, useState } from "react";
import { consent as policy } from "@contracts/options.json";
import { BackgroundFields, validFact } from "./background";
import { Form, Generating, input, link, Notice, primary, Status } from "./controls";
import { availableAi, hasBackground, styles, useAction, type AiProvider, type Background, type Catalog, type Facts, type Style } from "./model";
import type { Job } from "./vacancy";

export const aiDisclosure = "Передадим только темы и задачи вакансии, совпавшие навыки из анкеты, стиль и акцент письма. "
  + "Все пункты из справочника. Тексты анкеты и вакансии не отправим.";

export type Options = { style: Style; aiId?: string };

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
    {ai && <label className="flex min-h-11 items-start gap-2.5 text-sm">
      <input type="checkbox" className="size-5 shrink-0 accent-brand" checked={options.aiId === ai.id}
        onChange={event => change({ ...options, aiId: event.target.checked ? ai.id : undefined })}/>
      <span className="min-w-0 wrap-anywhere"><strong className="font-medium">Использовать {ai.name}</strong>
        <span className="block text-muted">{ai.host} · Один запрос</span>
        {options.aiId === ai.id && <span className="mt-1 block text-muted">{aiDisclosure}</span>}
      </span>
    </label>}
  </>;
}

const fields = [
  ["education", "Учёба", GraduationCap],
  ["skills", "Навыки", Wrench],
  ["experience", "Опыт", BriefcaseBusiness],
] as const;

function entry(data: Background) {
  const missing = fields.filter(([key]) => !validFact(key, data[key]) && !(key === "experience" && data.noExperience))
    .map(([key]) => key);
  return { data, missing };
}

type Props = {
  job?: Job; catalog: Catalog; generate: (data: Background, options: Options) => void; busy: boolean;
  error: string; edit: () => void; loading: (busy: boolean) => void;
};

export function Profile({ job, catalog, generate, busy, error, edit, loading }: Props) {
  const [id, setId] = useState("");
  const ai = availableAi(catalog);
  const profile = catalog.profile;
  const fallback = { ...profile, education: catalog.education || profile.education };
  const filled = hasBackground(fallback);
  const [records, setRecords] = useState<Record<string, ReturnType<typeof entry>>>({ "": entry(fallback) });
  const [editing, setEditing] = useState(false);
  const [editAttempted, setEditAttempted] = useState(false);
  const [options, setOptions] = useState<Options>({ style: "business" });
  const [consent, setConsent] = useState(false);
  const resume = useAction();
  const { data, missing } = records[id];
  const hasSummary = missing.length < fields.length;
  const show = (key: keyof Facts) => editing || missing.includes(key);
  useEffect(() => {
    setOptions(old => ({ style: old.style }));
    setConsent(false);
  }, [job, ai]);

  async function select(key: string) {
    resume.clear();
    setRecords(old => ({ ...old, [id]: entry(data) }));
    setEditing(false);
    setEditAttempted(false);
    setOptions(old => ({ style: old.style }));
    setConsent(false);
    if (records[key]) { setId(key); return; }
    loading(true);
    await resume.send<Facts>({ action: "resume", id: key }, record => {
      const hasExperience = validFact("experience", record.experience);
      setRecords(old => ({ ...old, [key]: entry({
        education: validFact("education", record.education) ? record.education : fallback.education,
        skills: validFact("skills", record.skills) ? record.skills : fallback.skills,
        experience: hasExperience ? record.experience : fallback.experience,
        noExperience: !hasExperience && fallback.noExperience,
      }) }));
      setId(key);
    });
    loading(false);
  }

  function patch(fields: Partial<typeof data>) {
    edit();
    setConsent(false);
    setRecords({ ...records, [id]: { ...records[id], data: { ...data, ...fields } } });
  }

  function collapse(button: HTMLButtonElement) {
    const invalid = button.closest("section")?.querySelector<HTMLElement>('[data-invalid="true"]');
    if (invalid) {
      setEditAttempted(true);
      invalid.focus();
      return;
    }
    setEditAttempted(false);
    setRecords({ ...records, [id]: entry(data) });
    setEditing(false);
  }

  return <Form submit={() => {
    if (!consent) return;
    generate({ ...data, experience: data.noExperience ? "" : data.experience, noExperience: !!data.noExperience }, options);
    setOptions({ style: options.style });
  }}>{attempted =>
    <fieldset className="min-w-0 space-y-4" disabled={busy || resume.busy}>
      <section className="min-w-0 space-y-3 rounded-2xl border border-line bg-surface px-4 pb-4 pt-3">
        <div className="flex min-h-6 items-center justify-between gap-2">
          <h2 className="text-[16px] font-semibold">{id || catalog.resumes.length ? "Данные для письма" : filled ? "Из профиля" : "О себе"}</h2>
          {hasSummary && !editing && <button type="button" className={link + " -my-2.5"} onClick={() => setEditing(true)}>
            <Pencil size={15}/>Изменить
          </button>}
        </div>
        {catalog.resumes.length > 0 && <label className="block min-w-0">
          <span className="sr-only">Откуда взять данные?</span>
          <select className={input + " truncate font-medium"} value={id} onChange={event => void select(event.target.value)}>
            <option value="">{filled ? "Мой профиль" : "Короткая анкета"}</option>
            {catalog.resumes.map(item => <option key={item.id} value={item.id}>{item.title} · {item.date}</option>)}
          </select>
        </label>}
        {resume.busy && <Status>Загружаем резюме…</Status>}
        <Notice error={resume.error}/>
        {!editing && !missing.length && <dl className="grid gap-2">
          {fields.map(([key, label, Icon]) => <div key={key} className="flex min-w-0 gap-2.5">
            <dt className="pt-0.5 text-brand"><Icon size={17}/><span className="sr-only">{label}</span></dt>
            <dd className="line-clamp-2 min-w-0 text-[15px] leading-snug wrap-anywhere">
              {key === "experience" && data.noExperience ? "Опыта пока нет" : data[key]}
            </dd>
          </div>)}
        </dl>}
        {editing && profile.education && data.education !== profile.education &&
          <button type="button" className={link + " text-left wrap-anywhere"} onClick={() => patch({ education: profile.education })}>
            Использовать прежнее образование · {profile.education}
          </button>}
        <BackgroundFields data={data} patch={patch} attempted={attempted || editAttempted} show={show}/>
        {(editing || missing.length > 0) && <p className="text-sm leading-snug text-muted">
          Изменения только для этого письма.
        </p>}
        {editing && <button type="button" className={link + " w-full justify-center rounded-xl bg-brand-soft"}
          onClick={event => collapse(event.currentTarget)}><Check size={17}/>Готово</button>}
      </section>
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
