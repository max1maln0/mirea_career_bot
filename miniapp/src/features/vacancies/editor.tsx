"use client";

import { Archive, ArchiveRestore, ArrowLeft, ChevronDown, EyeOff, Pencil, Plus, RefreshCw, Send } from "lucide-react";
import { linkIssue, useEditorValidation } from "@/components/editor-validation";
import { useUnsavedChanges } from "@/components/unsaved-changes";
import { SearchField } from "@/components/search-field";
import { useEffect, useState, type FormEvent } from "react";
import { kinds, matches, modes, type Vacancy } from "./model";
import { ConflictError, resource } from "../consultations/api/client";
import { button, panel } from "../consultations/staff/styles";

const tabs = { live: "Активные", drafts: "Черновики", archive: "Архив" };
type Tab = keyof typeof tabs;
const tabOf = (item: Vacancy): Tab => item.archived ? "archive" : item.published ? "live" : "drafts";

const field = "aria-invalid:border-red-600 aria-invalid:bg-red-50 mt-1 block min-h-12 w-full min-w-0 rounded-xl border border-line bg-canvas px-3 text-base font-normal";
const fields = [
  ["title", "Название вакансии", 160, "Стажёр Python"],
  ["company", "Работодатель", 160, "Название компании"],
  ["city", "Город", 100, "Москва"],
  ["salary", "Зарплата в рублях", 80, "Например, 55 000"],
  ["url", "Ссылка для отклика", 500, "https://…"],
] as const;

