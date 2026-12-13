import { useState } from "react";
import type { Consultation } from "../model/consultation";
import { useStaffConsultations } from "../model/provider";
import { button, panel } from "./styles";

const labels = {
  conducted: "Консультация проведена",
  no_show: "Студент не явился",
  cancelled: "Консультация отменена",
};

export function ResultForm({ item, close }: { item: Consultation; close: () => void }) {
  const { busy, change } = useStaffConsultations();
  const [result, setResult] = useState<keyof typeof labels | "">(item.outcome ?? "");
  const [note, setNote] = useState(item.staffNote ?? "");
  const [reason, setReason] = useState("");
  const canSave = result && (result !== "cancelled" || /\p{L}/u.test(reason)) &&
    (result !== item.outcome || note.trim() !== (item.staffNote ?? ""));
  return <form className={panel} onSubmit={async (event) => {
    event.preventDefault();
    if (!result || !canSave) return;
    const saved = await change(item, result === "cancelled"
      ? { action: "cancel", reason: reason.trim(), note: note.trim() }
      : { action: "result", outcome: result, note: note.trim() });
    if (saved) close();
  }}>
    <fieldset disabled={busy}>
      <legend className="mb-2 text-lg font-semibold">Итог консультации</legend>
      {(Object.keys(labels) as (keyof typeof labels)[]).map((key) =>
        key === "cancelled" && item.outcome ? null :
        <label className="flex min-h-11 items-center gap-3" key={key}>
          <input type="radio" name="result" className="size-5 accent-brand" checked={result === key}
            onChange={() => setResult(key)} />{labels[key]}
        </label>)}
    </fieldset>
    {result === "cancelled" && <label className="block text-sm font-semibold">Причина отмены для студента
      <textarea required maxLength={500} className="mt-2 w-full rounded-xl border border-line p-3 text-base font-normal"
        value={reason} onChange={(e) => setReason(e.target.value)} />
      {reason && !/\p{L}/u.test(reason) && <span role="alert" className="text-sm font-normal text-red-800">Опишите причину словами.</span>}
    </label>}
    <label className="block text-sm font-semibold">Заметка для сотрудников
      <textarea maxLength={1000} placeholder="Необязательно" value={note} onChange={(e) => setNote(e.target.value)}
        className="mt-2 w-full rounded-xl border border-line p-3 text-base font-normal" />
      <span className="font-normal text-muted">Заметку видят только сотрудники. В Excel она не попадёт.</span>
    </label>
    <button className={button + " disabled:opacity-50"} disabled={busy || !canSave}>
      {result === "cancelled" ? "Отменить консультацию" : "Сохранить итог"}
    </button>
  </form>;
}
