import { Field } from "./controls";
import type { Background, Facts } from "./model";

const limits = { education: 300, skills: 500, experience: 1200 };

export function validFact(key: keyof Facts, value: string) {
  return Array.from(value.trim()).length >= 2 && Array.from(value).length <= limits[key];
}

type BackgroundProps = {
  data: Background; attempted: boolean; patch: (fields: Partial<Background>) => void; optional?: boolean;
  show?: (key: keyof Facts) => boolean;
};

export function BackgroundFields({ data, attempted, patch, optional, show = () => true }: BackgroundProps) {
  return <>
    {show("education") && <Field label="Место учёбы" hint="РТУ МИРЭА, прикладная информатика, 2 курс" max={limits.education} rows={2}
      optional={optional} attempted={attempted} value={data.education} change={education => patch({ education })}/>}
    {show("skills") && <Field label="Навыки" hint="SQL, Excel, анализ данных" max={limits.skills} rows={2}
      optional={optional} attempted={attempted} value={data.skills} change={skills => patch({ skills })}/>}
    {show("experience") && <div>
      {!data.noExperience && <Field label="Опыт, практика или учебные проекты" hint="В учебном проекте автоматизировал сверку в Excel. Проверка заняла 10 минут вместо часа."
        max={limits.experience} rows={4} optional={optional} attempted={attempted} value={data.experience} change={experience => patch({ experience })}/>}
      <label className="flex min-h-11 items-center gap-2.5 text-[15px]">
        <input className="size-5 shrink-0 accent-brand" type="checkbox" checked={data.noExperience}
          onChange={event => patch({ noExperience: event.target.checked })}/>
        Опыта пока нет
      </label>
    </div>}
  </>;
}
