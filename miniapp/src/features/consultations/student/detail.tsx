"use client";

import { ArrowLeft, ChevronDown } from "lucide-react";
import { StudentLink } from "@/components/student-link";
import { ResumeDownload } from "../ui/resume";
import { useState } from "react";
import { optionsError, intervalError, closureIssue, type Availability } from "../model/availability";
import { TimeOptions } from "../ui/time-options";
import { AvailabilityFields } from "../ui/availability-fields";
import { PendingLink, AppointmentDetails, StatusBadge } from "../ui/consultation-cards";
import { consultationListHref, formatLabels, pastLabel, isPastMeeting, meetingEnded } from "../model/consultation";
import { useStudentConsultations } from "../model/provider";

const panel = "space-y-4 rounded-[1.375rem] border border-line bg-surface p-5";
const primary = "min-h-12 w-full rounded-xl bg-brand px-4 font-semibold text-white hover:bg-brand-deep";
const secondary = "min-h-12 w-full rounded-xl border border-line px-4 font-semibold text-brand-deep hover:bg-brand-soft";

function meetingLink(value: string) {
  try {
    const url = new URL(value);
    if (url.protocol === "https:" && !url.username && !url.password && !/[\s\\]/.test(value)) return url.href;
  } catch {
    // Older records can contain malformed URLs.
  }
}

