import { RotateCw } from "lucide-react";
import { PassClasp, PassClip } from "./pass-clasp";
import styles from "./opening-screen.module.css";

export function UniversityCrest({ className, alt = "" }: { className: string; alt?: string }) {
  return <img width={256} height={275} className={className} alt={alt}
    loading="eager" decoding="sync" src={process.env.MIREA_CREST_SRC} />;
}

// Match the banner badge width and the 4:5 proportions of the opening card.
const passViewBox = "57 78 111 138.75";

function Lanyard() {
  return (
    <svg className={styles.hardware} viewBox={passViewBox} aria-hidden="true">
      <defs>
        <linearGradient id="strap-back" gradientUnits="userSpaceOnUse" x1="0" y1="-60" x2="0" y2="0">
          <stop stopColor="#b4e554"/>
          <stop offset=".55" stopColor="#a9d94c"/>
          <stop offset="1" stopColor="#72952a"/>
        </linearGradient>
        <linearGradient id="strap-front">
          <stop stopColor="#a0cf43"/>
          <stop offset=".12" stopColor="#ccf866"/>
          <stop offset=".72" stopColor="#dfff83"/>
          <stop offset=".94" stopColor="#d1fb62"/>
          <stop offset="1" stopColor="#a5d248"/>
        </linearGradient>
      </defs>
      <g transform="translate(104 50) rotate(-22)">
        <path d="M0 0v-1500h17V0Z" fill="url(#strap-back)"/>
        <path d="M.6 0v-1500" stroke="#dfff8c" strokeWidth="1.2"/>
        <path d="M2 0v-1500M15 0v-1500" stroke="#638c27" strokeOpacity=".6" strokeDasharray="2 2"/>
      </g>
      <g transform="translate(104 50) rotate(9)">
        <path d="M0 0v-1500h17V0Z" fill="url(#strap-front)"/>
        <path d="M2 0v-1500M15 0v-1500" stroke="#739331" strokeOpacity=".7" strokeWidth=".9" strokeDasharray="2 2"/>
      </g>
      <PassClasp/>
    </svg>
  );
}

function UniversityPass() {
  return (
    <div className={styles.pass} aria-hidden="true">
      <div className={styles.card}>
        <UniversityCrest className={styles.crest}/>
        <span className={styles.name}>РТУ МИРЭА</span>
        <span className={styles.code}/>
        <svg className={styles.sticker} viewBox="0 0 48 48" fill="none">
          <circle cx="24" cy="24" r="23" fill="#d7ff70" stroke="white" strokeWidth="2"/>
          <path d="M13 24h21m-10-10 10 10-10 10" stroke="#142443" strokeWidth="4"/>
        </svg>
      </div>
      <svg className={styles.hardware} viewBox={passViewBox}><PassClip/></svg>
    </div>
  );
}

export function OpeningScreen({ error, retry }: { error: string; retry: () => void }) {
  return (
    <main className={styles.screen}>
      <div className={styles.content}>
        <div className={styles.holder}><Lanyard/><UniversityPass/></div>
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
