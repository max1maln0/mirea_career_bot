import { Check, Copy, FolderOpen, RefreshCw, Sparkles, Trash2, Zap } from "lucide-react";
import { useRef, useState } from "react";
import { consent as policy } from "@contracts/options.json";
import { Back, Confirm, Form, Generating, input, link, Notice, primary, secondary, Status, type Confirmation } from "./controls";
import { styles, useAction, type AiProvider, type Generated, type Saved } from "./model";
import { StylePicker, type Options } from "./profile";

// Keep the generated baseline and the last server revision separate from manual edits.
export type LetterVariant = { generated: Generated; text: string; saved?: Saved };

type Props = {
  letter: Saved | LetterVariant; back: () => void; library: () => void;
  next?: {
    previous?: LetterVariant;
    generate: (options: Options, current: LetterVariant) => void;
    swap: (current: LetterVariant) => void;
    busy: boolean; ai: AiProvider | null; error: string;
  };
};

export function Editor({ letter: initial, back, library, next }: Props) {
  const letter = "generated" in initial ? initial.generated : initial;
  const [saved, setSaved] = useState("generated" in initial ? initial.saved : initial);
  const [text, setText] = useState(initial.text);
  const [copied, setCopied] = useState("");
  const [prompt, setPrompt] = useState<Confirmation>();
  const [options, setOptions] = useState<Options>({ style: letter.style });
  const box = useRef<HTMLTextAreaElement>(null);
  const request = useAction();
  const busy = request.busy || next?.busy;
  const length = Array.from(text).length;
  const issue = length > 1800 ? "Сократи письмо до 1800 символов." :
    Array.from(text.trim()).length < 10 ? "Введи не меньше 10 символов." : "";
  const edited = text !== (saved ?? letter).text;
  const unchanged = !!saved && !edited;
  const previous = next?.previous;
  const previousEdited = previous && previous.text !== (previous.saved ?? previous.generated).text;

  function leave(action: () => void) {
    if (!edited && !previousEdited) { action(); return; }
    const detail = previousEdited
      ? edited ? "Правки в обоих вариантах письма не сохранятся." : "Правки в предыдущем варианте письма не сохранятся."
      : "Правки в тексте письма не сохранятся.";
    setPrompt({ title: "Выйти без сохранения?", detail, label: "Выйти", confirm: action });
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const field = box.current;
      if (!field) return;
      field.focus();
      field.select();
      field.setSelectionRange(0, text.length);
      let ok = false;
      try { ok = document.execCommand("copy"); } catch { /* Manual copy is still available. */ }
      if (!ok) {
        setCopied("Текст выделен. Выбери «Копировать» в меню устройства.");
        return;
      }
    }
    setCopied("Письмо скопировано.");
  }

  function save() {
    if (busy || issue || unchanged) return;
    void request.send<Saved>({
      action: "save", title: letter.title, company: letter.company, style: letter.style, text, consent: true,
      ...(saved && { id: saved.id, version: saved.version }),
    }, value => { setSaved(value); setText(value.text); setCopied(""); });
  }

  const current = "generated" in initial ? { ...initial, text, saved } : undefined;

  function another(ai?: AiProvider) {
    if (!next || !current || busy) return;
    const run = () => {
      request.clear();
      next.generate({ style: options.style, aiId: ai?.id }, current);
    };
    const warning = "После генерации правки в предыдущем варианте будут потеряны. Текущий текст можно вернуть.";
    if (ai) setPrompt({
      title: "Другой вариант с ИИ?",
      detail: ai.name + " (" + ai.host + ") получит только категории задач и навыков из вакансии, стиль и акцент. "
        + (previousEdited ? warning : "Текущий текст можно вернуть."),
      label: "Разрешить один запрос", confirm: run, positive: true,
    });
    else if (previousEdited) setPrompt({
      title: "Заменить предыдущий вариант?", detail: warning, label: "Составить заново", confirm: run,
    });
    else run();
  }

  return <>
    <header className="flex items-center justify-between gap-2">
      <Back disabled={busy} label={next ? "К анкете" : "Мои письма"} onClick={() => leave(back)}/>
      {next && <button className={link} disabled={busy} onClick={() => leave(library)}><FolderOpen size={17}/>Мои письма</button>}
    </header>
    <div className="space-y-1 wrap-anywhere">
      <h1 className="font-bold">{letter.title}</h1>
      <p className="text-sm text-muted">{[letter.company, styles[letter.style] + " стиль",
        "updated" in letter && letter.updated].filter(Boolean).join(" · ")}</p>
      {"source" in letter && letter.source === "cloud" && letter.ai &&
        <p className="text-sm text-muted wrap-anywhere">{letter.ai.name} ({letter.ai.host})</p>}
    </div>
    {next?.previous && current && <button className={link} disabled={busy} onClick={() => next.swap(current)}>
      <RefreshCw size={16}/>Вернуть предыдущий вариант
    </button>}
    <Form submit={save}>{() => <fieldset disabled={busy} className="min-w-0 space-y-3">
      <div>
        <label className="mb-1.5 block text-[15px] font-semibold" htmlFor="letter-text">Текст письма</label>
        <textarea id="letter-text" ref={box} value={text} rows={12} aria-invalid={!!issue} aria-describedby="letter-size"
          className={input + " field-sizing-content min-h-56 max-h-[44rem] resize-y leading-relaxed"}
          onChange={event => { setText(event.target.value); setCopied(""); request.clear(); }}/>
        <div id="letter-size" className="mt-1 flex justify-end gap-2 text-xs text-muted">
          {issue && <span role="alert" className="mr-auto text-sm text-red-800">{issue}</span>}
          <span className="shrink-0 tabular-nums">{length} / 1800</span>
        </div>
      </div>
      {!saved && <p className="text-sm leading-snug text-muted">Перед отправкой проверь факты и добавь подпись. Если в вакансии просят портфолио, приложи ссылку.</p>}
      <button type="button" className={primary} onClick={copy} disabled={!text.trim()}><Copy size={18}/>Скопировать</button>
      {copied && <p role="status" className="text-center text-sm text-success">{copied}</p>}
      <button className={secondary} disabled={unchanged || !!issue}>
        {request.busy ? <Status>Подожди…</Status> : unchanged ? <><Check size={18}/>Сохранено</> : saved ? "Сохранить изменения" : "Сохранить"}
      </button>
      <Notice error={request.error}/>
      {!saved && <p className="text-[13px] leading-snug text-muted">Нажимая «Сохранить», ты соглашаешься на <a href={policy.url} target="_blank" rel="noopener noreferrer"
        className="text-brand underline">обработку данных</a>. Текст, должность, компания и стиль хранятся в зашифрованном виде до удаления. Лимит — 20 писем.</p>}
    </fieldset>}</Form>
    {next ? <fieldset disabled={busy} className="min-w-0 space-y-3 border-t border-line pt-4">
      <h2 className="font-semibold">Другой вариант</h2>
      <StylePicker ai={null} options={options} change={setOptions}/>
      <Notice error={next.error && next.error + " Текущий текст остался в редакторе."}/>
      {next.busy ? <div className="text-brand"><Generating/></div> : <>
        {next.ai && <button className={secondary} onClick={() => another(next.ai ?? undefined)}>
          <Sparkles size={17}/>{next.error ? "Повторить с ИИ" : "Составить с ИИ"}
        </button>}
        <button className={secondary} onClick={() => another()}>
          <Zap size={17}/>{next.ai ? "Сразу без ИИ" : "Составить заново"}
        </button>
      </>}
    </fieldset> : saved && <button disabled={busy} className="inline-flex min-h-11 items-center gap-1.5 text-sm font-semibold text-red-800" onClick={() => setPrompt({
      title: "Удалить письмо?", detail: "Письмо для вакансии «" + saved.title + "» исчезнет из бота и личного кабинета.",
      label: "Удалить", confirm: () => void request.send({ action: "delete", id: saved.id, version: saved.version }, library),
    })}><Trash2 size={17}/>Удалить письмо</button>}
    {prompt && <Confirm prompt={prompt} close={() => setPrompt(undefined)}/>}
  </>;
}
