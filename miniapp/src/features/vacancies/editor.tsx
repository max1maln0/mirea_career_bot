"use client";

import { Archive, ArchiveRestore, ArrowLeft, ChevronDown, Pencil, Plus, RefreshCw } from "lucide-react";
import { linkIssue, useEditorValidation } from "@/components/editor-validation";
import { SearchField } from "@/components/search-field";
import { useEffect, useState, type FormEvent } from "react";
import { Switcher } from "@/components/switcher";
import { resource } from "../consultations/api/client";
import { button, panel } from "../consultations/staff/styles";

const kinds = { internship: "Стажировка", job: "Работа" };
const modes = { office: "Офис", remote: "Удалённо", hybrid: "Гибрид" };
type Vacancy = {
  id: string; version: number; title: string; company: string; city: string; kind: keyof typeof kinds;
  mode: keyof typeof modes; salary: string; description: string; url: string; archived: boolean;
};
const field = "aria-invalid:border-red-600 aria-invalid:bg-red-50 mt-1 block min-h-12 w-full min-w-0 rounded-xl border border-line bg-canvas px-3 text-base font-normal";
const fields = [
  ["title", "Название вакансии", 160, "Стажёр Python"],
  ["company", "Работодатель", 160, "Название компании"],
  ["city", "Город", 100, "Москва"],
  ["salary", "Зарплата", 80, "От 55 000 ₽"],
  ["url", "Ссылка для отклика", 500, "https://…"],
] as const;

