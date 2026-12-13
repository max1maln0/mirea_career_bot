import { RotateCw } from "lucide-react";
import styles from "./opening-screen.module.css";

export function UniversityCrest({ className, alt = "" }: { className: string; alt?: string }) {
  return <img width={256} height={275} className={className} alt={alt}
    loading="eager" decoding="sync" src={process.env.MIREA_CREST_SRC} />;
}

function UniversityPass() {
  return (
    <div className={styles.pass} aria-hidden="true">
      <span className={styles.clasp}/>
      <div className={styles.card}>
        <UniversityCrest className={styles.crest}/>
        <span className={styles.name}>РТУ МИРЭА</span>
        <span className={styles.code}/>
        <svg className={styles.sticker} viewBox="0 0 48 48" fill="none">
          <circle cx="24" cy="24" r="23" fill="#d7ff70" stroke="white" strokeWidth="2"/>
          <path d="M13 24h21m-10-10 10 10-10 10" stroke="#142443" strokeWidth="4"/>
        </svg>
      </div>
    </div>
  );
}

export function OpeningScreen({ error, retry }: { error: string; retry: () => void }) {
  return (
    <main className={styles.screen}>
      <div className={styles.content}>
        <div className={styles.holder}><UniversityPass/></div>
        <h1 className={styles.title}>Карьерный старт</h1>
        {error ? (
          <div className="mt-7 grid max-w-xs justify-items-center gap-5">
            <p role="alert" className="text-[15px] text-muted">{error}</p>
            <button className="flex min-h-12 items-center gap-2 rounded-2xl bg-brand px-6 font-semibold text-white" onClick={retry}>
              <RotateCw size={18}/>Повторить
            </button>
          </div>
        ) : (
          <div role="status" className={styles.status}>
            <svg className={styles.spinner} width="21" height="21" viewBox="0 0 32 32" fill="none"
              stroke="currentColor" strokeWidth="3" aria-hidden="true">
              <circle cx="16" cy="16" r="13" opacity=".15"/>
              <circle cx="16" cy="16" r="13" strokeDasharray="24 58" strokeLinecap="round"/>
            </svg>
            <span>Открываем кабинет…</span>
          </div>
        )}
      </div>
    </main>
  );
}
