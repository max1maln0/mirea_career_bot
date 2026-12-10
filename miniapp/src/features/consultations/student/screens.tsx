"use client";

import { Activity, useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { StudentEvents } from "@/features/events/calendar";
import { RequestForm } from "../request/form";
import { ConsultationDetail } from "./detail";
import { HomeScreen } from "./home";
import { ConsultationsScreen } from "./list";

const titles: Record<string, string> = {
  "/": "Карьера РТУ МИРЭА",
  "/events": "Мероприятия · Карьера РТУ МИРЭА",
  "/request": "Новая заявка · Карьера РТУ МИРЭА",
  "/consultations": "Мои консультации · Карьера РТУ МИРЭА",
};

// All student entry points share the same screens, including direct links and Back.
export function StudentScreens() {
  const path = usePathname();
  const editing = path === "/request";
  const [keepDraft, setKeepDraft] = useState(editing);
  const [formKey, setFormKey] = useState(0);

  useEffect(() => {
    document.title = titles[path] ?? "Заявка · Карьера РТУ МИРЭА";
    if (editing) setKeepDraft(true);
  }, [path, editing]);

  return (
    <>
      {path === "/" && <HomeScreen />}
      {path === "/events" && <StudentEvents />}
      {path === "/consultations" && <ConsultationsScreen />}
      {path.startsWith("/consultations/") && <ConsultationDetail key={path} id={path.slice("/consultations/".length)} />}
      {(editing || keepDraft) && (
        <Activity mode={editing ? "visible" : "hidden"}>
          <RequestForm key={formKey} onSubmitted={() => {
            setKeepDraft(false);
            setFormKey((current) => current + 1);
          }} />
        </Activity>
      )}
    </>
  );
}
