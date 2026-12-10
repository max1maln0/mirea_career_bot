import { BriefcaseBusiness } from "lucide-react";
import { StudentLink } from "@/components/student-link";

export function VacancyPlaceholder() {
  return <main className="space-y-4">
    <h1 className="text-3xl font-bold tracking-tight">Вакансии</h1>
    <section className="space-y-4 rounded-3xl border border-line bg-surface px-5 py-8 text-center">
      <span className="mx-auto grid size-14 place-items-center rounded-2xl bg-brand-soft text-brand"><BriefcaseBusiness size={28}/></span>
      <h2 className="text-xl font-semibold tracking-tight">Готовим раздел</h2>
      <p className="text-sm leading-relaxed text-muted">Здесь появятся вакансии и стажировки для студентов РТУ МИРЭА. Пока можно обсудить поиск работы и резюме с консультантом.</p>
      <StudentLink href="/consultations" className="flex min-h-12 items-center justify-center rounded-2xl bg-brand font-semibold text-white">К консультациям</StudentLink>
    </section>
  </main>;
}
