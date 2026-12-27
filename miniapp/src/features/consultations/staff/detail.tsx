"use client";

import { ArrowLeft, Check } from "lucide-react";
import { linkIssue, useEditorValidation } from "@/components/editor-validation";
import { ResumeDownload } from "../ui/resume";
import { IntervalText } from "../ui/time-options";
import { useState } from "react";
import { office } from "@contracts/options.json";
import { AvailabilityDialog } from "../ui/availability-dialog";
import { availableParts, closureIssue, intervalError, intervalLabel, moscowNow, type Availability } from "../model/availability";
import { ResultForm } from "./result-form";
import { isPastMeeting, formatLabels, type Appointment, type Consultation } from "../model/consultation";
import { useStaffConsultations } from "../model/provider";

import { button, panel } from "./styles";

const input = "mt-1 min-h-12 w-full min-w-0 rounded-xl border border-line bg-canvas px-3 text-base";

export function StaffDetail({ item, close, archive }: { item: Consultation; close: () => void; archive?: boolean }) {
  const { busy, change, channels, consultations, closures } = useStaffConsultations();
  const check = useEditorValidation();
  const options = item.rescheduleOptions ?? item.intervals;
  const now = moscowNow();
  function conflict(slot: Availability) {
    for (const other of consultations) {
      if (other.id === item.id) continue;
      for (const reserved of [other.meeting, other.proposal]) {
        if (!reserved || reserved.date !== slot.date) continue;
        if (reserved === other.proposal && reserved.date + reserved.from <= now.date + now.time) continue;
        if (slot.from < reserved.to && reserved.from < slot.to) return reserved;
      }
    }
  }
  const [time, setTime] = useState(() => {
    const future = options.filter(slot => !intervalError(slot, []));
    return future.find(slot => !closureIssue(slot, closures) && !conflict(slot)) ?? future[0] ?? options[0];
  });
  const [format, setFormat] = useState<Appointment["format"]>(item.format === "in_person" ? "in_person" : "online");
  const [location, setLocation] = useState("");
  const [editing, setEditing] = useState<Availability>();
  const [link, setLink] = useState(item.meeting?.format === "online" ? item.meeting.location : "");
  const [reason, setReason] = useState("");
  const [rescheduling, setRescheduling] = useState(false);
  const activeMeeting = item.meeting && !item.outcome && item.status !== "cancelled" &&
    item.meeting.date + item.meeting.to > now.date + now.time;
  const joinLink = activeMeeting && item.meeting?.format === "online" && item.meeting.location &&
    !linkIssue(item.meeting.location) ? item.meeting.location : undefined;
  const [cancel, setCancel] = useState(false);
  const [error, setError] = useState("");
  const closed = closureIssue(time, closures);
  const timeIssue = intervalError(time, []) ?? closed;
  const reserved = conflict(time);
  const canConfirm = (!item.meeting || !!item.rescheduleOptions) &&
    (item.format === "any" || item.format === format) &&
    options.some((slot) => slot.date === time.date && slot.from <= time.from && slot.to >= time.to);
  const sameSlot = item.meeting?.date === time.date && item.meeting.from === time.from &&
    item.meeting.to === time.to && item.meeting.format === format;
  const unchanged = !canConfirm && sameSlot;

  return (
    <main className="space-y-4 wrap-anywhere">
      <button onClick={close} className="flex min-h-11 items-center gap-2 font-semibold text-brand"><ArrowLeft size={18}/> {archive ? "К архиву" : "К заявкам"}</button>
      <h1 className="text-3xl font-bold tracking-tight">{item.topic}</h1>
      <section className={panel}>
        <div>
          <h2 className="text-lg font-semibold">{item.fullName}</h2>
          {item.birthDate && <p>Дата рождения · {item.birthDate}</p>}
          <p className="text-sm text-muted">{[item.institute, item.group, item.course].filter(Boolean).join(" · ")}</p>
          <p className="text-sm text-muted">{item.direction}</p>
        </div>
        <div className="grid gap-1 text-brand-deep">
          <a href={"tel:" + item.phone}>{item.phone}</a>
          <a href={"mailto:" + encodeURIComponent(item.email)}>{item.email}</a>
        </div>
        {item.hasResume && <ResumeDownload id={item.id}/>}
        {item.comment && <p className="rounded-xl bg-canvas p-3 whitespace-pre-wrap">{item.comment}</p>}
        {item.meeting && <div>
          <p className="text-sm text-muted">{activeMeeting ? "Назначенная встреча" : "Прошедшая встреча"}</p>
          <p>{intervalLabel(item.meeting)} · {formatLabels[item.meeting.format]}</p>
          {item.meeting.format === "in_person" && <p className="text-sm text-muted">{item.meeting.location}</p>}
          {joinLink && <a className="inline-flex min-h-11 items-center font-semibold text-brand underline"
            href={joinLink} target="_blank" rel="noopener noreferrer">Подключиться к встрече ↗</a>}
        </div>}
        {item.proposal && <p className="text-attention">Ждём ответа студента · {intervalLabel(item.proposal)} · {formatLabels[item.proposal.format]}</p>}
        {item.needsNewDates && <p className="text-sm text-attention"><strong>Ждём новые даты.</strong> Варианты студента недоступны. Можно предложить своё время.</p>}
      </section>
      {item.meeting && !activeMeeting && !item.outcome && (item.rescheduleOptions || item.proposal) && (
        <details className={panel}>
          <summary className="cursor-pointer font-semibold text-brand">Указать итог прошедшей встречи</summary>
          <p className="text-sm text-muted">Если встреча прошла в прежнее время, сохраните итог. Запрос на перенос закроется. Чтобы согласовать новую дату, оставьте итог пустым.</p>
          <ResultForm item={item} close={close} />
        </details>
      )}
      {isPastMeeting(item) ? <ResultForm item={item} close={close} /> : archive && item.status !== "cancelled" ? <section className={panel}><h2 className="font-semibold">Предложенное время</h2>{options.map((slot) => <p key={slot.date + slot.from}>{intervalLabel(slot)}</p>)}</section> : item.status === "cancelled" ? (
        <section className={panel}>
          <h2 className="font-semibold">{item.cancellationReason ? "Причина отмены" : "Заявка отменена"}</h2>
          {item.cancelledMeeting && <p className="text-sm text-muted">Отменённая встреча · {intervalLabel(item.cancelledMeeting)} · {formatLabels[item.cancelledMeeting.format]}</p>}
          {item.staffNote && <p className="text-sm text-muted">Для сотрудников · {item.staffNote}</p>}
          {item.cancellationReason && <p className="whitespace-pre-wrap">{item.cancellationReason}</p>}
        </section>
      ) : (
        <>
          {activeMeeting && item.meeting?.format === "online" && (
            <form className={panel} noValidate onSubmit={async (event) => {
              event.preventDefault();
              if (!check.valid(event.currentTarget, { link: linkIssue(link) })) return;
              if (await change(item, { action: "link", link: link.trim() })) close();
            }}>
              <h2 className="text-lg font-semibold">Ссылка на назначенную встречу</h2>
              <label className="text-sm font-semibold">Ссылка для подключения
                <input type="url" {...check.field("link")} required maxLength={500} pattern="https://.+" placeholder="https://…"
                  className={input} value={link} onChange={(e) => setLink(e.target.value)} />{check.hint("link")}
              </label>
              <p className="text-sm text-muted">Можно изменить до конца консультации.
                {channels.includes("telegram") && " Бот отправит ссылку студенту в Telegram."}
                {channels.includes("email") && " Копия придёт на почту из заявки."}
              </p>
              <button disabled={busy || !link.trim() || link.trim() === item.meeting.location} className={button}>
                {item.meeting.location ? "Обновить ссылку" : "Прикрепить ссылку"}
              </button>
            </form>
          )}
          {item.meeting && !item.rescheduleOptions && !rescheduling ? (
            <button className="block min-h-12 w-full rounded-xl border border-line bg-surface font-semibold text-brand" onClick={() => setRescheduling(true)}>
              Предложить другое время
            </button>
          ) : <form className={panel} noValidate onSubmit={async (event) => {
            event.preventDefault();
            if (unchanged || reserved || closed) return;
            if (format === "online" && !check.valid(event.currentTarget, { location: linkIssue(location) })) return;
            const problem = intervalError(time, []);
            if (problem) return setError(problem);
            const appointment = { ...time, format, location: format === "in_person" ? office : location.trim() };
            if (await change(item, { action: canConfirm ? "confirm" : "offer", appointment })) close();
          }}>
            <h2 className="text-lg font-semibold">{item.rescheduleOptions ? "Запрос на перенос" : "Варианты студента"}</h2>
            <p className="text-sm text-muted">{formatLabels[item.format]} · Время московское</p>
            <div className="grid gap-2">
              {options.map((slot) => {
                const selected = slot.date === time.date && slot.from === time.from && slot.to === time.to;
                const unavailable = !!intervalError(slot, []) || closures[slot.date]?.periods === null;
                const blocked = closureIssue(slot, closures);
                const overlap = conflict(slot);
                return <button type="button" key={slot.date + slot.from} disabled={unavailable}
                  aria-pressed={selected && !unavailable} onClick={() => {
                    if (overlap || blocked) setEditing(slot);
                    else setTime(slot);
                    setError("");
                  }}
                  className="flex min-h-12 items-center justify-between gap-2 rounded-xl border border-line px-3 text-left disabled:text-muted disabled:bg-canvas text-sm font-medium aria-pressed:border-brand aria-pressed:bg-brand-soft aria-pressed:text-brand-deep">
                  <IntervalText slot={slot}/>
                  {blocked ? <span className="shrink-0 text-xs text-attention">{availableParts(slot, closures).length ? "Частично закрыто" : "Нет приёма"}</span>
                    : unavailable ? <span className="shrink-0 text-xs">Недоступно</span>
                    : overlap ? <span className="shrink-0 text-xs text-attention">Занято</span>
                    : selected && <Check size={18} aria-hidden="true" className="shrink-0"/>}
                </button>;
              })}
            </div>
            <div className="grid gap-2">
              <p className="text-sm font-semibold">Дата и время встречи</p>
              <button type="button" className={input + " flex items-center justify-between gap-2"}
                onClick={() => setEditing(time)}>
                <IntervalText slot={time}/> <span className="shrink-0 text-sm font-semibold text-brand">Изменить</span>
              </button>
              {editing && <AvailabilityDialog initial={editing} existing={[]} conflict={conflict} onClose={() => setEditing(undefined)}
                onSave={(slot) => { setTime(slot); setEditing(undefined); setError(""); }} />}
            </div>
            <label className="block text-sm font-semibold">Формат
              <select className={input} value={format} onChange={(e) => {
                setFormat(e.target.value as Appointment["format"]); setLocation(""); check.reset();
              }}>
                <option value="online">Онлайн</option><option value="in_person">Очно</option>
              </select>
            </label>
            {format === "online" ? (
              <label className="block text-sm font-semibold">Ссылка на встречу (можно добавить позже)
                <input type="url" {...check.field("location")} maxLength={500} pattern="https://.+" placeholder="https://…"
                  className={input} value={location} onChange={(e) => setLocation(e.target.value)} />{check.hint("location")}
              </label>
            ) : <p className="rounded-xl bg-canvas p-3 text-sm">Место встречи · {office}</p>}
            {error ? <p role="alert" className="text-red-800">{error}</p> : reserved ?
              <p className="text-sm text-attention">Занято с {reserved.from} до {reserved.to}. Выберите другое время.</p> : timeIssue &&
              <p className="text-sm text-attention">{closed ?? "Это время недоступно."} Нажмите «Изменить», чтобы предложить другое.</p>}
            {!canConfirm && <p className="text-sm text-muted">{unchanged
              ? "Встреча уже назначена на это время. Измените время или формат."
              : "Сначала студенту нужно подтвердить новые условия."}</p>}
            <button disabled={busy || !!timeIssue || !!reserved || unchanged} className={button + " disabled:opacity-50"}>
              {!canConfirm ? "Предложить вариант" : sameSlot ? "Оставить прежнее время" : "Назначить встречу"}
            </button>
          </form>}
          {cancel ? (
            <section className={panel}>
              <h2 className="font-semibold">Отменить заявку и встречу?</h2>
              <label className="text-sm font-semibold">Причина отмены
                <textarea required rows={3} maxLength={500} className={input + " py-3"}
                  placeholder="Объясните студенту причину отмены" value={reason}
                  onChange={(e) => setReason(e.target.value)} />
              </label>
              {reason && !/\p{L}/u.test(reason)
                ? <p role="alert" className="text-sm text-red-800">Опишите причину словами.</p>
                : <p className="text-sm text-muted">Студент увидит этот комментарий в карточке заявки.</p>}
              <button disabled={busy || !/\p{L}/u.test(reason)} className={button + " bg-red-800!"} onClick={async () => {
                if (await change(item, { action: "cancel", reason: reason.trim() })) close();
              }}>Да, отменить</button>
              <button className="min-h-11 w-full" onClick={() => setCancel(false)}>Оставить</button>
            </section>
          ) : <button className="block min-h-11 w-full font-semibold text-red-800" onClick={() => setCancel(true)}>Отменить заявку</button>}
        </>
      )}
    </main>
  );
}
