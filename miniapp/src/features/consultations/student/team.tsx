import Image from "next/image";

const experience = [
  ["18 000+", "интервью"],
  ["4 500+", "подобранных сотрудников"],
  ["600+", "часов карьерных консультаций"],
  ["450+", "разборов резюме"],
];

export function Team() {
  return (
    <section aria-labelledby="expert-heading" className="space-y-4">
      <h2 id="expert-heading" className="text-xl leading-tight font-semibold tracking-tight">
        Карьерную консультацию проводит
      </h2>
      <article className="overflow-hidden rounded-3xl border border-line bg-surface">
        <div className="flex items-center gap-4 bg-brand-soft p-4">
          <Image src="/team/galkinamu.webp" width={100} height={130} alt="Марина Юрьевна Галкина"
            className="h-32 w-[32%] max-w-28 shrink-0 rounded-2xl object-cover object-top" />
          <div>
            <h3 className="text-xl leading-tight font-bold tracking-tight text-brand-deep">Марина Юрьевна Галкина</h3>
            <p className="mt-2 text-sm leading-snug text-muted">Директор Центра карьеры РТУ МИРЭА</p>
          </div>
        </div>
        <div className="space-y-3 p-4 text-sm leading-relaxed">
          <p>Марина Юрьевна — эксперт по построению и развитию карьеры с 20-летним опытом в HR.
            Занимается психодиагностикой, помогает школьникам выбрать профессию, а взрослым — определиться с карьерным направлением.</p>
          <p>Она знает из личной практики, что помогает кандидату получить перспективную работу и что может ему помешать.</p>
          <dl className="grid grid-cols-2 gap-2 pt-1">
            {experience.map(([number, label]) => (
              <div key={label} className="flex flex-col-reverse justify-end gap-1 rounded-2xl bg-canvas p-3">
                <dt className="text-[13px] leading-snug text-muted">{label}</dt>
                <dd className="text-2xl font-bold tracking-tight text-brand-deep">{number}</dd>
              </div>
            ))}
          </dl>
        </div>
      </article>
    </section>
  );
}
