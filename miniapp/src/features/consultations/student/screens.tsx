"use client";

import { Activity, useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { usePathname } from "next/navigation";
import { UniversityCrest } from "@/components/opening-screen";
import { StudentLink } from "@/components/student-link";
import { useStudentConsultations } from "../model/provider";
import { ProfileScreen, StudentInitials } from "./profile";
import { StudentVacancies } from "@/features/vacancies/student";
import { StudentEvents } from "@/features/events/calendar";
import { RequestForm } from "../request/form";
import { ConsultationDetail } from "./detail";
import { HomeScreen } from "./home";
import { ConsultationsScreen } from "./list";

const Letters = dynamic(() => import("@/features/letters/student"), {
  loading: () => <p role="status" className="py-4 text-muted">Открываем письма…</p>,
});

const titles: Record<string, string> = {
  "/": "Карьера РТУ МИРЭА",
  "/profile": "Профиль · Карьера РТУ МИРЭА",
  "/vacancies": "Вакансии · Карьера РТУ МИРЭА",
  "/letters": "Сопроводительное письмо · Карьера РТУ МИРЭА",
  "/events": "События · Карьера РТУ МИРЭА",
  "/request": "Новая заявка · Карьера РТУ МИРЭА",
  "/consultations": "Мои консультации · Карьера РТУ МИРЭА",
};

// All student entry points share the same screens, including direct links and Back.
export function StudentScreens() {
  const path = usePathname();
  const { profile } = useStudentConsultations();
  const name = profile.data?.fullName ?? "";
  const editing = path === "/request";
  const [keepDraft, setKeepDraft] = useState(editing);
  const [formKey, setFormKey] = useState(0);

  useEffect(() => {
    document.title = titles[path] ?? "Заявка · Карьера РТУ МИРЭА";
    if (editing) setKeepDraft(true);
  }, [path, editing]);

  return (
    <>
      {!editing && path !== "/letters" && !path.startsWith("/consultations/") && (
        <header className="student-header mb-5 flex items-center justify-between gap-3">
          <StudentLink href="/" className="flex items-center gap-2.5">
            <UniversityCrest className="h-auto w-9 rounded-md mix-blend-multiply" />
            <span className="text-[16px] leading-tight font-semibold tracking-tight">Центр карьеры
              <span className="mt-0.5 block text-[12px] font-medium tracking-wide text-muted">РТУ МИРЭА</span>
            </span>
          </StudentLink>
          {path !== "/profile" && <StudentLink href="/profile" aria-label="Профиль студента"
            className="grid size-11 shrink-0 place-items-center rounded-full border border-line bg-white text-[15px] font-semibold text-ink">
            <StudentInitials name={name}/>
          </StudentLink>}
        </header>
      )}
      {path === "/" && <HomeScreen />}
      {path === "/profile" && <ProfileScreen />}
      {path === "/vacancies" && <StudentVacancies />}
      {path === "/letters" && <Letters />}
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
