"use client";

import { ArrowLeft, ChevronRight, Search } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { intervalError, intervalLabel, moscowNow } from "./availability";
import { formatLabels, type Appointment, type Consultation } from "./consultation";
import { useConsultations } from "./consultation-store";

const panel = "space-y-4 rounded-3xl border border-line bg-surface p-4";
const input = "mt-1 min-h-12 w-full min-w-0 rounded-xl border border-line bg-canvas px-3 text-base";
const button = "min-h-12 w-full rounded-xl bg-brand px-3 font-semibold text-white";
const groups = ["В работу", "Ждём ответ", "Встречи", "Отмены"];

function group(item: Consultation) {
  if (item.status === "cancelled") return 3;
  if (item.proposal) return 1;
  if (item.rescheduleOptions) return 0;
  return item.meeting ? 2 : 0;
}

export function StaffScreen() {
  const { consultations, ready, demo, openStaffRequest } = useConsultations();
  const [filter, setFilter] = useState(0);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<Consultation>();
  const [opening, setOpening] = useState("");
  const current = consultations.find((item) => item.id === selected?.id);
  const items = consultations.filter((item) => group(item) === filter &&
    [item.fullName, item.group, item.topic].join(" ").toLowerCase().includes(search.trim().toLowerCase()));

  function close() {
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

  if (ready && selected && current) {
    if (current.version > selected.version) return (
      <main className={panel}>
        <p role="status">Данные заявки изменились. Проверьте новую версию перед ответом.</p>
        <button className={button} disabled={!!opening} onClick={() => void open(selected.id)}>Обновить заявку</button>
        <button className="min-h-11 w-full" onClick={close}>К заявкам</button>
      </main>
    );
    return <StaffDetail key={selected.id + selected.version} item={selected} close={close} />;
  }
  return (
    <main className="space-y-5">
      <Link href="/" className="inline-flex min-h-10 items-center gap-2 font-semibold text-brand">
        <ArrowLeft size={18} /> Главная
      </Link>
      <header>
        <p className="mb-1 text-sm font-semibold text-brand">Кабинет сотрудника{demo && " · Тест"}</p>
        <h1 className="text-4xl font-bold tracking-tight">Заявки студентов</h1>
      </header>
      <div className="grid grid-cols-2 gap-2">
        {groups.map((label, index) => (
          <button key={label} aria-pressed={index === filter} onClick={() => setFilter(index)}
            className={"flex min-h-12 items-center justify-between rounded-2xl px-3 text-sm font-semibold " +
              (index === filter ? "bg-brand text-white" : "border border-line bg-surface text-muted")}>
            {label}<span>{consultations.filter((item) => group(item) === index).length}</span>
          </button>
        ))}
      </div>
      <label className="flex items-center gap-2 rounded-xl border border-line bg-surface px-3 text-muted">
        <Search size={18} />
        <input type="search" aria-label="Поиск заявок" placeholder="ФИО, группа или тема" value={search}
          onChange={(event) => setSearch(event.target.value)} className="min-h-12 min-w-0 grow text-ink"/>
      </label>
      {!ready ? <p role="status">Загружаем заявки…</p> : !items.length ? (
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

function StaffDetail({ item, close }: { item: Consultation; close: () => void }) {
  const { busy, change } = useConsultations();
  const options = item.rescheduleOptions ?? item.intervals;
  const [time, setTime] = useState(options[0]);
  const [format, setFormat] = useState<Appointment["format"]>(item.format === "in_person" ? "in_person" : "online");
  const [location, setLocation] = useState("");
  const [cancel, setCancel] = useState(false);
  const [error, setError] = useState("");
  const canConfirm = (!item.meeting || !!item.rescheduleOptions) &&
    (item.format === "any" || item.format === format) &&
    options.some((slot) => slot.date === time.date && slot.from <= time.from && slot.to >= time.to);

  return (
    <main className="space-y-4 wrap-anywhere">
      <button onClick={close} className="flex min-h-11 items-center gap-2 font-semibold text-brand"><ArrowLeft size={18}/> К заявкам</button>
      <h1 className="text-3xl font-bold tracking-tight">{item.topic}</h1>
      <section className={panel}>
        <div>
          <h2 className="text-lg font-semibold">{item.fullName}</h2>
          <p className="text-sm text-muted">{item.institute} · {item.group} · {item.course}</p>
          <p className="text-sm text-muted">{item.direction}</p>
        </div>
        <div className="grid gap-1 text-brand-deep">
          <a href={"tel:" + item.phone}>{item.phone}</a>
          <a href={"mailto:" + encodeURIComponent(item.email)}>{item.email}</a>
        </div>
        {item.comment && <p className="rounded-xl bg-canvas p-3 whitespace-pre-wrap">{item.comment}</p>}
        {item.meeting && <p>Назначено · {intervalLabel(item.meeting)} · {formatLabels[item.meeting.format]}<br/>{item.meeting.location}</p>}
        {item.proposal && <p className="text-attention">Ждём ответа студента · {intervalLabel(item.proposal)} · {formatLabels[item.proposal.format]}</p>}
      </section>
      {item.status === "cancelled" ? <p>Заявка отменена</p> : (
        <>
          <form className={panel} onSubmit={async (event) => {
            event.preventDefault();
            const problem = intervalError(time, []);
            if (problem) return setError(problem);
            const appointment = { ...time, format, location: location.trim() };
            if (await change(item, { action: canConfirm ? "confirm" : "offer", appointment })) close();
          }}>
            <h2 className="text-lg font-semibold">{item.rescheduleOptions ? "Запрос на перенос" : "Варианты студента"}</h2>
            <p className="text-sm text-muted">{formatLabels[item.format]} · Время московское</p>
            <div className="grid gap-2">
              {options.map((slot) => <button type="button" key={slot.date + slot.from}
                onClick={() => { setTime(slot); setError(""); }}
                className="min-h-11 rounded-xl bg-brand-soft font-semibold text-brand-deep">{intervalLabel(slot)}</button>)}
            </div>
            <label className="block text-sm font-semibold">Дата встречи
              <input type="date" className={input} min={moscowNow().date} required value={time.date}
                onChange={(e) => setTime({ ...time, date: e.target.value })} />
            </label>
            <div className="grid grid-cols-2 gap-3">
              {(["from", "to"] as const).map((key) => (
                <label key={key} className="min-w-0 text-sm font-semibold">{key === "from" ? "Начало" : "Конец"}
                  <input type="time" required className={input} value={time[key]}
                    onChange={(e) => setTime({ ...time, [key]: e.target.value })} />
                </label>
              ))}
            </div>
            <label className="block text-sm font-semibold">Формат
              <select className={input} value={format} onChange={(e) => {
                setFormat(e.target.value as Appointment["format"]); setLocation("");
              }}>
                <option value="online">Онлайн</option><option value="in_person">Очно</option>
              </select>
            </label>
            <label className="block text-sm font-semibold">{format === "online" ? "Ссылка на встречу" : "Адрес и аудитория"}
              <input type={format === "online" ? "url" : "text"} required maxLength={500}
                pattern={format === "online" ? "https://.+" : undefined}
                placeholder={format === "online" ? "https://…" : "Корпус, этаж, кабинет"}
                className={input} value={location} onChange={(e) => setLocation(e.target.value)} />
            </label>
            {error && <p role="alert" className="text-red-800">{error}</p>}
            {!canConfirm && <p className="text-sm text-muted">Сначала студенту нужно подтвердить новые условия.</p>}
            <button disabled={busy} className={button}>{canConfirm ? "Назначить встречу" : "Предложить вариант"}</button>
          </form>
          {cancel ? (
            <section className={panel}>
              <h2 className="font-semibold">Отменить заявку и встречу?</h2>
              <button disabled={busy} className={button} onClick={async () => {
                if (await change(item, { action: "cancel" })) close();
              }}>Да, отменить</button>
              <button className="min-h-11 w-full" onClick={() => setCancel(false)}>Оставить</button>
            </section>
          ) : <button className="min-h-11 font-semibold text-red-800" onClick={() => setCancel(true)}>Отменить заявку</button>}
        </>
      )}
    </main>
  );
}
