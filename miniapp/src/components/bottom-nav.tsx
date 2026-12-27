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

  if (pathname === "/request" || pathname === "/letters") return null;
  return (
    <nav aria-label="Основная навигация" className="nav-shell fixed inset-x-0 bottom-0 z-10 mx-auto max-w-[30rem]">
      <ul className={"grid px-1 " + (tabs === staffTabs ? "grid-cols-4" : "grid-cols-[1fr_1.36fr_1fr_1fr]")}>
        {tabs.map(({ href, label, Icon }) => {
          const current = pathname === href || (href === "/staff" && pathname.startsWith("/staff/requests/")) || (href === "/consultations" && pathname.startsWith("/consultations/"));
          return (
            <li key={href}>
              <StudentLink href={href} aria-current={current ? (pathname === href ? "page" : "location") : undefined}
                className={"nav-item flex min-h-17 w-full flex-col items-center justify-center gap-1 text-[11px] min-[385px]:text-xs" +
                  (current ? " font-semibold text-brand" : " font-medium text-muted")}>
                <Icon size={22} strokeWidth={current ? 2.25 : 1.8} aria-hidden="true" />
                {label}
              </StudentLink>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
