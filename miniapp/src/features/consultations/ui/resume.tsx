"use client";

import { Download, FileText, Paperclip, X } from "lucide-react";
import { useRef, useState } from "react";
import { resource } from "../api/client";

export function ResumePicker({ file, change, error, reading }: {
  file?: File;
  error?: string;
  change: (file?: File, error?: string) => void;
  reading: (busy: boolean) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const revision = useRef(0);

  async function select(next?: File) {
    const ticket = ++revision.current;
    change();
    reading(!!next);
    if (!next) return;
    try {
      if (!next.name.toLowerCase().endsWith(".pdf") || !next.size || next.size > 5 * 1024 * 1024) {
        change(undefined, "Выбери непустой PDF размером до 5 МБ.");
        return;
      }
      const header = await next.slice(0, 5).text();
      if (ticket !== revision.current) return;
      if (header !== "%PDF-") change(undefined, "Файл не похож на PDF. Проверь формат.");
      else change(next);
    } catch {
      if (ticket === revision.current) change(undefined, "Не удалось прочитать файл. Выбери его заново.");
    } finally {
      if (ticket === revision.current) reading(false);
    }
  }

  return <div className="space-y-2">
    <div className="flex items-center justify-between gap-2">
      <span className="text-sm font-semibold">Резюме</span><span className="text-xs text-muted">Необязательно</span>
    </div>
    <input ref={input} hidden type="file" accept=".pdf,application/pdf" aria-label="Резюме в PDF"
      onChange={e => {
        const selected = e.target.files?.[0];
        e.target.value = "";
        if (selected) void select(selected);
      }}/>
    {file && <div className="flex items-center gap-2 rounded-xl bg-canvas pl-3 text-sm">
      <FileText size={18} className="shrink-0 text-brand"/>
      <span className="min-w-0 grow wrap-anywhere">{file.name}</span>
      <button type="button" className="grid size-11 shrink-0 place-items-center" aria-label="Убрать резюме" onClick={() => void select()}><X size={18}/></button>
    </div>}
    <button type="button" onClick={() => input.current?.click()} aria-invalid={!!error} aria-describedby={error ? "resume-error" : undefined}
      className="flex min-h-12 w-full items-center justify-center gap-2 rounded-xl border border-dashed border-brand/60 text-sm font-semibold text-brand-deep">
      <Paperclip size={17}/>{file ? "Заменить резюме" : "Прикрепить резюме"}
    </button>
    <p className="text-xs leading-relaxed text-muted">Один PDF до 5 МБ. Файл будет доступен сотрудникам ЦК вместе с заявкой.</p>
    {error && <div>
      <p id="resume-error" role="alert" className="text-sm text-red-800">{error}</p>
      <button type="button" className="min-h-11 text-sm font-semibold text-brand" onClick={() => void select()}>Продолжить без резюме</button>
    </div>}
  </div>;
}

export function ResumeDownload({ id }: { id: string }) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  async function download() {
    setLoading(true); setError("");
    try {
      const response = await resource("/api/resume?id=" + encodeURIComponent(id));
      const blob = await response.blob();
      if (blob.type !== "application/pdf") throw new Error();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "resume-" + id.slice(0,8) + ".pdf";
      document.body.append(a);
      a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch {
      setError("Не удалось скачать резюме. Открой приложение заново и повтори попытку.");
    } finally { setLoading(false); }
  }
  return <div className="space-y-2">
    <button type="button" onClick={download} disabled={loading}
      className="flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-brand-soft px-3 text-sm font-semibold text-brand-deep">
      <Download size={18}/>{loading ? "Загружаем…" : "Скачать резюме · PDF"}
    </button>
    {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
  </div>;
}