export function ConsultationDetail({ id }: { id: string }) {
  const { consultations, change, busy, closures } = useStudentConsultations();
  const item = consultations.find((entry) => entry.id === id);
  const [mode, setMode] = useState<"view" | "change" | "cancel">(() =>
    item?.needsNewDates && typeof window !== "undefined" && new URLSearchParams(window.location.search).get("edit") === "dates"
      ? "change" : "view");
  const revision = item && item.version + ":" + item.status;
  const [openedRevision, setOpenedRevision] = useState(revision);
  const [times, setTimes] = useState<Availability[]>([]);
  const [error, setError] = useState<string>();
  const proposal = item?.status === "needs_reply" ? item.proposal : undefined;
  const meeting = item?.meeting;
  const ended = meeting && meetingEnded(meeting);
  const link = !ended && meeting?.format === "online" ? meetingLink(meeting.location) : undefined;
  const canChange = item && item.status !== "cancelled" && !isPastMeeting(item);

  // A background refresh must never attach an in-progress action to a newer booking.
  if (revision !== openedRevision) {
    setOpenedRevision(revision);
    setTimes([]);
    setError(mode === "view" || busy ? undefined : "Заявка обновилась. Проверь изменения перед повторным действием.");
    setMode("view");
  }

  function startChange() {
    if (!item) return;
    const choices = item.needsNewDates ? [] : item.rescheduleOptions ?? (meeting ? [] : item.intervals);
    setTimes(choices.filter(slot => !intervalError(slot, []) && !closureIssue(slot, closures)));
    setError(undefined);
    setMode("change");
  }

  async function saveChanges() {
    const problem = optionsError(times, closures);
    if (problem) {
      setError(problem);
      return;
    }
    if (item && await change(item, { action: "times", intervals: times })) setMode("view");
  }

  return (
    <main className="space-y-5 wrap-anywhere">
      <StudentLink href={consultationListHref(!!item && !canChange)} className="inline-flex min-h-10 items-center gap-2 text-sm font-semibold text-brand-deep">
        <ArrowLeft className="size-4" aria-hidden="true" /> Мои консультации
      </StudentLink>

      {!item ? (
        <section className={panel}>
          <h1 className="text-2xl font-semibold">Заявка не найдена</h1>
          <p className="text-muted">Проверь, что открыл приложение с нужного аккаунта.</p>
        </section>
      ) : (
        <>
          <header className="space-y-2">
            {item.needsNewDates ? <p className="text-sm font-semibold text-attention">Нужны новые даты</p>
              : isPastMeeting(item) ? <p className="text-sm text-muted">{pastLabel(item)}</p>
              : item.rescheduleOptions && !proposal ? <p className="text-sm font-semibold text-attention">Запрошен перенос</p>
              : <StatusBadge status={item.status} />}
            <h1 className="text-[clamp(2rem,9vw,2.75rem)] leading-tight font-bold tracking-[-0.045em]">{item.topic}</h1>
          </header>

          {mode === "view" && error && <p role="alert" className="rounded-xl bg-brand-soft p-3 text-sm text-brand-deep">{error}</p>}
          {item.hasResume && <ResumeDownload id={item.id}/>}
          {proposal && (
            <section className={panel} aria-label="Предложение консультанта">
              <h2 className="text-xl font-semibold">Предложение консультанта</h2>
              <AppointmentDetails appointment={proposal} />
              {proposal.format === "in_person" && <p>{proposal.location}</p>}
              {meeting && !ended && <p className="text-sm text-brand">Пока ты не подтвердишь перенос, прежняя встреча остаётся в силе.</p>}
              <p className="text-sm text-muted">Московское время</p>
              {mode === "view" && (
                <button disabled={busy} type="button" className={primary} onClick={() => {
                  const problem = intervalError(proposal, []);
                  if (problem) setError("Это время уже прошло. Предложи другие варианты.");
                  else { void change(item, { action: "accept" }); setError(undefined); }
                }}>Подтвердить встречу</button>
              )}
            </section>
          )}

          {meeting && (
            <section className={panel} aria-label="Назначенная встреча">
              <h2 className="text-xl font-semibold">{ended ? "Прошедшая встреча" : "Назначенная встреча"}</h2>
              <AppointmentDetails appointment={meeting} />
              <p className="text-sm text-muted">Московское время</p>
              <p className="text-sm text-muted">
                {meeting.format === "online"
                  ? link ? <a href={link} target="_blank" rel="noopener noreferrer" className="font-semibold text-brand underline">Подключиться к встрече ↗</a> : null
                  : meeting.location}
              </p>
              {meeting.format === "online" && !link && !ended && <PendingLink email={item.email} />}
              {item.rescheduleOptions && !proposal && (
                <aside className="space-y-2 rounded-xl bg-brand-soft p-3 text-sm">
                  <p className="font-semibold">Варианты для переноса</p>
                  <p>{ended ? "Прежнее время прошло." : "Текущая встреча в силе до согласования нового времени."}</p>
                  <TimeOptions times={item.rescheduleOptions} closures={closures} />
                </aside>
              )}
            </section>
          )}

          {item.needsNewDates ? (
            <section role="status" className="space-y-3 rounded-2xl bg-attention-soft p-4 text-[15px]">
              <p>Выбранные даты прошли или стали недоступны. Заявка сохранена.</p>
              {mode === "view" && <button type="button" className={primary} onClick={startChange} disabled={busy}>
                Выбрать новые даты
              </button>}
            </section>
          ) : item.status === "in_review" && (
            <p role="status" className="border-l-[3px] border-brand pl-3 text-[15px] text-muted">
              Ждём ответа Центра карьеры. Встреча ещё не назначена.
            </p>
          )}

          {item.status === "cancelled" && (
            <section className={panel}>
              <h2 className="font-semibold">{item.cancellationReason ? "Причина отмены" : "Встреча отменена"}</h2>
              {item.cancellationReason && <p className="whitespace-pre-wrap">{item.cancellationReason}</p>}
            </section>
          )}

          {canChange && mode === "change" ? (
            <section className={panel} aria-labelledby="replace-times">
              <h2 id="replace-times" className="text-xl font-semibold">{item.needsNewDates ? "Выбрать новые даты" : "Предложить другое время"}</h2>
              <p className="text-sm text-muted">Выбери минимум два разных рабочих дня. Время московское.</p>
              <AvailabilityFields intervals={times} onChange={(next) => { setTimes(next); setError(undefined); }} />
              {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
              <button disabled={busy} type="button" className={primary} onClick={saveChanges}>Сохранить варианты</button>
              <button disabled={busy} type="button" className={secondary} onClick={() => { setMode("view"); setError(undefined); }}>Назад к заявке</button>
            </section>
          ) : (
            <section className={panel} aria-labelledby="request-details">
              <h2 id="request-details" className="text-xl font-semibold">Детали заявки</h2>
              <div className="space-y-2 text-sm">
                <p className="mb-4 flex flex-wrap items-center justify-between gap-1 border-b border-line pb-3">
                  <span className="text-muted">Желаемый формат</span>
                  <span className="font-medium">{formatLabels[item.format]}</span>
                </p>
                <p className="font-semibold">Варианты из заявки <span className="font-normal text-muted">· МСК</span></p>
                <TimeOptions times={item.intervals} closures={item.status === "in_review" ? closures : undefined} />
              </div>
              {canChange && !item.needsNewDates && mode === "view" && (
                <button disabled={busy} type="button" className={secondary} onClick={startChange}>
                  {meeting ? "Запросить перенос" : proposal ? "Предложить другое время" : "Изменить удобное время"}
                </button>
              )}
            </section>
          )}

          {canChange && mode === "view" && (
            <button disabled={busy} type="button" className="min-h-11 w-full text-sm font-medium text-red-800" onClick={() => setMode("cancel")}>
              Отменить заявку
            </button>
          )}

          {canChange && mode === "cancel" && (
            <section className={panel}>
              <h2 className="text-lg font-semibold">Отменить заявку?</h2>
              {meeting && <p className="text-sm text-muted">Назначенная встреча тоже будет отменена.</p>}
              <button disabled={busy} type="button" className="min-h-12 w-full rounded-xl bg-red-800 px-4 font-semibold text-white"
                onClick={async () => { if (await change(item, { action: "cancel" })) setMode("view"); }}>Да, отменить</button>
              <button disabled={busy} type="button" className={secondary} onClick={() => setMode("view")}>Оставить заявку</button>
            </section>
          )}

          <details className={panel + " group"}>
            <summary className="flex items-center justify-between gap-2 font-medium">Мои данные и комментарий
              <ChevronDown size={18} className="shrink-0 text-muted group-open:rotate-180"/>
            </summary>
            <div className="space-y-2 text-sm wrap-anywhere">
              <p>{item.fullName}</p>
              {item.birthDate && <p>Дата рождения · {item.birthDate}</p>}
              <p>{item.email} · {item.phone}</p>
              <p>{[item.institute, item.course, item.group].filter(Boolean).join(" · ")}</p>
              <p>{item.direction}</p>
              {item.comment && <p className="whitespace-pre-wrap">{item.comment}</p>}
            </div>
          </details>
        </>
      )}
    </main>
  );
}
