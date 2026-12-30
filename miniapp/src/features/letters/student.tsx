"use client";

import { FolderOpen } from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import type { PublishedVacancy } from "../vacancies/model";
import { Back, Confirm, link, Notice, Status, type Confirmation } from "./controls";
import { Editor, type LetterVariant } from "./editor";
import { Library } from "./library";
import { availableAi, useAction, useRead, type Background, type Catalog, type Generated } from "./model";
import { Profile, type Options } from "./profile";
import { Vacancy, type Job } from "./vacancy";

type Draft = { candidate: Background; variant: number; letter: LetterVariant; previous?: LetterVariant; revision: number };

function Composer({ vacancy, library }: { vacancy: string; library: () => void }) {
  const openings = useRead<PublishedVacancy[]>("/api/vacancies?staff=0");
  const catalog = useRead<Catalog>("/api/letters");
  const ai = availableAi(catalog.data);
  const generation = useAction();
  const [direct, setDirect] = useState(!!vacancy);
  const [selected, setSelected] = useState<Job>();
  const [draft, setDraft] = useState<Draft>();
  const [reading, setReading] = useState(false);
  const [changed, setChanged] = useState(false);
  const [prompt, setPrompt] = useState<Confirmation>();
  const job = direct ? openings.data?.find(item => item.id === vacancy) : selected;
  const busy = generation.busy || reading;

  function select(item?: Job) {
    if (!item && generation.error && job?.id) openings.retry();
    generation.clear();
    setDirect(false);
    setSelected(item);
    window.scrollTo(0, 0);
  }

  function exit() {
    window.history.pushState(null, "", "/vacancies");
    window.scrollTo(0, 0);
  }

  function back() {
    if (job) select();
    else if (!changed) exit();
    else setPrompt({ title: "Выйти из анкеты?", detail: "Введённые данные не сохранятся.", label: "Выйти", confirm: exit });
  }

  function generate(candidate: Background, { style, aiId }: Options, previous?: LetterVariant) {
    if (!job || busy) return;
    const variant = draft ? (draft.variant + 1) % 4 : 0;
    const opening = job.id ? { vacancyId: job.id, vacancyVersion: job.version } : {
      title: job.title.trim(), company: job.company.trim(), description: job.description.trim(),
    };
    void generation.send<Generated>({
      action: "generate", ...opening, style, variant, consent: true,
      ...(aiId ? { cloud: true, aiId, aiContext: "matches-v1" } : { cloud: false }),
      education: candidate.education.trim(), skills: candidate.skills.trim(), experience: candidate.experience.trim(),
      noExperience: candidate.noExperience,
    }, letter => {
      setDraft({ candidate, variant, letter: { generated: letter, text: letter.text }, previous,
        revision: (draft?.revision ?? 0) + 1 });
      window.scrollTo(0, 0);
    });
  }

  function closeResult() {
    generation.clear();
    setDraft(undefined);
    window.scrollTo(0, 0);
  }

  return <>
    <div hidden={!!draft} className="space-y-4">
      <header className="flex items-center justify-between gap-2">
        <Back label={job ? "К выбору" : "К вакансиям"} disabled={busy} onClick={back}/>
        <button className={link} disabled={busy} onClick={library}><FolderOpen size={17}/>Мои письма</button>
      </header>
      {job ? <div className="space-y-1 wrap-anywhere">
        <h1 className="font-bold">{job.title}</h1>
        {job.company && <p className="text-[15px] text-muted">{job.company}</p>}
      </div> : <h1 className="font-bold">Сопроводительное письмо</h1>}
      <div hidden={!!job} className="space-y-4">
        {direct && !openings.data && !openings.error ? <Status>Открываем вакансию…</Status> :
          <Vacancy items={openings.data} error={openings.error} retry={openings.retry}
            unavailable={direct && !!openings.data && !job} select={select} edited={() => setChanged(true)}/>}
      </div>
      {job && !catalog.data && (catalog.error ? <Notice error={catalog.error} retry={catalog.retry}/> : <Status>Загружаем анкету…</Status>)}
      {catalog.data && <div hidden={!job}>
        <Profile job={job} catalog={catalog.data} generate={generate} busy={generation.busy} error={generation.error}
          edit={() => setChanged(true)} loading={setReading}/>
      </div>}
    </div>
    {draft && <Editor key={draft.revision} letter={draft.letter} back={closeResult} library={() => { closeResult(); library(); }}
      next={{ busy: generation.busy, error: generation.error, ai,
        generate: (options, current) => generate(draft.candidate, options, current),
        previous: draft.previous,
        swap: current => {
          if (!draft.previous || busy) return;
          generation.clear();
          setDraft({ ...draft, previous: current, letter: draft.previous, revision: draft.revision + 1 });
          window.scrollTo(0, 0);
        },
      }}/>}
    {prompt && <Confirm prompt={prompt} close={() => setPrompt(undefined)}/>}
  </>;
}

export default function Letters() {
  const params = useSearchParams();
  const fromProfile = params.get("library") === "1" || params.get("profile") === "1";
  const [letter] = useState(params.get("letter") || "");
  const [library, setLibrary] = useState<string | undefined>(letter || (fromProfile ? "" : undefined));
  const [started, setStarted] = useState(!letter && !fromProfile);
  function showLibrary() {
    setLibrary("");
    window.scrollTo(0, 0);
  }
  return <main className="space-y-4">
    {started && <div hidden={library !== undefined} className="space-y-4">
      <Composer vacancy={params.get("vacancy") || ""} library={showLibrary}/>
    </div>}
    {library !== undefined && <Library initial={library} fromProfile={fromProfile} back={() => {
      if (fromProfile) window.history.pushState(null, "", "/profile");
      else { setStarted(true); setLibrary(undefined); }
      window.scrollTo(0, 0);
    }} start={() => {
      window.history.replaceState(null, "", "/letters");
      setStarted(true); setLibrary(undefined); window.scrollTo(0, 0);
    }}/>}
  </main>;
}
