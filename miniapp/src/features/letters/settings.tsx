import { ArrowRight, FolderOpen, Trash2 } from "lucide-react";
import { useState } from "react";
import { consent as policy } from "@contracts/options.json";
import { StudentLink } from "@/components/student-link";
import { Back, Confirm, Form, link, Notice, primary, Status, type Confirmation } from "./controls";
import { hasBackground, useAction, useRead, type Background, type Catalog, type ProfileData } from "./model";
import { BackgroundFields } from "./profile";

const empty: Background = { education: "", skills: "", experience: "", noExperience: false };

function exit() {
  window.history.pushState(null, "", "/profile");
  window.scrollTo(0, 0);
}

export function Settings({ library }: { library: () => void }) {
  const { data, error, retry } = useRead<Catalog>("/api/letters");
  return data ? <SettingsForm initial={data.profile} library={library}/> : <>
    <Back label="К профилю" onClick={exit}/>
    {error ? <Notice error={error} retry={retry}/> : <Status>Открываем анкету…</Status>}
  </>;
}

function SettingsForm({ initial, library }: { initial: ProfileData; library: () => void }) {
  const [saved, setSaved] = useState(initial);
  const [data, setData] = useState(initial);
  const [consent, setConsent] = useState(false);
  const [notice, setNotice] = useState("");
  const [prompt, setPrompt] = useState<Confirmation>();
  const { send, busy, error, clear } = useAction();
  const changed = (Object.keys(empty) as (keyof Background)[]).some(key => data[key] !== saved[key]);
  const blank = !hasBackground(data);

  function back() {
    if (!changed) return exit();
    setPrompt({ title: "Выйти без сохранения?", detail: "Правки в анкете не сохранятся.", label: "Выйти", confirm: exit });
  }

  function save(remove = false) {
    if (busy || (!remove && (!consent || !changed || blank))) return;
    void send<ProfileData>({
      action: "profile", version: saved.version, consent: true,
      ...(remove ? empty : { education: data.education, skills: data.skills, experience: data.noExperience ? "" : data.experience, noExperience: data.noExperience }),
    }, value => {
      setSaved(value);
      setData(value);
      setConsent(false);
      setNotice(remove ? "Анкета очищена." : "Анкета сохранена.");
      window.scrollTo(0, 0);
    });
  }

  return <>
    <header className="flex items-center justify-between gap-2">
      <Back label="К профилю" onClick={back} disabled={busy}/>
      <button className={link} disabled={busy} onClick={library}><FolderOpen size={17}/>Мои письма</button>
    </header>
    <h1 className="font-bold">Для сопроводительных писем</h1>
    <p className="text-[15px] text-muted">Можно заполнить только часть анкеты. Данные подставятся в новые письма и не попадут в заявки на консультацию.</p>
    {notice && <p role="status" className="rounded-xl bg-success-soft p-3 text-sm text-success">{notice}</p>}
    {!changed && <StudentLink className={link} href="/letters">Составить письмо<ArrowRight size={17}/></StudentLink>}
    <Form submit={() => save()}>{attempted => <fieldset disabled={busy} className="min-w-0 space-y-3">
      <BackgroundFields data={data} optional attempted={attempted} patch={fields => {
        setData({ ...data, ...fields }); clear(); setNotice("");
      }}/>
      <div className="flex items-start gap-2.5 text-sm">
        <input id="letters-consent" type="checkbox" className="mt-0.5 size-5 shrink-0 accent-brand"
          checked={consent} onChange={event => setConsent(event.target.checked)} aria-labelledby="letters-consent-label" required/>
        <span id="letters-consent-label">
          <label htmlFor="letters-consent">Даю согласие на </label>
          <a href={policy.url} target="_blank" rel="noopener noreferrer" className="font-medium text-brand underline">обработку данных</a>
          <label htmlFor="letters-consent"> и хранение анкеты для составления писем.</label>
        </span>
      </div>
      <Notice error={error}/>
      <button className={primary} disabled={!changed || !consent || blank}>{busy ? <Status>Подожди…</Status> : "Сохранить анкету"}</button>
      {hasBackground(saved) && <button type="button" className="flex min-h-11 w-full items-center justify-center gap-2 text-sm font-semibold text-red-800"
        onClick={() => setPrompt({ title: "Очистить анкету?", detail: "Сведения для писем удалятся. Резюме и сохранённые письма останутся.", label: "Очистить", confirm: () => save(true) })}>
        <Trash2 size={17}/>Очистить анкету
      </button>}
    </fieldset>}</Form>
    {prompt && <Confirm prompt={prompt} close={() => setPrompt(undefined)}/>}
  </>;
}
