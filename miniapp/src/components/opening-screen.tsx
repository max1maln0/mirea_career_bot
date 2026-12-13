import { RotateCw } from "lucide-react";
import styles from "./opening-screen.module.css";

export function UniversityCrest({ className, alt = "" }: { className: string; alt?: string }) {
  return <img width={256} height={275} className={className} alt={alt}
    loading="eager" decoding="sync" src={process.env.MIREA_CREST_SRC} />;
}

export function OpeningScreen({ error, retry }: { error: string; retry: () => void }) {
  return (
    <main className={styles.screen}>
      <div className="grid justify-items-center">
        <UniversityCrest className={styles.crest} alt="Герб РТУ МИРЭА" />
        <h1 className="mt-5 text-[clamp(24px,7vw,30px)] leading-tight font-bold tracking-tight">Карьерный старт</h1>
        <p className="mt-1 text-base font-medium text-muted">РТУ МИРЭА</p>
        {error ? (
          <div className="mt-7 grid max-w-xs justify-items-center gap-5">
            <p role="alert" className="text-[15px] text-muted">{error}</p>
            <button className="flex min-h-12 items-center gap-2 rounded-2xl bg-brand px-6 font-semibold text-white" onClick={retry}>
              <RotateCw size={18}/>Повторить
            </button>
          </div>
        ) : (
          <div role="status" className="mt-8 text-brand">
            <svg className={styles.spinner} width="32" height="32" viewBox="0 0 32 32" fill="none"
              stroke="currentColor" strokeWidth="3" aria-hidden="true">
              <circle cx="16" cy="16" r="13" opacity=".15"/>
              <circle cx="16" cy="16" r="13" strokeDasharray="24 58" strokeLinecap="round"/>
            </svg>
            <span className="sr-only motion-reduce:not-sr-only">Открываем личный кабинет…</span>
          </div>
        )}
      </div>
    </main>
  );
}
