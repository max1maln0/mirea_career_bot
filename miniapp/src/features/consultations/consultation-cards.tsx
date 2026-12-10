import { CalendarDays, Clock3, Video } from "lucide-react";
import { consultationDate, formatLabels, statusLabels, type Consultation, type ConsultationStatus } from "./consultation";

const badgeStyles: Record<ConsultationStatus, string> = {
  needs_reply: "bg-attention-soft text-attention",
  in_review: "bg-brand-soft text-brand-deep",
  scheduled: "bg-success-soft text-success",
};

function StatusBadge({ status }: { status: ConsultationStatus }) {
  return (
    <span className={"inline-block rounded-md px-2 py-1 text-xs leading-tight font-semibold " + badgeStyles[status]}>
      {statusLabels[status]}
    </span>
  );
}

export function ConsultationTicket({ consultation }: { consultation: Consultation }) {
  const date = consultationDate(consultation.date);

  return (
    <article className="rounded-[1.375rem] border border-line bg-surface shadow-[0_3px_12px_#19263b06]">
      <div className="px-5 pt-5 pb-4">
        <div className="mb-3 flex items-center justify-between gap-2">
          <StatusBadge status={consultation.status} />
          <span className="font-mono text-xs text-muted">№ {consultation.id}</span>
        </div>

        <h3 className="text-xl font-semibold">{consultation.topic}</h3>
        <p className="mt-2 text-sm text-muted">
          {consultation.status === "needs_reply" ? "Консультант предложил другое время" : "Время консультации"}
        </p>
        <p className="mt-3 font-mono text-[clamp(1.9rem,9vw,2.7rem)] leading-none font-semibold tracking-[-0.065em] tabular-nums">
          {consultation.from}<span className="mx-0.5">–</span>{consultation.to}
        </p>

        <dl className="mt-5 grid grid-cols-2 gap-2 border-t border-line pt-4 text-sm">
          <div>
            <dt className="mb-1 flex items-center gap-1.5 text-muted">
              <CalendarDays className="size-4" aria-hidden="true" />
              Дата
            </dt>
            <dd className="font-semibold">{date.day} {date.month}, {date.weekday}</dd>
          </div>
          <div>
            <dt className="mb-1 flex items-center gap-1.5 text-muted">
              <Video className="size-4" aria-hidden="true" />
              Формат
            </dt>
            <dd className="font-semibold">{formatLabels[consultation.format]}</dd>
          </div>
        </dl>
      </div>

      <div aria-hidden="true" className="relative flex h-3 items-center">
        <span className="absolute -left-px size-3 rounded-r-full border border-l-0 border-line bg-canvas" />
        <span className="mx-5 w-full border-t border-dashed border-line" />
        <span className="absolute -right-px size-3 rounded-l-full border border-r-0 border-line bg-canvas" />
      </div>

      <div className="px-5 pt-3 pb-5">
        <button type="button" disabled className="min-h-12 w-full rounded-xl bg-brand-soft px-3 font-semibold text-brand-deep">
          {consultation.status === "needs_reply" ? "Ответить консультанту" : "Детали встречи"}
        </button>
      </div>
    </article>
  );
}

export function ConsultationList({ consultations }: { consultations: Consultation[] }) {
  if (consultations.length === 0) {
    return <p className="rounded-2xl border border-dashed border-line p-5 text-muted">Других заявок пока нет.</p>;
  }

  return (
    <ul className="divide-y divide-line rounded-[1.375rem] border border-line bg-surface">
      {consultations.map((consultation) => {
        const date = consultationDate(consultation.date);
        return (
          <li key={consultation.id} className="flex items-start gap-3 p-3.5">
            <div className="flex min-h-13 w-12 shrink-0 flex-col items-center justify-center rounded-xl bg-canvas text-sm text-muted">
              <strong className="text-lg leading-tight text-ink">{date.day}</strong>
              <span>{date.month}</span>
            </div>
            <div className="min-w-0 flex-1">
              <h3 className="mb-1 leading-snug font-semibold">{consultation.topic}</h3>
              <StatusBadge status={consultation.status} />
              <p className="mt-1.5 flex items-center gap-1.5 text-sm text-muted">
                <Clock3 className="size-3.5 shrink-0" aria-hidden="true" />
                <span>
                  {consultation.from}–{consultation.to}
                  {consultation.extraIntervals ? " · и ещё " + consultation.extraIntervals : " · " + formatLabels[consultation.format]}
                </span>
              </p>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
