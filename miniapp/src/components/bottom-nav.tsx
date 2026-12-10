import { CalendarCheck, House, SquarePen } from "lucide-react";

export function BottomNav() {
  return (
    <nav
      aria-label="Основная навигация"
      className="pointer-events-none fixed inset-x-0 bottom-0 z-10 px-4 pb-[calc(.75rem+env(safe-area-inset-bottom))]"
    >
      <ul className="pointer-events-auto mx-auto grid max-w-[28rem] grid-cols-3 gap-1 rounded-[1.375rem] border border-line bg-surface p-1.5 shadow-[0_10px_35px_#19263b12]">
        <li>
          <a href="/" aria-current="page" className="flex min-h-14 flex-col items-center justify-center gap-1 rounded-2xl bg-brand-soft text-sm font-semibold text-brand-deep">
            <House className="size-5" aria-hidden="true" />
            Главная
          </a>
        </li>
        <li>
          <button type="button" disabled className="flex min-h-14 w-full flex-col items-center justify-center gap-1 rounded-2xl text-sm text-muted">
            <SquarePen className="size-5" aria-hidden="true" />
            Заявка
          </button>
        </li>
        <li>
          <button type="button" disabled className="flex min-h-14 w-full flex-col items-center justify-center gap-1 rounded-2xl text-sm text-muted">
            <CalendarCheck className="size-5" aria-hidden="true" />
            Консультации
          </button>
        </li>
      </ul>
    </nav>
  );
}
