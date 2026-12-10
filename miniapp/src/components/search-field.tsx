"use client";

import { Search, X } from "lucide-react";
import { useRef } from "react";

type Props = {
  label: string;
  placeholder: string;
  value: string;
  onChange: (value: string) => void;
  disabled?: boolean;
  maxLength?: number;
};

export function SearchField({ label, placeholder, value, onChange, disabled, maxLength }: Props) {
  const input = useRef<HTMLInputElement>(null);
  return (
    <div className="search-field flex items-center rounded-2xl border border-line bg-surface pl-3.5 text-muted transition-colors focus-within:border-brand focus-within:text-brand focus-within:ring-3 focus-within:ring-brand/10">
      <label className="flex min-w-0 grow cursor-text items-center gap-2.5">
        <Search size={19} className="shrink-0" aria-hidden="true" />
        <input ref={input} type="search" aria-label={label} placeholder={placeholder} value={value}
          disabled={disabled} maxLength={maxLength} onChange={event => onChange(event.target.value)}
          className="min-h-12 min-w-0 flex-1 bg-transparent pr-2 text-base text-ink placeholder:text-muted/80" />
      </label>
      {value && (
        <button type="button" aria-label="Очистить поиск" disabled={disabled} className="grid size-11 shrink-0 place-items-center rounded-xl text-muted hover:text-brand-deep focus-visible:-outline-offset-4"
          onClick={() => { onChange(""); input.current?.focus(); }}>
          <X size={18} aria-hidden="true" />
        </button>
      )}
    </div>
  );
}
