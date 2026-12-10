import Image from "next/image";
import { Mail, MapPin, Phone } from "lucide-react";
import { office } from "@contracts/options.json";

// Photos, positions and public contacts: https://career.mirea.ru/about/
const team = [
  {
    name: "Галкина Марина Юрьевна", role: "Директор Центра карьеры",
    photo: "/team/galkinamu.webp", email: "galkina@mirea.ru",
    phone: "+7 (499) 600-80-80", extension: "20718",
  },
  {
    name: "Дудочкина Анастасия Сергеевна", role: "Заместитель директора Центра карьеры",
    photo: "/team/dudochkinaas.webp", email: "dudochkina@mirea.ru",
    phone: "+7 (499) 215-65-65", extension: "21149",
  },
];

export function Team() {
  return (
    <section aria-labelledby="team-heading" className="space-y-3">
      <h2 id="team-heading" className="text-xl font-semibold tracking-tight">Наши сотрудники</h2>
      {team.map((person) => (
        <article key={person.email} className="rounded-3xl border border-line bg-surface p-4">
          <div className="flex items-center gap-4">
            <Image src={person.photo} width={88} height={112} alt="" unoptimized
              className="h-28 w-22 shrink-0 rounded-2xl bg-brand-soft object-cover object-top" />
            <div>
              <h3 className="text-lg leading-tight font-semibold">{person.name}</h3>
              <p className="mt-1.5 text-sm leading-snug text-muted">{person.role}</p>
            </div>
          </div>
          <div className="mt-3 border-t border-line pt-2 text-sm font-medium text-brand-deep">
            <a href={"mailto:" + person.email} className="flex min-h-10 items-center gap-2.5 wrap-anywhere">
              <Mail size={16} aria-hidden="true" />{person.email}
            </a>
            <a href={"tel:" + person.phone.replace(/[^+0-9]/g, "")} className="flex min-h-10 items-center gap-2.5">
              <Phone size={16} className="shrink-0" aria-hidden="true" />
              <span>{person.phone} <span className="text-muted">доб. {person.extension}</span></span>
            </a>
          </div>
        </article>
      ))}
      <p className="flex items-center gap-2 text-sm text-muted">
        <MapPin size={16} className="shrink-0" aria-hidden="true" />{office}
      </p>
    </section>
  );
}
