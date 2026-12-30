"use client";

import { CalendarClock, ChevronRight, Clock3, Inbox as InboxIcon, MessageCircleMore, CircleX } from "lucide-react";
import { SearchField } from "@/components/search-field";
import { usePathname, useRouter } from "next/navigation";
import { VacancyEditor } from "@/features/vacancies/editor";
import { StaffCalendar } from "@/features/events/editor";
import { Archive } from "./archive";
import { useEffect, useRef, useState } from "react";
import { reservations, staffWindows, moscowNow, intervalLabel } from "../model/availability";
import { isPastMeeting, type Consultation, type StaffSummary } from "../model/consultation";
import { useStaffConsultations } from "../model/provider";

import { StaffDetail } from "./detail";
import { button, panel } from "./styles";

const groups = ["В работу", "Ждём ответ", "Встречи", "Отмены"];
const icons = [InboxIcon, MessageCircleMore, CalendarClock, CircleX, Clock3];

function group(item: StaffSummary, now: ReturnType<typeof moscowNow>) {
  if (isPastMeeting(item, now)) return 4;
  if (item.status === "cancelled") return 3;
  if (item.proposal || item.needsNewDates) return 1;
  if (item.rescheduleOptions) return 0;
  return item.meeting ? 2 : 0;
}

export function StaffScreen() {
  const path = usePathname();
  if (path === "/staff/vacancies") return <VacancyEditor />;
  if (path === "/staff/calendar") return <StaffCalendar />;
  // Bottom navigation changes the pathname without refreshing Next's route params.
  const id = /^\/staff\/requests\/([^/]+)$/.exec(path)?.[1];
  return <Inbox key={path} archive={path === "/staff/archive"} id={id} />;
}

