import { CalendarPlus, GraduationCap } from "lucide-react";
import Link from "next/link";
import { ConsultationList, ConsultationTicket } from "./consultation-cards";
import type { Consultation } from "./consultation";

type HomeScreenProps = {
  consultations: Consultation[];
};

export function HomeScreen({ consultations }: HomeScreenProps) {
  const featured = consultations.find(({ status }) => status === "needs_reply")
    ?? consultations.find(({ status }) => status === "scheduled");
  const rest = consultations.filter(({ id }) => id !== featured?.id);

  return (
    <main className="space-y-8">
      <header className="space-y-5">
        <div className="flex items-center gap-2.5 text-sm font-semibold text-brand-deep">
          <span className="grid size-9 place-items-center rounded-xl bg-brand-soft">
            <GraduationCap className="size-5" aria-hidden="true" />
          </span>
          Карьера РТУ МИРЭА
        </div>

        <div>
          <p className="mb-2 text-sm font-semibold text-brand">Привет!</p>
          <h1 className="text-[clamp(2.25rem,10vw,3.125rem)] leading-[1.03] font-bold tracking-[-0.045em] [text-wrap:balance]">
            Карьерная консультация
          </h1>
          <p className="mt-3 max-w-[35ch] leading-relaxed text-muted">
            Разбери резюме, подготовься к собеседованию или обсуди, с чего начать карьеру.
          </p>
        </div>

        <Link href="/request" className="flex min-h-14 w-full items-center justify-center gap-2 rounded-2xl bg-brand px-4 text-lg font-semibold text-white hover:bg-brand-deep">
          <CalendarPlus className="size-5" aria-hidden="true" />
          Подать заявку
        </Link>
      </header>

      {featured && (
        <section aria-labelledby="featured-heading" className="space-y-3">
          <h2 id="featured-heading" className="text-xl font-semibold tracking-tight">
            {featured.status === "needs_reply" ? "Требует внимания" : "Ближайшая встреча"}
          </h2>
          <ConsultationTicket consultation={featured} />
        </section>
      )}

      <section aria-labelledby="consultations-heading" className="space-y-3">
        <h2 id="consultations-heading" className="text-xl font-semibold tracking-tight">Мои консультации</h2>
        <ConsultationList consultations={rest} />
        <p className="text-sm text-muted">Время московское. На экране демо-заявки.</p>
      </section>
    </main>
  );
}
