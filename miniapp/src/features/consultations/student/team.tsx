import Image from "next/image";

const experience = [
  ["18 000+", "Проведено интервью"],
  ["4 500+", "Подобрано сотрудников"],
  ["600+ часов", "Карьерные консультации"],
  ["450+", "Разобрано резюме"],
];

export function Team() {
  return (
    <section aria-labelledby="expert-heading" className="space-y-4">
      <h2 id="expert-heading" className="text-xl leading-tight font-semibold tracking-tight">
        Кто проводит консультации
      </h2>
      <details className="overflow-hidden rounded-[1.375rem] border border-line bg-surface">
        <summary className="flex cursor-pointer items-center gap-3 p-3">
          <Image unoptimized src="/team/galkinamu.webp" width={100} height={130} alt=""
            className="h-20 w-17 shrink-0 rounded-xl bg-brand-soft object-cover object-top"/>
          <span className="grid gap-1">
            <strong className="leading-snug">Марина Юрьевна Галкина</strong>
            <span className="text-[13px] text-muted">Директор Центра карьеры</span>
            <span className="text-sm font-semibold text-brand">Об эксперте</span>
          </span>
        </summary>
        <div className="space-y-3 border-t border-line p-4 text-sm leading-relaxed">
          <p>Марина Юрьевна 20 лет работает в сфере подбора и развития персонала. Она знает, на что работодатели обращают внимание в резюме и на собеседовании.</p>
          <p>На консультации она поможет тебе выбрать карьерное направление, описать опыт в резюме и подготовиться к интервью.</p>
          <dl className="grid grid-cols-2 gap-2 pt-1">
            {experience.map(([number, label]) => (
              <div key={label} className="flex flex-col justify-between gap-2 rounded-2xl bg-canvas p-3">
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