export function VacancyEditor() {
  const check = useEditorValidation();
  const [items, setItems] = useState<Vacancy[]>([]);
  const [draft, setDraft] = useState<Vacancy>();
  const [archive, setArchive] = useState(false);
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [revision, refresh] = useState(0);
  const [notice, setNotice] = useState("");
  useEffect(() => {
    let ignored = false;
    resource("/api/vacancies").then(r => r.json()).then(rows => {
      if (!ignored) { setItems(rows); setError(""); }
    }).catch(e => { if (!ignored) setError(e.message); })
      .finally(() => { if (!ignored) setLoading(false); });
    return () => { ignored = true; };
  }, [revision]);

  function edit(item?: Vacancy) {
    check.reset(); setDraft(item); setError(""); setNotice(""); window.scrollTo(0, 0);
  }
  async function save(item: Vacancy) {
    if (busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const result: Vacancy = await (await resource("/api/vacancies", item)).json();
      setItems(prev => [result, ...prev.filter(v => v.id !== result.id)]);
      setArchive(result.archived); setQuery(""); edit();
      setNotice(result.archived ? "Вакансия в архиве." : "Черновик сохранён.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Не удалось сохранить вакансию.");
    } finally { setBusy(false); }
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft) return;
    setError("");
    if (!check.valid(event.currentTarget, {
      title: !draft.title.trim() ? "Укажите название вакансии." : undefined,
      company: !draft.company.trim() ? "Укажите работодателя." : undefined,
      description: Array.from(draft.description.trim()).length < 3 ? "Добавьте описание от трёх символов." : undefined,
      url: linkIssue(draft.url),
    })) return;
    void save(draft);
  }
  if (draft) return <main className="space-y-4">
    <button className="flex min-h-11 items-center gap-2 font-semibold text-brand" disabled={busy} onClick={() => edit()}><ArrowLeft size={18}/>К вакансиям</button>
    <h1 className="text-3xl font-bold tracking-tight">{draft.version ? "Редактирование" : "Новая вакансия"}</h1>
    <form className={panel} noValidate onSubmit={submit}>
      <p className="text-sm text-muted">Черновик доступен только сотрудникам. Обязательны название, работодатель и описание.</p>
      {fields.map(([key,label,max,placeholder]) => <label className="block text-sm font-semibold" key={key}>{label}
        <input {...check.field(key)} type={key === "url" ? "url" : "text"} className={field} maxLength={max} placeholder={placeholder}
          required={key === "company" || key === "title"} value={draft[key]} onChange={e => setDraft({ ...draft, [key]: e.target.value })}/>{check.hint(key)}
      </label>)}
      <div className="grid min-[390px]:grid-cols-2 gap-3">
        {(["kind","mode"] as const).map(key => <label className="min-w-0 text-sm font-semibold" key={key}>{key === "kind" ? "Тип" : "Формат"}
          <select name={key} className={field} value={draft[key]} onChange={e => setDraft({ ...draft, [key]: e.target.value })}>
            {Object.entries(key === "kind" ? kinds : modes).map(([id,text]) => <option key={id} value={id}>{text}</option>)}
          </select>
        </label>)}
      </div>
      <label className="block text-sm font-semibold">Описание
        <textarea {...check.field("description")} className={field + " py-3"} rows={6} required minLength={3} maxLength={4000}
          placeholder="Задачи, требования и условия" value={draft.description} onChange={e => setDraft({ ...draft, description: e.target.value })}/>{check.hint("description")}
      </label>
      {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
      <button className={button} disabled={busy}>{busy ? "Сохраняем…" : "Сохранить черновик"}</button>
    </form>
  </main>;
  const visible = items.filter(v => v.archived === archive && [v.title,v.company,v.city].join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  return <main className="space-y-4">
    <header className="flex items-center justify-between">
      <h1 className="text-3xl font-bold tracking-tight">Вакансии</h1>
      <button aria-label="Обновить список" disabled={busy || loading} className="grid size-11 place-items-center text-brand" onClick={() => {
        setLoading(true); setNotice(""); refresh(n => n+1);
      }}><RefreshCw size={19}/></button>
    </header>
    <p className="text-sm text-muted">Раздел готовится к запуску. Студенты пока не видят вакансии.</p>
    <button disabled={busy || loading} className={button + " flex items-center justify-center gap-2"} onClick={() => edit({
      id: crypto.randomUUID(), version: 0, title: "", company: "", kind: "internship", mode: "office", salary: "", city: "", description: "", url: "", archived: false,
    })}><Plus size={19}/>Добавить вакансию</button>
    <Switcher labels={["Черновики", "Архив"]} second={archive} change={v => { setArchive(v); setNotice(""); setQuery(""); }}/>
    <SearchField label="Поиск вакансий" placeholder="Роль, компания, город" value={query}
      onChange={setQuery} />
    {error && <p role="alert" className="text-red-800">{error}</p>}
    {notice && <p role="status" className="text-success">{notice}</p>}
    {loading && <p role="status">Загрузка…</p>}
    {!loading && !error && !visible.length && <p className="rounded-2xl border border-dashed border-line p-4 text-muted">{query ? "Ничего не найдено" : archive ? "Архив пуст" : "Черновиков пока нет"}</p>}
    {visible.map(item => <article key={item.id} className={panel + " wrap-anywhere"}>
      <div className="space-y-1">
        <p className="text-sm text-muted">{item.company}</p>
        <h2 className="text-xl font-semibold">{item.title}</h2>
        <p className="text-sm text-muted">{[kinds[item.kind], item.city, modes[item.mode]].filter(Boolean).join(" · ")}</p>
        {item.salary && <p className="font-semibold text-brand-deep">{item.salary}</p>}
      </div>
      <details className="group"><summary className="flex min-h-11 items-center justify-between text-sm font-semibold text-brand">
        Описание <ChevronDown size={17} className="group-open:rotate-180"/>
      </summary>
        <p className="my-2 text-sm whitespace-pre-wrap">{item.description}</p>
        {item.url && <a href={item.url} target="_blank" rel="noopener noreferrer" className="text-sm text-brand underline">Ссылка для отклика</a>}
      </details>
      <div className="flex flex-wrap gap-2 text-sm font-semibold text-brand-deep">
        {!archive && <button className="flex min-h-11 grow items-center justify-center gap-1.5 rounded-xl bg-brand-soft px-2" disabled={busy || loading} onClick={() => edit(item)}><Pencil size={16}/>Изменить</button>}
        <button className="flex min-h-11 grow items-center justify-center gap-1.5 rounded-xl border border-line px-2" disabled={busy || loading}
          onClick={() => save({ ...item, archived: !archive })}>{archive ? <><ArchiveRestore size={16}/>Вернуть в черновики</> : <><Archive size={16}/>В архив</>}</button>
      </div>
    </article>)}
  </main>;
}
