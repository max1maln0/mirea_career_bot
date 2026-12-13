import { CalendarDays, ChevronRight, Clock3, MapPin, Video } from "lucide-react";
import { StudentLink } from "@/components/student-link";
import { useStudentConsultations } from "../model/provider";
import {
  pastLabel, isPastMeeting, consultationDate, consultationHref, formatLabels, primaryInterval, statusLabels,
  type Appointment, type Consultation, type ConsultationStatus,
} from "../model/consultation";

const badgeStyles: Record<ConsultationStatus, string> = {
  needs_reply: "bg-attention-soft text-attention",
  in_review: "bg-[#f0f5ff] text-brand-deep",
  scheduled: "bg-success-soft text-success",
  cancelled: "bg-canvas text-muted",
};

export function StatusBadge({ status }: { status: ConsultationStatus }) {
  return (
    <span className={"inline-flex items-center gap-1.5 rounded-lg px-2 py-1 before:size-1.5 before:rounded-full before:bg-current text-xs leading-tight font-semibold " + badgeStyles[status]}>
      {statusLabels[status]}
    </span>
  );
}

export function AppointmentDetails({ appointment }: { appointment: Appointment }) {
  const date = consultationDate(appointment.date);
  const FormatIcon = appointment.format === "online" ? Video : MapPin;

  return (
    <>
      <p className="text-[clamp(1.75rem,8vw,2.25rem)] leading-none font-semibold tracking-tight tabular-nums">
        {appointment.from}<span className="mx-0.5">–</span>{appointment.to}
      </p>
      <dl className="grid grid-cols-2 gap-2 border-t border-line pt-4 text-sm">
        <div>
          <dt className="mb-1 flex items-center gap-1.5 text-muted">
            <CalendarDays className="size-4" aria-hidden="true" /> Дата
          </dt>
          <dd className="font-semibold">{date.day} {date.month}, {date.weekday}</dd>
        </div>
        <div>
          <dt className="mb-1 flex items-center gap-1.5 text-muted">
            <FormatIcon className="size-4" aria-hidden="true" /> Формат
          </dt>
          <dd className="font-semibold">{formatLabels[appointment.format]}</dd>
        </div>
      </dl>
    </>
  );
}

export function PendingLink({ email }: { email: string }) {
  const { channels } = useStudentConsultations();
  return (
    <aside className="rounded-2xl bg-brand-soft p-4 text-sm leading-relaxed text-brand-deep wrap-anywhere">
      <p className="font-semibold">Консультация одобрена</p>
      <p>{channels.includes("telegram")
        ? "Как только появится ссылка, бот пришлёт её в Telegram."
        : "Ссылка появится здесь, когда её добавит консультант."}</p>
      {channels.includes("email") && <p>Также отправим ссылку на {email}.</p>}
    </aside>
  );
}

export function ConsultationList({ consultations }: { consultations: Consultation[] }) {
  if (consultations.length === 0) {
    return <p className="rounded-2xl border border-dashed border-line p-5 text-muted">Здесь пока нет заявок.</p>;
  }

  return (
    <ul className="divide-y divide-line rounded-[1.375rem] border border-line bg-surface">
      {consultations.map((consultation) => {
        const interval = primaryInterval(consultation);
        const date = interval ? consultationDate(interval.date) : null;
        const more = consultation.status === "in_review" ? consultation.intervals.length - 1 : 0;
        const format = consultation.proposal?.format ?? consultation.meeting?.format ?? consultation.format;
        return (
          <li key={consultation.id}>
            <StudentLink href={consultationHref(consultation.id)} className="flex items-start gap-3 rounded-[1.375rem] p-3.5 hover:bg-canvas/60">
              {date && (
                <div className="flex min-h-13 w-12 shrink-0 flex-col items-center justify-center rounded-xl bg-brand-soft text-sm text-brand-deep">
                  <strong className="text-lg leading-tight text-ink">{date.day}</strong>
                  <span>{date.month}</span>
                </div>
              )}
              <div className="min-w-0 flex-1">
                <h3 className="mb-1 leading-snug font-semibold wrap-anywhere">{consultation.topic}</h3>
                {isPastMeeting(consultation) ? <span className="text-xs text-muted">{pastLabel(consultation)}</span>
                  : <StatusBadge status={consultation.status} />}
                {interval && consultation.status !== "cancelled" && (
                  <p className="mt-1.5 flex items-center gap-1.5 text-sm text-muted">
                    <Clock3 className="size-3.5 shrink-0" aria-hidden="true" />
                    <span>{interval.from}–{interval.to} · {more > 0 ? "и ещё " + more : formatLabels[format]}</span>
                  </p>
                )}
              </div>
              <ChevronRight className="mt-1 size-4 shrink-0 text-muted" aria-hidden="true" />
            </StudentLink>
          </li>
        );
      })}
    </ul>
  );
}
