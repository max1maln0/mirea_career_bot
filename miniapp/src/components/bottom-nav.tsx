"use client";

import { Archive, BriefcaseBusiness, CalendarDays, House, Inbox, MessagesSquare } from "lucide-react";
import { StudentLink } from "@/components/student-link";
import { usePathname } from "next/navigation";

const staffTabs = [
  { href: "/staff", label: "Заявки", Icon: Inbox },
  { href: "/staff/calendar", label: "Календарь", Icon: CalendarDays },
  { href: "/staff/vacancies", label: "Вакансии", Icon: BriefcaseBusiness },
  { href: "/staff/archive", label: "Архив", Icon: Archive },
];

const studentTabs = [
  { href: "/", label: "Главная", Icon: House },
  { href: "/consultations", label: "Консультации", Icon: MessagesSquare },
  { href: "/events", label: "События", Icon: CalendarDays },
  { href: "/vacancies", label: "Вакансии", Icon: BriefcaseBusiness },
];

export function BottomNav() {
  const pathname = usePathname();
  const tabs = pathname === "/staff" || pathname.startsWith("/staff/") ? staffTabs : studentTabs;

  return (
    <nav aria-label="Основная навигация"
      className="pointer-events-none fixed inset-x-0 bottom-0 z-10 px-2 min-[375px]:px-4 pb-[calc(.75rem+env(safe-area-inset-bottom))]">
      <ul className={"pointer-events-auto mx-auto grid max-w-[28rem] gap-0.5 rounded-[1.375rem] border border-line bg-surface p-1.5 shadow-[0_10px_35px_#19263b12] " + (tabs === staffTabs ? "grid-cols-4" : "grid-cols-[1fr_1.36fr_1fr_1fr]")}>
        {tabs.map(({ href, label, Icon }) => {
          const current = pathname === href || (href === "/staff" && pathname.startsWith("/staff/requests/")) || (href === "/consultations" && pathname.startsWith("/consultations/")) || (href === "/consultations" && pathname === "/request");
          return (
            <li key={href}>
              <StudentLink href={href} aria-current={current ? (pathname === href ? "page" : "location") : undefined}
                className={"flex min-h-14 w-full flex-col items-center justify-center gap-1 rounded-2xl text-[11px] min-[370px]:text-xs" +
                  (current ? " bg-brand-soft font-semibold text-brand-deep" : " text-muted hover:bg-canvas")}>
                <Icon className="size-5" aria-hidden="true" />
                {label}
              </StudentLink>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
