import { ChevronRight, RefreshCw } from "lucide-react";
import { useState } from "react";
import { Back, link, Notice, primary, Status } from "./controls";
import { Editor } from "./editor";
import { useRead, type Catalog, type Saved } from "./model";

function OpenLetter({ id, back }: { id: string; back: () => void }) {
  const { data, error, retry } = useRead<Saved>("/api/letters", "open", id);
  return data ? <Editor letter={data} back={back} library={back}/> : <>
    <Back label="Мои письма" onClick={back}/>
    {error ? <Notice error={error} retry={retry}/> : <Status>Открываем письмо…</Status>}
  </>;
}

function List({ back, open, fromProfile, start }: { start: () => void; back: () => void; open: (id: string) => void; fromProfile: boolean }) {
  const { data, error, retry } = useRead<Catalog>("/api/letters");
  return <>
    <header className="flex items-center justify-between gap-2">
      <Back label={fromProfile ? "К профилю" : "К составлению"} onClick={back}/>
      <button className={link + " w-11 justify-center"} disabled={!data && !error} aria-label="Обновить письма" onClick={retry}><RefreshCw size={18}/></button>
    </header>
    <h1 className="font-bold">Мои письма</h1>
    <Notice error={error} retry={retry}/>
    {!data && !error && <Status>Загружаем письма…</Status>}
    {data && (data.letters.length ? <>
      <p className="text-sm text-muted">Сохранено {data.letters.length} из 20. Эти письма доступны и в боте.</p>
      <ul className="divide-y divide-line border border-line bg-surface px-4">
        {data.letters.map(item => <li key={item.id}>
          <button type="button" className="flex min-h-16 w-full items-center gap-2 py-3 text-left" onClick={() => open(item.id)}>
            <span className="grid min-w-0 grow gap-1 wrap-anywhere">
              <strong className="leading-snug font-semibold">{item.title}</strong>
              <span className="text-sm text-muted">{[item.company, item.updated].filter(Boolean).join(" · ")}</span>
            </span>
            <ChevronRight className="shrink-0 text-brand" size={18}/>
          </button>
        </li>)}
      </ul>
    </> : <>
      <p className="text-[15px] text-muted">Здесь появятся письма, которые ты сохранишь в боте или в личном кабинете.</p>
      {!fromProfile && <button className={primary} onClick={back}>К составлению письма</button>}
    </>)}
    {fromProfile && <button className={primary} onClick={start}>Составить письмо</button>}
  </>;
}

export function Library({ initial, fromProfile, back, start }: { start: () => void; initial: string; fromProfile: boolean; back: () => void }) {
  const [id, setId] = useState(initial);
  function open(id: string) {
    if (initial && window.location.search) window.history.replaceState(null, "", "/letters");
    setId(id);
    window.scrollTo(0, 0);
  }
  return id ? <OpenLetter id={id} back={() => open("")}/> : <List start={start} back={back} open={open} fromProfile={fromProfile}/>;
}
