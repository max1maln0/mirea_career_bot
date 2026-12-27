import { ArrowRight, ChevronRight } from "lucide-react";
import { useState } from "react";
import { SearchField } from "@/components/search-field";
import { Switcher } from "@/components/switcher";
import { matches, type PublishedVacancy } from "../vacancies/model";
import { Field, Form, Notice, Status, primary } from "./controls";
import type { Opening } from "./model";

export type Job = Opening & { id?: string; version?: number };

type Props = {
  items?: PublishedVacancy[]; error: string; retry: () => void;
  unavailable: boolean; select: (job: Job) => void; edited: () => void;
};

export function Vacancy({ items, error, retry, unavailable, select, edited }: Props) {
  const [external, setExternal] = useState(false);
  const [query, setQuery] = useState("");
  const [job, setJob] = useState<Opening>({ title: "", company: "", description: "" });
  const found = items?.filter(item => matches(item, query));
  const field = (key: keyof Opening) => ({
    value: job[key],
    change(value: string) { edited(); setJob({ ...job, [key]: value }); },
  });
  return <>
    <Switcher labels={["Вакансии ЦК", "Своя вакансия"]} second={external} change={setExternal}/>
    {external ? <Form submit={() => select(job)}>{attempted => <>
      <Field label="Должность" hint="Стажёр-аналитик" max={140} attempted={attempted} {...field("title")}/>
      <Field label="Компания" hint="Название работодателя" optional showOptional min={1} max={140} {...field("company")}/>
      <Field label="Описание вакансии" hint="Вставь текст вакансии целиком или только задачи и требования."
        rows={6} min={3} max={6000} attempted={attempted} {...field("description")}/>
      <button className={primary}>Дальше<ArrowRight size={18}/></button>
    </>}</Form> : <>
      {unavailable && <p role="status" className="rounded-xl bg-attention-soft p-3 text-sm text-attention">
        Вакансия уже недоступна. Выбери другую или добавь свою.
      </p>}
      <Notice error={error} retry={retry}/>
      {!items && !error && <Status>Загружаем вакансии…</Status>}
      {items && items.length > 0 && <>
        {items.length > 4 && <SearchField label="Поиск вакансий" placeholder="Должность или компания" maxLength={100} value={query} onChange={setQuery}/>}
        <ul className="divide-y divide-line border border-line bg-surface px-4">
          {found?.map(item => <li key={item.id}>
            <button type="button" className="flex min-h-16 w-full items-center gap-2 py-3 text-left" onClick={() => select(item)}>
              <span className="grid min-w-0 grow gap-1 wrap-anywhere">
                <strong className="leading-snug font-semibold">{item.title}</strong>
                <span className="text-sm text-muted">{[item.company, item.city].filter(Boolean).join(" · ")}</span>
              </span>
              <ChevronRight className="shrink-0 text-brand" size={18}/>
            </button>
          </li>)}
          {!found?.length && <li className="py-4 text-sm text-muted">Ничего не найдено. Измени запрос или добавь свою вакансию.</li>}
        </ul>
      </>}
      {(items?.length === 0 || error) && <div className="space-y-3">
        {!error && <p className="text-[15px] text-muted">Пока нет открытых вакансий от Центра карьеры.</p>}
        <button className={primary} onClick={() => setExternal(true)}>Добавить свою вакансию</button>
      </div>}
    </>}
  </>;
}
