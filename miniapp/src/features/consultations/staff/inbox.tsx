"use client";

import { ChevronRight } from "lucide-react";
import { SearchField } from "@/components/search-field";
import { useParams, usePathname, useRouter } from "next/navigation";
import { VacancyEditor } from "@/features/vacancies/editor";
import { StaffCalendar } from "@/features/events/editor";
import { Archive } from "./archive";
import { useEffect, useRef, useState } from "react";
import { moscowNow, intervalLabel } from "../model/availability";
import { isPastMeeting, type Consultation, type StaffSummary } from "../model/consultation";
import { useStaffConsultations } from "../model/provider";

import { StaffDetail } from "./detail";
import { button, panel } from "./styles";

const groups = ["В работу", "Ждём ответ", "Встречи", "Отмены"];

function group(item: StaffSummary) {
  if (isPastMeeting(item)) return 4;
  if (item.status === "cancelled") return 3;
  if (item.proposal) return 1;
  if (item.rescheduleOptions) return 0;
  return item.meeting ? 2 : 0;
}

export function StaffScreen() {
  const path = usePathname();
  if (path === "/staff/vacancies") return <VacancyEditor />;
  if (path === "/staff/calendar") return <StaffCalendar />;
  return <Inbox key={path} archive={path === "/staff/archive"} />;
}

function Inbox({ archive }: { archive: boolean }) {
  const { consultations, demo, openStaffRequest } = useStaffConsultations();
  const router = useRouter();
  const { id } = useParams<{ id?: string }>();
  const started = useRef(false);
  const now = moscowNow();
  const [filter, setFilter] = useState(0);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<Consultation>();
  const [opening, setOpening] = useState("");
  const current = consultations.find((item) => item.id === selected?.id);
  const active = consultations.filter((item) => !item.outcome);
  const pending = active.filter(isPastMeeting).length;
  const items = active.filter((item) => group(item) === filter &&
    [item.fullName, item.group, item.topic].join(" ").toLowerCase().includes(search.trim().toLowerCase()));

  function close() {
    if (id) {
      router.replace("/staff");
      return;
    }
    setSelected(undefined);
    window.scrollTo(0, 0);
  }

  async function open(id: string) {
    setOpening(id);
    const data = await openStaffRequest(id);
    setOpening("");
    if (data) {
      setSelected(data);
      window.scrollTo(0, 0);
    }
  }

  useEffect(() => {
    if (id && !started.current && consultations.some(item => item.id === id)) {
      started.current = true;
      void open(id);
    }
  }, [id, consultations]);

  if (id && !selected) {
    const found = consultations.some(item => item.id === id);
    return <main className={panel}>
      <p role="status">{!found ? "Заявка недоступна." : opening || !started.current ? "Открываем заявку…" : "Не удалось открыть заявку."}</p>
      {found && !opening && started.current && <button className={button} onClick={() => void open(id)}>Повторить</button>}
      <button className="min-h-11 w-full" onClick={close}>К заявкам</button>
    </main>;
  }
  if (selected && current) {
    if (current.version > selected.version) return (
      <main className={panel}>
        <p role="status">Данные заявки изменились. Проверьте новую версию перед ответом.</p>
        <button className={button} disabled={!!opening} onClick={() => void open(selected.id)}>Обновить заявку</button>
        <button className="min-h-11 w-full" onClick={close}>К заявкам</button>
      </main>
    );
    if (!archive) return <StaffDetail key={selected.id + selected.version} item={selected} close={close} />;
  }
  if (archive) return (
    <>
      <div hidden={!!selected}><Archive open={open} opening={opening} /></div>
      {selected && <StaffDetail item={selected} close={close} archive />}
    </>
  );
  return (
    <main className="space-y-5">
      <header>
        <p className="mb-1 text-sm font-semibold text-brand">Кабинет консультанта{demo && " · Тест"}</p>
        <h1 className="text-4xl font-bold tracking-tight">Заявки студентов</h1>
      </header>
      <div className="grid grid-cols-2 gap-2">
        {[...groups, ...(pending || filter === 4 ? ["Указать итог"] : [])].map((label, index) => (
          <button key={label} aria-pressed={index === filter} onClick={() => setFilter(index)}
            className={"flex min-h-12 items-center justify-between rounded-2xl px-3 text-sm font-semibold " +
              (index === 4 ? "col-span-2 " : "") + (index === filter ? "bg-brand text-white" : "border border-line bg-surface text-muted")}>
            {label}<span>{active.filter((item) => group(item) === index).length}</span>
          </button>
        ))}
      </div>
      <SearchField label="Поиск заявок" placeholder="ФИО, группа или тема" value={search}
        onChange={setSearch} />
      {!items.length ? (
        <p className="rounded-xl border border-dashed border-line p-5 text-muted">{search ? "Ничего не найдено" : "Здесь пока нет заявок"}</p>
      ) : (
        <ul className="space-y-3">
          {items.map((item) => {
            const next = item.proposal ?? item.rescheduleOptions?.[0] ?? item.meeting ?? item.intervals[0];
            return (
              <li key={item.id}>
                <button disabled={!!opening} aria-busy={opening === item.id} onClick={() => void open(item.id)}
                  className="flex w-full items-center gap-2 rounded-2xl border border-line bg-surface p-4 text-left hover:border-brand">
                  <span className="min-w-0 grow space-y-1 wrap-anywhere">
                    <span className="block text-sm text-muted">{item.fullName} · {item.group}</span>
                    <strong className="block">{item.topic}</strong>
                    {item.meeting?.format === "online" && !item.hasMeetingLink &&
                      item.meeting.date + item.meeting.to > now.date + now.time && (
                        <span className="block text-sm font-semibold text-attention">Нужна ссылка на встречу</span>
                      )}
                    {item.rescheduleOptions && <span className="block text-sm font-semibold text-attention">Запрошен перенос</span>}
                    <span className="block text-sm text-brand">{intervalLabel(next)}</span>
                  </span>
                  <ChevronRight size={18} className="shrink-0 text-muted" />
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </main>
  );
}
