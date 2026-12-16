import { ChevronDown } from "lucide-react";

const experience = [
  ["18 000+", "Проведено интервью"],
  ["4 500+", "Подобрано сотрудников"],
  ["600+ часов", "Карьерные консультации"],
  ["450+", "Разобрано резюме"],
];

export function Team() {
  return (
    <section aria-label="Карьерный консультант">
      <details className="group">
        <summary className="flex cursor-pointer items-center gap-3.5">
          <img loading="lazy" decoding="async" src="/team/galkinamu.webp?v=2" width={288} height={352} alt=""
            className="h-[88px] w-[72px] shrink-0 rounded-xl bg-brand-soft object-cover object-top"/>
          <span className="grid grow gap-1">
            <span className="text-[13px] font-medium text-brand">Консультацию проводит</span>
            <strong className="text-[17px] leading-tight font-semibold">Марина Юрьевна Галкина</strong>
            <span className="text-[13px] text-muted">Директор Центра карьеры</span>
          </span>
          <ChevronDown size={18} className="shrink-0 text-muted group-open:rotate-180"/>
        </summary>
        <div className="mt-4 space-y-3 border-t border-line py-4 text-sm leading-relaxed">
          <p>Марина Юрьевна 20 лет работает в сфере подбора и развития персонала. Она знает, на что работодатели обращают внимание в резюме и на собеседовании.</p>
          <p>На консультации она поможет тебе выбрать карьерное направление, описать опыт в резюме и подготовиться к интервью.</p>
          <dl className="grid grid-cols-2 gap-2 pt-1">
            {experience.map(([number, label]) => (
              <div key={label} className="flex flex-col-reverse justify-end gap-1 border-t border-line py-2">
                <dt className="text-[13px] leading-snug text-muted">{label}</dt>
                <dd className="text-[clamp(1.125rem,5.6vw,1.5rem)] leading-tight font-bold tracking-tight text-brand-deep">{number}</dd>
              </div>
            ))}
          </dl>
        </div>
      </details>
    </section>
  );
}
