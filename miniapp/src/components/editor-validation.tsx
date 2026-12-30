"use client";

import { useId, useState } from "react";

type Issues = Record<string, string | undefined>;

export function useEditorValidation() {
  const prefix = useId();
  const [issues, setIssues] = useState<Issues>({});

  function valid(form: HTMLFormElement, next: Issues) {
    setIssues(next);
    const first = Array.from(form.elements).find(el =>
      el instanceof HTMLElement && next[el.getAttribute("name") ?? ""]);
    if (!(first instanceof HTMLElement)) return true;
    first.focus({ preventScroll: true });
    first.scrollIntoView({ block: "center" });
    return false;
  }

  function field(name: string, related?: string) {
    return {
      name, "aria-invalid": !!issues[name],
      "aria-describedby": issues[name] ? prefix + name : undefined,
      onInput: () => {
        if (issues[name] || (related && issues[related])) {
          setIssues(old => ({ ...old, [name]: undefined, ...(related && { [related]: undefined }) }));
        }
      },
    };
  }

  function hint(name: string) {
    return issues[name] && <span id={prefix + name} role="alert" className="mt-1 block text-sm font-normal text-red-800">
      {issues[name]}
    </span>;
  }

  return { valid, field, hint, reset: () => setIssues({}) };
}

export function linkIssue(value: string) {
  const text = value.trim();
  if (!text) return;
  const message = "Укажите полную ссылку, например https://example.org/";
  if (!/^https:\/\/[^/?#]+/i.test(text) || /[\\\s]/.test(text)) return message;
  try {
    const url = new URL(text);
    if (url.username || url.password || !(url.hostname.includes(".") || url.hostname.startsWith("["))) return message;
  } catch { return message; }
}
