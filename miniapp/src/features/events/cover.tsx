"use client";

import { useEffect, useRef, useState } from "react";
import { RefreshCw } from "lucide-react";
import { useEvents, type CareerEvent } from "./store";
import styles from "./loading.module.css";

export function EventSkeleton({ compact = false }: { compact?: boolean }) {
  return (
    <div role="status" className={"overflow-hidden rounded-[1.375rem] border border-line bg-surface " +
      (compact ? "flex items-center gap-3 p-3" : "")}>
      <span className="sr-only">Загружаем события…</span>
      <div className={styles.skeleton + (compact ? " size-19 shrink-0 rounded-xl" : " aspect-[2/1]")} />
      <div className={"grid grow gap-3 " + (compact ? "" : "p-4")}>
        <div className={styles.skeleton + " h-3 w-2/5 rounded-full"}/>
        <div className={styles.skeleton + " h-4 w-4/5 rounded-full"}/>
        {!compact && <>
          <div className={styles.skeleton + " h-3 w-3/5 rounded-full"}/>
          <div className={styles.skeleton + " mt-1 h-11 rounded-xl"}/>
        </>}
      </div>
    </div>
  );
}

export function Cover({ item }: { item: CareerEvent }) {
  const { loadCover } = useEvents();
  const [src, setSrc] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const ref = useRef<HTMLDivElement>(null);
  const { id, version, hasPhoto } = item;

  useEffect(() => {
    if (!hasPhoto || !ref.current) return;
    const controller = new AbortController();
    let url = "";
    async function download() {
      try {
        const blob = await loadCover(id, version, controller.signal, attempt > 0);
        if (controller.signal.aborted) return;
        url = URL.createObjectURL(blob);
        setSrc(url);
      } catch {
        if (!controller.signal.aborted) setState("error");
      }
    }
    // A native lazy <img> alone cannot defer the authenticated blob request.
    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return;
      observer.disconnect();
      void download();
    }, { rootMargin: "160px 0px" });
    observer.observe(ref.current);
    return () => {
      observer.disconnect();
      controller.abort();
      if (url) URL.revokeObjectURL(url);
    };
  }, [id, version, hasPhoto, attempt, loadCover]);

  if (!hasPhoto) return null;
  return <div ref={ref} className="relative grid aspect-[2/1] place-items-center overflow-hidden bg-brand-soft"
    aria-busy={state === "loading"}>
    {state === "loading" && <div aria-hidden="true" className={styles.skeleton + " absolute inset-0"}/>}
    {state === "error" ? <button type="button" className="flex min-h-12 items-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-brand"
      onClick={() => { setSrc(""); setState("loading"); setAttempt(n => n + 1); }}>
      <RefreshCw size={17}/>Загрузить афишу снова
    </button> : src && <img src={src} loading="lazy" decoding="async" alt={"Афиша · " + item.title}
      onLoad={() => setState("ready")} onError={() => setState("error")}
      className={"absolute inset-0 size-full object-contain motion-safe:transition-opacity " + (state === "ready" ? "opacity-100" : "opacity-0")}/>}
  </div>;
}