function Inbox({ archive, id }: { archive: boolean; id?: string }) {
  const { consultations, openStaffRequest, closures, inboxRevision } = useStaffConsultations();
  const router = useRouter();
  const listPosition = useRef(0);
  const now = moscowNow();
  const [filter, setFilter] = useState(0);
  const [search, setSearch] = useState("");
  const [limit, setLimit] = useState(30);
  const [selected, setSelected] = useState<Consultation>();
  const [opening, setOpening] = useState(id ?? "");
  const openedAt = useRef("");
  const pending = useRef<AbortController | null>(null);
  const [outdated, setOutdated] = useState(false);
  const current = selected && consultations.find((item) => item.id === selected.id);

  function close() {
    pending.current?.abort();
    setOpening("");
    setOutdated(false);
    if (id) {
      router.replace("/staff");
      return;
    }
    setSelected(undefined);
    requestAnimationFrame(() => window.scrollTo(0, listPosition.current));
  }

  async function open(id: string) {
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    setOpening(id);
    try {
      const data = await openStaffRequest(id, controller.signal);
      if (!data || controller.signal.aborted) return;
      if (!selected) listPosition.current = window.scrollY;
      openedAt.current = inboxRevision;
      setOutdated(false);
      setSelected(data);
      window.scrollTo(0, 0);
    } finally {
      if (pending.current === controller) {
        pending.current = null;
        if (!controller.signal.aborted) setOpening("");
      }
    }
  }

  useEffect(() => {
    if (id) void open(id);
    return () => pending.current?.abort();
  }, [id]);

  // Completed requests disappear from the live inbox. Recheck their own
  // version on a revision change, without clearing edits for unrelated updates.
  useEffect(() => {
    if (!selected || current || opening || outdated || openedAt.current === inboxRevision) return;
    const controller = new AbortController();
    void openStaffRequest(selected.id, controller.signal).then(latest => {
      if (controller.signal.aborted || !latest) return;
      openedAt.current = inboxRevision;
      if (latest.version !== selected.version) setOutdated(true);
    });
    return () => controller.abort();
  }, [selected, current, opening, outdated, inboxRevision]);

  if (id && !selected) {
    return <main className={panel}>
      <p role="status">{opening ? "Открываем заявку…" : "Не удалось открыть заявку."}</p>
      {!opening && <button className={button} onClick={() => void open(id)}>Повторить</button>}
      <button className="min-h-11 w-full" onClick={close}>К заявкам</button>
    </main>;
  }
  const changed = selected && (outdated || (current && (current.version > selected.version ||
    (current.version === selected.version && selected.proposal && !current.proposal))));
  const detail = selected && (changed ? (
    <main className={panel}>
      <p role="status">Данные заявки изменились. Проверьте новую версию перед ответом.</p>
      <button className={button} disabled={!!opening} onClick={() => void open(selected.id)}>Обновить заявку</button>
      <button className="min-h-11 w-full" onClick={close}>{archive ? "К архиву" : "К заявкам"}</button>
    </main>
  ) : (
    <StaffDetail key={selected.id + ":" + selected.version} item={selected} close={close} archive={archive} />
  ));
  if (archive) return (
    <>
      <div hidden={!!selected}><Archive open={open} opening={opening} /></div>
      {detail}
    </>
  );
  if (detail) return detail;
  const taken = reservations(consultations, now);
  const counts = [0, 0, 0, 0, 0];
  const query = search.trim().toLowerCase();
  const items = consultations.filter(item => {
    if (item.outcome) return false;
    const index = group(item, now);
    if (query && ![item.fullName, item.group, item.topic].join(" ").toLowerCase().includes(query)) return false;
    counts[index]++;
    return index === filter;
  });
  if (filter === 1 || filter === 2 || filter === 4) {
    const time = (item: StaffSummary) => {
      const slot = item.proposal ?? item.meeting;
      return slot ? slot.date + slot.from : "";
    };
    items.sort((a, b) => time(a).localeCompare(time(b)));
  }
  return (
    <main className="space-y-4">
      <header className="pt-1">
        <p className="mb-1.5 text-[13px] font-medium text-brand">Кабинет консультанта</p>
        <h1 className="text-3xl font-bold">Заявки студентов</h1>
      </header>
      <div className="grid grid-cols-2 gap-2">
        {[...groups, ...(counts[4] || filter === 4 ? ["Указать итог"] : [])].map((label, index) => {
          const Icon = icons[index];
          return <button key={label} aria-pressed={index === filter} onClick={() => { setFilter(index); setLimit(30); }}
            className={"flex min-h-12 items-center gap-1.5 rounded-[14px] border px-2.5 text-[13px] font-medium min-[385px]:gap-2 min-[385px]:px-3 min-[385px]:text-sm " +
              (index === 4 ? "col-span-2 " : "") + (index === filter ? "border-brand bg-brand text-white" : "border-line bg-surface text-ink")}>
            <Icon aria-hidden="true" size={17} className={"max-[345px]:hidden shrink-0 " + (index === filter ? "" : "text-muted")}/>
            {label}<span className={"ml-auto min-w-5 rounded-md px-1 py-0.5 text-[13px] font-semibold tabular-nums " +
              (index === filter ? "bg-white/20 text-white" : "bg-canvas text-muted")}>{counts[index]}</span>
          </button>;
        })}
      </div>
      <SearchField label="Поиск заявок" placeholder="ФИО, группа или тема" value={search}
        onChange={value => { setSearch(value); setLimit(30); }} />
      {!items.length ? (
        <p role="status" className="py-8 text-center text-[15px] text-muted">{search
          ? "По этому запросу ничего не найдено"
          : ["Все заявки разобраны", "Нет заявок в ожидании ответа", "Нет назначенных встреч", "Нет отменённых заявок", "Все итоги внесены"][filter]}</p>
      ) : (
        <ul className="request-list divide-y divide-line rounded-2xl border border-line bg-surface px-4">
          {items.slice(0, limit).map((item) => {
            const choices = item.rescheduleOptions ?? item.intervals;
            const next = item.status === "cancelled" ? item.cancelledMeeting :
              item.proposal ?? (!item.rescheduleOptions && item.meeting ? item.meeting :
                choices.flatMap(slot => staffWindows(slot, closures, taken, item.id, now))[0]);
            return (
              <li key={item.id}>
                <button disabled={!!opening} aria-busy={opening === item.id} onClick={() => void open(item.id)}
                  className="flex w-full items-center gap-2 py-4 text-left">
                  <span className="min-w-0 grow space-y-1 wrap-anywhere">
                    <strong className="block leading-snug font-semibold">{item.fullName}</strong>
                    <span className="block text-sm text-muted">{[item.group, item.topic].filter(Boolean).join(" · ")}</span>
                    {item.meeting?.format === "online" && !item.hasMeetingLink &&
                      item.meeting.date + item.meeting.to > now.date + now.time && (
                        <span className="block text-sm font-semibold text-attention">Нужна ссылка на встречу</span>
                      )}
                    {item.rescheduleOptions && !item.proposal && !item.needsNewDates && <span className="block text-sm font-semibold text-attention">Запрошен перенос</span>}
                    {item.needsNewDates ? <span className="block text-sm font-semibold text-attention">Ждём новые даты</span>
                      : next ? <span className="mt-2 flex items-center gap-1.5 text-[13px] font-medium text-brand">
                      <Clock3 size={14} className="shrink-0"/>{intervalLabel(next)}</span>
                      : item.status !== "cancelled" && <span className="block text-sm text-attention">Нужно предложить новое время</span>}
                  </span>
                  <ChevronRight size={18} className="shrink-0 text-muted" />
                </button>
              </li>
            );
          })}
        </ul>
      )}
      {items.length > limit && <button className="min-h-12 w-full text-brand" onClick={() => setLimit(limit + 30)}>
        Показать ещё
      </button>}
    </main>
  );
}
