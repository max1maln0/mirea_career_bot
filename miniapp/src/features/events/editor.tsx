"use client";

import { useState, type FormEvent } from "react";
import { eventPlaces } from "@contracts/options.json";
import { ArrowLeft, Plus } from "lucide-react";
import { button, panel } from "../consultations/staff/styles";
import { moscowNow } from "../consultations/model/availability";
import { Calendar, Cover } from "./calendar";
import { useEvents, type CareerEvent, type Draft } from "./store";

const field = "mt-1 min-h-12 w-full min-w-0 rounded-xl border border-line bg-canvas px-3 text-base font-normal";

async function prepare(file: File) {
  if (file.size > 12 * 1024 * 1024 || !["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
    throw new Error("Выберите JPEG, PNG или WebP до 12 МБ.");
  }
  const bitmap = await createImageBitmap(file);
  try {
    const canvas = document.createElement("canvas");
    const scale = Math.min(1, 1280 / Math.max(bitmap.width, bitmap.height));
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const ctx = canvas.getContext("2d")!;
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const data = canvas.toDataURL("image/jpeg", 0.8).split(",")[1];
    if (!data || data.length > 1400000) throw new Error("Выберите изображение меньшего размера.");
    return data;
  } finally {
    bitmap.close();
  }
}

function Editor({ item, close }: { item?: CareerEvent; close: (month?: string) => void }) {
  const { save } = useEvents();
  const [id] = useState(() => item?.id ?? crypto.randomUUID());
  const [photo, setPhoto] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [date, setDate] = useState(item?.date ?? moscowNow().date);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const values = new FormData(event.currentTarget);
    const read = (key: string) => String(values.get(key) ?? "").trim();
    const published = (event.nativeEvent as SubmitEvent).submitter?.getAttribute("value") !== "hide";
    const data: Draft = { id, version: item?.version ?? 0, title: read("title"), description: read("description"),
      date, time: read("time"), place: read("place"), url: read("url"), published, photo };
    setBusy(true);
    setError("");
    try {
      await save(data);
      close(date.slice(0, 7));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось сохранить мероприятие.");
    } finally { setBusy(false); }
  }

  return <main className="space-y-4">
    <button className="flex min-h-10 items-center gap-2 font-semibold text-brand" disabled={busy} onClick={() => close()}>
      <ArrowLeft size={18} /> К календарю
    </button>
    <h1 className="text-3xl font-bold tracking-tight">{item ? "Редактирование" : "Новое мероприятие"}</h1>
    <form className="space-y-4" onSubmit={submit}>
      <fieldset disabled={busy} className={panel + " min-w-0 text-sm font-semibold"}>
        <label className="block">Название<input name="title" className={field} required minLength={2} maxLength={120}
          placeholder="Например, День карьеры" defaultValue={item?.title}/></label>
        <div className="grid min-w-0 grid-cols-2 gap-3">
          <label className="min-w-0">Дата<input name="date" type="date" className={field} required value={date} onChange={(e) => setDate(e.target.value)} /></label>
          <label className="min-w-0">Время (МСК)<input name="time" type="time" className={field} required defaultValue={item?.time} /></label>
        </div>
        <label className="block">Где пройдёт
          <select name="place" className={field} required defaultValue={item?.place ?? ""}>
            <option value="" disabled>Выберите место</option>
            {item && !eventPlaces.includes(item.place) && <option value={item.place}>{item.place}</option>}
            {eventPlaces.map(place => <option key={place} value={place}>{place}</option>)}
          </select>
        </label>
        <label className="block">Описание<textarea name="description" className={field + " py-3"} required rows={5} minLength={3}
          placeholder="Что узнают участники и кому будет полезно" maxLength={2500} defaultValue={item?.description} /></label>
        <label className="block">Ссылка на регистрацию · по желанию<input type="url" pattern="https://.+" name="url" className={field}
          maxLength={500} placeholder="https://…" defaultValue={item?.url} /></label>
        {photo ? <img alt="Предпросмотр" src={"data:image/jpeg;base64," + photo} className="max-h-52 w-full rounded-xl object-contain"/> :
          item && photo === null && <Cover item={item}/>}
        <label className="block">Обложка · по желанию
          <input type="file" accept="image/jpeg,image/png,image/webp"
            className="mt-2 block w-full text-xs font-normal file:mr-2 file:rounded-xl file:bg-brand-soft file:p-3 file:font-semibold file:text-brand"
            onChange={async (e) => {
              const file = e.target.files?.[0];
              if (!file) return;
              e.target.value = "";
              setBusy(true); setError("");
              try { setPhoto(await prepare(file)); }
              catch (err) { setError(err instanceof Error ? err.message : "Выберите другое фото."); }
              finally { setBusy(false); }
            }}/>
        </label>
        {(photo || (item?.hasPhoto && photo === null)) && <button type="button" className="min-h-10 text-red-800" onClick={() => setPhoto("")}>Убрать обложку</button>}
      </fieldset>
      {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
      <button className={button} disabled={busy}>{busy ? "Сохраняем…" : item?.published ? "Сохранить изменения" : "Опубликовать"}</button>
      <button className="min-h-11 w-full rounded-xl border border-line font-semibold text-brand" value="hide" disabled={busy}>
        {item?.published ? "Снять с публикации" : "Сохранить черновик"}
      </button>
    </form>
  </main>;
}

export function StaffCalendar() {
  const [edit, setEdit] = useState<CareerEvent | "new">();
  const [month, setMonth] = useState(moscowNow().date.slice(0, 7));
  if (edit) return <Editor item={edit === "new" ? undefined : edit} close={(value) => {
    if (value) setMonth(value);
    setEdit(undefined); window.scrollTo(0, 0);
  }} />;
  return <main className="space-y-4">
    <h1 className="text-3xl font-bold tracking-tight">Календарь мероприятий</h1>
    <button className={button + " flex items-center justify-center gap-2"} onClick={() => setEdit("new")}><Plus size={18}/>Добавить мероприятие</button>
    <Calendar initialMonth={month} edit={(item) => { setMonth(item.date.slice(0,7)); setEdit(item); window.scrollTo(0,0); }} />
  </main>;
}
