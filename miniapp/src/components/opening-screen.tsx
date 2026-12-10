import Image from "next/image";
import { RotateCw } from "lucide-react";
import styles from "./opening-screen.module.css";

export function OpeningScreen({ error, retry }: { error: string; retry: () => void }) {
  return (
    <main className={styles.screen}>
      <svg className={styles.contours} viewBox="0 0 480 240" preserveAspectRatio="none" aria-hidden="true">
        {Array.from({ length: 18 }, (_, i) => (
          <path key={i} d={`M-16 ${65 + i * 10} C128 ${240 - i * 4} 265 ${105 + i * 11} 510 ${12 + i * 8}`} />
        ))}
      </svg>
      <div className={styles.content}>
        <div className={styles.seal}>
          <Image src="/mirea-crest.png" alt="Герб РТУ МИРЭА" width={128} height={138} preload />
        </div>
        <p className={styles.university}>РТУ МИРЭА</p>
        <h1>Карьерный старт</h1>
        {error ? (
          <div className="mt-7 grid max-w-xs justify-items-center gap-5">
            <p role="alert" className="text-[15px] text-blue-50">{error}</p>
            <button className="flex min-h-12 items-center gap-2 rounded-2xl bg-white px-6 font-semibold text-brand-deep" onClick={retry}>
              <RotateCw size={18}/>Повторить
            </button>
          </div>
        ) : (
          <div role="status" className={styles.status}>
            <div className={styles.track} aria-hidden="true"/>
            Открываем личный кабинет…
          </div>
        )}
      </div>
    </main>
  );
}
