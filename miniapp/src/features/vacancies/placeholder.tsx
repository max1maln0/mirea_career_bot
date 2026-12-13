import { ArrowRight } from "lucide-react";
import { CampusArt } from "@/components/campus-art";
import { StudentLink } from "@/components/student-link";

export function VacancyPlaceholder() {
  return <main className="space-y-5">
    <h1 className="font-bold">Вакансии</h1>
    <section className="grid justify-items-center border-y border-line py-8 text-center">
      <CampusArt subject="folder" className="mb-4 w-40"/>
      <h2 className="text-[22px] font-semibold">Готовим подборку</h2>
      <p className="mt-2 max-w-[19rem] text-[15px] leading-relaxed text-muted">
        Здесь появятся вакансии и стажировки для студентов РТУ МИРЭА.
      </p>
    </section>
    <h2 className="text-xl font-semibold">С чего начать поиск?</h2>
    <p className="-mt-3 text-[15px] text-muted">На консультации можно выбрать направление и разобрать резюме для первого отклика.</p>
    <StudentLink href="/consultations" className="flex min-h-12 items-center justify-center gap-3 bg-brand font-semibold text-white">
      К консультациям <ArrowRight size={18}/>
    </StudentLink>
  </main>;
}
