"use client";

import { TimeField } from "@/components/time-field";
import { useState, type ChangeEvent, type FormEvent } from "react";
import { useUnsavedChanges } from "@/components/unsaved-changes";
import { ConflictError } from "../consultations/api/client";
import { Switcher } from "@/components/switcher";
import { Schedule } from "../consultations/staff/schedule";
import { linkIssue, useEditorValidation } from "@/components/editor-validation";
import { eventPlaces, eventPlaceDetailLimit } from "@contracts/options.json";
import { ArrowLeft, Plus } from "lucide-react";
import { button, panel } from "../consultations/staff/styles";
import { moscowNow } from "../consultations/model/availability";
import { EventDateField } from "./date-field";
import { Calendar } from "./calendar";
import { Cover } from "./cover";
import { useEvents, type CareerEvent, type Draft } from "./store";

const field = "aria-invalid:border-red-600 aria-invalid:bg-red-50 mt-1 min-h-12 w-full min-w-0 rounded-xl border border-line bg-canvas px-3 text-base font-normal";

function original(file: File) {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1]);
    reader.onerror = reader.onabort = () => reject(new Error("Не удалось прочитать обложку."));
    reader.readAsDataURL(file);
  });
}

async function prepare(file: File) {
  if (file.size > 12 * 1024 * 1024 || !["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
    throw new Error("Выберите JPEG, PNG или WebP до 12 МБ.");
  }
  const bitmap = await createImageBitmap(file).catch(() => {
    throw new Error("Не удалось открыть изображение. Выберите другой файл.");
  });
  try {
    // Let the server encode the original once whenever it fits the upload budget.
    if (file.size <= 1_050_000 && bitmap.width * bitmap.height <= 8_000_000) {
      return { data: await original(file), type: file.type };
    }
    const canvas = document.createElement("canvas");
    const scale = Math.min(1, 1200 / Math.max(bitmap.width, bitmap.height));
    canvas.width = Math.max(1, Math.round(bitmap.width * scale));
    canvas.height = Math.max(1, Math.round(bitmap.height * scale));
    const ctx = canvas.getContext("2d")!;
    ctx.imageSmoothingQuality = "high";
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    for (const quality of [0.92, 0.82, 0.72]) {
      const data = canvas.toDataURL("image/jpeg", quality).split(",")[1];
      if (data && data.length <= 1_400_000) return { data, type: "image/jpeg" };
    }
    throw new Error("Выберите изображение меньшего размера.");
  } finally {
    bitmap.close();
  }
}

function Editor({ item, close, reopen }: {
  item?: CareerEvent; close: (month?: string) => void; reopen: (current: CareerEvent) => void;
}) {
  const { save, items, refreshConflict } = useEvents();
  const check = useEditorValidation();
  const [id] = useState(() => item?.id ?? crypto.randomUUID());
  const [photo, setPhoto] = useState<{ data: string; type: string } | null | "">(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(false);
  const current = conflict ? items.find(row => row.id === id && row.version !== item?.version) : undefined;
  const [initial] = useState(() => ({
    title: item?.title ?? "", description: item?.description ?? "", url: item?.url ?? "",
    date: item?.date ?? moscowNow().date, time: item?.time ?? "",
    place: item?.place ?? "", placeDetail: item?.placeDetail ?? "",
  }));
  const [draft, setDraft] = useState(initial);
  const { date, time, place } = draft;
  const dirty = photo !== null || (Object.keys(initial) as (keyof typeof initial)[]).some(key => draft[key] !== initial[key]);
  const leave = useUnsavedChanges(dirty, busy);
  function text(key: "title" | "description" | "url" | "placeDetail") {
    return { ...check.field(key), value: draft[key],
      onChange: (event: ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setDraft({ ...draft, [key]: event.target.value }) };
  }

  async function loadCurrent() {
    setBusy(true);
    try { await refreshConflict(id); }
    finally { setBusy(false); }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || conflict) return;
    const action = (event.nativeEvent as SubmitEvent).submitter?.getAttribute("value");
    if (action !== "publish" && action !== "hide") return;
    const published = action === "publish";
    const data: Draft = { id, version: item?.version ?? 0, title: draft.title.trim(), description: draft.description.trim(),
      date, time, place, placeDetail: draft.placeDetail.trim(), url: draft.url.trim(), published, photo: photo ? photo.data : photo };
    setError("");
    const now = moscowNow();
    const past = published && date + data.time <= now.date + now.time;
    if (!check.valid(event.currentTarget, {
      title: Array.from(data.title).length < 2 ? "Введите название от двух символов." : undefined,
      date: !date || date.length !== 10 ? "Выберите дату." :
        past && date < now.date ? "Нельзя опубликовать прошедшее событие." : undefined,
      time: !data.time ? "Укажите время начала." :
        past && date === now.date ? "Выберите время позже " + now.time + " по Москве." : undefined,
      place: !data.place ? "Выберите место из списка." : undefined,
      placeDetail: /[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]/u.test(data.placeDetail ?? "") ? "Укажите место одной строкой." : undefined,
      description: Array.from(data.description).length < 3 ? "Добавьте описание от трёх символов." : undefined,
      url: linkIssue(data.url),
    })) return;
    setBusy(true);
    try {
      await save(data);
      close(date.slice(0, 7));
    } catch (err) {
      if (err instanceof ConflictError) {
        setConflict(true);
        await refreshConflict(id);
      } else setError(err instanceof Error ? err.message : "Не удалось сохранить мероприятие.");
    } finally { setBusy(false); }
  }

  return <main className="space-y-4">
    <button className="flex min-h-10 items-center gap-2 font-semibold text-brand" disabled={busy}
      onClick={() => leave(() => close(current?.date.slice(0, 7)))}>
      <ArrowLeft size={18} /> К календарю
    </button>
    <h1 className="text-3xl font-bold tracking-tight">{item ? "Редактирование" : "Новое мероприятие"}</h1>
    <form className="space-y-4" noValidate onSubmit={submit}
      onKeyDown={e => {
        if (e.key === "Enter" && e.target instanceof HTMLInputElement && e.target.type !== "file") e.preventDefault();
      }}>
      <fieldset disabled={busy} className={panel + " min-w-0 text-sm font-semibold"}>
        <label className="block">Название<input {...text("title")} className={field} required minLength={2} maxLength={120}
          placeholder="Например, День карьеры"/>{check.hint("title")}</label>
        <div className="grid min-w-0 min-[390px]:grid-cols-[1.15fr_1fr] gap-3">
          <div className="min-w-0">Дата
            <EventDateField {...check.field("date", time ? "time" : undefined)} value={date} onChange={date => setDraft({ ...draft, date })}/>
            {check.hint("date")}
          </div>
          <div className="min-w-0">Время (МСК)
            <TimeField {...check.field("time")} label="Начало мероприятия · МСК" value={time} onChange={time => setDraft({ ...draft, time })}/>
            {check.hint("time")}
          </div>
        </div>
        <div className="space-y-3">
          <label className="block">Где пройдёт
            <select {...check.field("place", "placeDetail")} className={field} required value={place}
              onChange={event => {
                const place = event.target.value;
                setDraft({ ...draft, place, placeDetail: initial.place === place ? initial.placeDetail : "" });
              }}>
              <option value="" disabled>Выберите адрес или онлайн</option>
              {item && !eventPlaces.includes(item.place) && <option value={item.place}>{item.place}</option>}
              {eventPlaces.map(address => <option key={address} value={address}>{address}</option>)}
            </select>{check.hint("place")}
          </label>
          {place && place !== "Онлайн" && <label className="block">
            <span className="flex flex-wrap items-baseline justify-between gap-x-2">
              Точное место <span className="text-xs font-normal text-muted">Необязательно</span>
            </span>
            <input {...text("placeDetail")} className={field} maxLength={eventPlaceDetailLimit}
              placeholder="Главный холл, 1-й этаж"/>
            {check.hint("placeDetail")}
          </label>}
        </div>
        <label className="block">Описание<textarea {...text("description")} className={field + " py-3"} required rows={5} minLength={3}
          placeholder="Что узнают участники и кому будет полезно" maxLength={2500}/>{check.hint("description")}</label>
        <label className="block">Ссылка на регистрацию · по желанию<input type="url" pattern="https://.+" {...text("url")} className={field}
          maxLength={500} placeholder="https://…"/>{check.hint("url")}</label>
        {photo ? <img alt="Предпросмотр" src={"data:" + photo.type + ";base64," + photo.data} className="max-h-52 w-full rounded-xl object-contain"/> :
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
        {(photo || (item?.hasPhoto && photo === null)) && <button type="button" className="min-h-10 text-red-800" onClick={() => setPhoto(item?.hasPhoto ? "" : null)}>Убрать обложку</button>}
      </fieldset>
      {error && <p role="alert" className="text-sm text-red-800">{error}</p>}
      {conflict ? <>
        <p role="alert" className="text-sm text-red-800">Мероприятие изменилось в другом окне. Ваши правки остались в форме.
          {!current && !busy && " Не удалось загрузить актуальную версию."}</p>
        <button type="button" className={button} disabled={busy} onClick={() => current ? leave(() => reopen(current)) : void loadCurrent()}>
          {busy ? "Обновляем…" : current ? "Открыть актуальную версию" : "Повторить обновление"}
        </button>
      </> : <>
        <button className={button} value="publish" disabled={busy}>{busy ? "Сохраняем…" : item?.published ? "Сохранить изменения" : "Опубликовать"}</button>
        <button className="min-h-11 w-full rounded-xl border border-line font-semibold text-brand" value="hide" disabled={busy}>
          {item?.published ? "Снять с публикации" : "Сохранить черновик"}
        </button>
      </>}
    </form>
  </main>;
}

export function StaffCalendar() {
  const [schedule, setSchedule] = useState(false);
  const [edit, setEdit] = useState<CareerEvent | "new">();
  const [month, setMonth] = useState(moscowNow().date.slice(0, 7));
  if (edit) return <Editor key={edit === "new" ? "new" : edit.id + ":" + edit.version}
    item={edit === "new" ? undefined : edit} reopen={current => {
      setMonth(current.date.slice(0, 7)); setEdit(current); window.scrollTo(0, 0);
    }} close={(value) => {
    if (value) setMonth(value);
    setEdit(undefined); window.scrollTo(0, 0);
  }} />;
  return <main className="space-y-4">
    <h1 className="text-3xl font-bold tracking-tight">Календарь</h1>
    <Switcher labels={["Мероприятия", "Приём"]} second={schedule} change={setSchedule}/>
    {schedule ? <Schedule/> : <>
      <button className={button + " flex items-center justify-center gap-2"} onClick={() => setEdit("new")}><Plus size={18}/>Добавить мероприятие</button>
      <Calendar initialMonth={month} edit={(item) => { setMonth(item.date.slice(0,7)); setEdit(item); window.scrollTo(0,0); }} />
    </>}
  </main>;
}