export function VacancyEditor() {
  const check = useEditorValidation();
  const [items, setItems] = useState<Vacancy[]>([]);
  const [draft, setDraft] = useState<Vacancy>();
  const [initial, setInitial] = useState<Vacancy>();
  const [conflict, setConflict] = useState(false);
  const [tab, setTab] = useState<Tab>("live");
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [revision, refresh] = useState(0);
  const [notice, setNotice] = useState("");
  const dirty = !!(draft && initial && (Object.keys(initial) as (keyof Vacancy)[]).some(key => draft[key] !== initial[key]));
  const leave = useUnsavedChanges(dirty, busy);
  const current = conflict && draft ? items.find(row => row.id === draft.id && row.version !== draft.version) : undefined;
  useEffect(() => {
    let ignored = false;
    resource("/api/vacancies?staff=1").then(r => r.json()).then(rows => {
      if (!ignored) { setItems(rows); setError(""); }
    }).catch(e => { if (!ignored) setError(e.message); })
      .finally(() => { if (!ignored) setLoading(false); });
    return () => { ignored = true; };
  }, [revision]);

  function reload() {
    setLoading(true); setError(""); setNotice(""); refresh(n => n + 1);
  }
  function edit(item?: Vacancy) {
    check.reset();
    const next = item && { ...item, salary: item.salary.replace(/^((?:от |до )?[\d –]+) ₽$/, "$1") };
    setConflict(false); setInitial(next); setDraft(next);
    setError(""); setNotice(""); window.scrollTo(0, 0);
  }
  function exit(reopen = false) {
    leave(() => {
      if (current) { setTab(tabOf(current)); setQuery(""); }
      edit(reopen && current && !current.archived ? current : undefined);
      if (conflict && !current && !loading) reload();
    });
  }
  async function save(item: Vacancy) {
    if (busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      const result: Vacancy = await (await resource("/api/vacancies?staff=1", item)).json();
      setItems(prev => [result, ...prev.filter(v => v.id !== result.id)]);
      setTab(tabOf(result)); setQuery(""); edit();
      setNotice(result.archived ? "Вакансия в архиве." : result.published ? "Вакансия доступна студентам." : "Вакансия сохранена в черновиках.");
    } catch (e) {
      if (e instanceof ConflictError) {
        setItems(rows => rows.filter(row => row.id !== item.id));
        setConflict(!!draft);
        reload();
        if (!draft) setNotice("Вакансия изменилась в другом окне. Проверьте её статус перед повторным действием.");
      } else setError(e instanceof Error ? e.message : "Не удалось сохранить вакансию.");
    } finally { setBusy(false); }
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft || busy || conflict) return;
    const action = (event.nativeEvent as SubmitEvent).submitter?.getAttribute("value");
    if (action !== "draft" && action !== "publish") return;
    const publish = action === "publish";
    setError("");
    if (!check.valid(event.currentTarget, {
      title: !draft.title.trim() ? "Укажите название вакансии." : undefined,
      company: !draft.company.trim() ? "Укажите работодателя." : undefined,
      description: Array.from(draft.description.trim()).length < 3 ? "Добавьте описание от трёх символов." : undefined,
      url: publish && !draft.url.trim() ? "Для публикации добавьте ссылку для отклика." : linkIssue(draft.url),
    })) return;
    void save({ ...draft, published: publish });
  }
  if (draft) return <main className="space-y-4">
    <button className="flex min-h-11 items-center gap-2 font-semibold text-brand" disabled={busy} onClick={() => exit()}><ArrowLeft size={18}/>К вакансиям</button>
    <h1 className="text-3xl font-bold tracking-tight">{draft.version ? "Редактирование" : "Новая вакансия"}</h1>
    <form className={panel} noValidate onSubmit={submit}
      onKeyDown={event => {
        if (event.key === "Enter" && event.target instanceof HTMLInputElement) event.preventDefault();
      }}>
      <fieldset disabled={busy} className="min-w-0 space-y-4">
        <p className="text-sm text-muted">{draft.published ? "После сохранения студенты увидят изменения." :
          "Черновик видят только сотрудники. Для публикации нужна ссылка для отклика."}</p>
        {fields.map(([key,label,max,placeholder]) => <label className="block text-sm font-semibold" key={key}>{label}
          <span className="relative block">
            <input {...check.field(key)} type={key === "url" ? "url" : "text"} className={field + (key === "salary" ? " pr-10" : "")}
              maxLength={max} placeholder={placeholder} required={key === "company" || key === "title"} value={draft[key]}
              onChange={e => setDraft({ ...draft, [key]: e.target.value })}/>
            {key === "salary" && (!draft.salary.trim() || /\d\s*$/.test(draft.salary)) &&
              <span aria-hidden="true" className="pointer-events-none absolute inset-y-0 right-3.5 grid place-items-center text-base text-muted">₽</span>}
          </span>
          {check.hint(key)}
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
      </fieldset>
      {conflict ? <>
        <p role="alert" className="text-sm text-red-800">
          {current?.archived ? "Вакансию перенесли в архив." : "Вакансия изменилась в другом окне."} Ваши правки остались в форме.
          {!current && !loading && " Не удалось загрузить актуальную версию."}
        </p>
        <button type="button" className={button} disabled={loading} onClick={() => current ? exit(true) : reload()}>
          {loading ? "Обновляем…" : !current ? "Повторить обновление" : current.archived ? "Показать в архиве" : "Открыть актуальную версию"}
        </button>
      </> : <>
        {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
        {draft.published ? <button type="submit" value="publish" className={button} disabled={busy}>{busy ? "Сохраняем…" : "Сохранить изменения"}</button> :
          <div className="space-y-2">
            <button type="submit" value="draft" disabled={busy} className="min-h-12 w-full rounded-xl bg-brand-soft font-semibold text-brand">
              Сохранить черновик
            </button>
            <button type="submit" value="publish" disabled={busy} className={button + " flex items-center justify-center gap-2"}>
              <Send size={17}/>Опубликовать
            </button>
          </div>}
      </>}
    </form>
  </main>;
  const visible = items.filter(item => tabOf(item) === tab && matches(item, query));
  const empty = { live: "Нет опубликованных вакансий", drafts: "Черновиков пока нет", archive: "Архив пуст" };
  return <main className="space-y-4">
    <header className="flex items-center justify-between">
      <h1 className="text-3xl font-bold tracking-tight">Вакансии</h1>
      <button aria-label="Обновить список" disabled={busy || loading} className="grid size-11 place-items-center text-brand" onClick={reload}>
        <RefreshCw size={19}/></button>
    </header>
    <button disabled={busy || loading} className={button + " flex items-center justify-center gap-2"} onClick={() => edit({
      id: crypto.randomUUID(), version: 0, title: "", company: "", kind: "internship", mode: "office", salary: "", city: "", description: "", url: "", archived: false, published: false,
    })}><Plus size={19}/>Добавить вакансию</button>
    <div role="group" aria-label="Статус вакансии" className="grid grid-cols-3 border-b border-line">
      {(Object.keys(tabs) as Tab[]).map(key => (
        <button key={key} aria-pressed={tab === key} className="-mb-px min-h-12 border-b-[3px] border-transparent text-sm font-medium text-muted aria-pressed:border-brand aria-pressed:text-brand"
          onClick={() => { setTab(key); setNotice(""); setQuery(""); }}>{tabs[key]}</button>
      ))}
    </div>
    <SearchField label="Поиск вакансий" placeholder="Роль, компания, город" value={query}
      onChange={setQuery} />
    {error && <p role="alert" className="text-red-800">{error}</p>}
    {notice && <p role="status" className="text-success">{notice}</p>}
    {loading && <p role="status">Загрузка…</p>}
    {!loading && !error && !visible.length && <p className="rounded-2xl border border-dashed border-line p-4 text-muted">{query ? "Ничего не найдено" : empty[tab]}</p>}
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
        {!item.archived && <button className="flex min-h-11 grow items-center justify-center gap-1.5 rounded-xl bg-brand-soft px-2" disabled={busy || loading} onClick={() => edit(item)}><Pencil size={16}/>Изменить</button>}
        <button className="flex min-h-11 grow items-center justify-center gap-1.5 rounded-xl border border-line px-2" disabled={busy || loading}
          onClick={() => save({ ...item, published: false, archived: !item.archived })}>{item.archived ? <><ArchiveRestore size={16}/>Вернуть в черновики</> : <><Archive size={16}/>В архив</>}</button>
        {item.published && <button className="flex min-h-11 w-full items-center justify-center gap-2 rounded-xl border border-line"
          disabled={busy || loading} onClick={() => save({ ...item, published: false })}>
          <EyeOff size={16}/>Снять с публикации
        </button>}
        {tab === "drafts" && <button className={button + " flex items-center justify-center gap-2"} disabled={busy || loading}
          onClick={() => item.url ? save({ ...item, published: true }) : edit(item)}>
          <Send size={16}/>{item.url ? "Опубликовать" : "Добавить ссылку для публикации"}
        </button>}
      </div>
    </article>)}
  </main>;
}
