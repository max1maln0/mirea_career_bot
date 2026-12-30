"use client";

import { createContext, useCallback, useContext, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { Confirm } from "./confirm";

type Action = () => void;
type Guard = { register: (busy: boolean) => Action; leave: (proceed: Action) => void };

const Navigation = createContext<Guard | null>(null);

export function UnsavedChangesProvider({ children }: { children: ReactNode }) {
  const editors = useRef(new Set<{ busy: boolean }>());
  const [pending, setPending] = useState<Action | null>(null);

  const register = useCallback((busy: boolean) => {
    const editor = { busy };
    const active = editors.current;
    active.add(editor);
    return () => {
      active.delete(editor);
      setPending(null);
    };
  }, []);

  const leave = useCallback((proceed: Action) => {
    const active = editors.current;
    if (!active.size) proceed();
    else if (![...active].some(editor => editor.busy)) setPending(() => proceed);
  }, []);

  return <Navigation.Provider value={{ register, leave }}>
    {children}
    {pending && <Confirm close={() => setPending(null)} prompt={{
      title: "Выйти без сохранения?", detail: "Несохранённые изменения будут потеряны.",
      label: "Выйти", confirm: pending,
    }}/>}
  </Navigation.Provider>;
}

export function useGuardedNavigation() {
  return useContext(Navigation)!.leave;
}

export function useUnsavedChanges(dirty: boolean, busy = false) {
  const { register, leave } = useContext(Navigation)!;
  useLayoutEffect(() => {
    if (!dirty && !busy) return;
    const unregister = register(busy);
    function warn(event: BeforeUnloadEvent) {
      event.preventDefault();
      event.returnValue = true;
    }
    window.addEventListener("beforeunload", warn);
    return () => {
      window.removeEventListener("beforeunload", warn);
      unregister();
    };
  }, [dirty, busy, register]);
  return leave;
}
