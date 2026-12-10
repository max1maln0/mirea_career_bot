"use client";

import { CalendarCheck, House, SquarePen } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";

const itemClass = "flex min-h-14 w-full flex-col items-center justify-center gap-1 rounded-2xl text-sm";

export function BottomNav() {
  const pathname = usePathname();
  const links = [
    { href: "/", label: "Главная", Icon: House },
    { href: "/request", label: "Заявка", Icon: SquarePen },
  ];

  return (
    <nav
      aria-label="Основная навигация"
      className="pointer-events-none fixed inset-x-0 bottom-0 z-10 px-4 pb-[calc(.75rem+env(safe-area-inset-bottom))]"
    >
      <ul className="pointer-events-auto mx-auto grid max-w-[28rem] grid-cols-3 gap-1 rounded-[1.375rem] border border-line bg-surface p-1.5 shadow-[0_10px_35px_#19263b12]">
        {links.map(({ href, label, Icon }) => {
          const current = pathname === href;
          return (
            <li key={href}>
              <Link href={href} aria-current={current ? "page" : undefined}
                className={itemClass + (current ? " bg-brand-soft font-semibold text-brand-deep" : " text-muted hover:bg-canvas")}>
                <Icon className="size-5" aria-hidden="true" />
                {label}
              </Link>
            </li>
          );
        })}
        <li>
          <button type="button" disabled className={itemClass + " text-muted"}>
            <CalendarCheck className="size-5" aria-hidden="true" />
            Консультации
          </button>
        </li>
      </ul>
    </nav>
  );
}
