"use client";

import { Activity, useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import { GraduationCap, UserRound } from "lucide-react";
import { StudentLink } from "@/components/student-link";
import { useStudentConsultations } from "../model/provider";
import { ProfileScreen } from "./profile";
import { VacancyPlaceholder } from "@/features/vacancies/placeholder";
import { StudentEvents } from "@/features/events/calendar";
import { RequestForm } from "../request/form";
import { ConsultationDetail } from "./detail";
import { HomeScreen } from "./home";
import { ConsultationsScreen } from "./list";

const titles: Record<string, string> = {
  "/": "Карьера РТУ МИРЭА",
  "/profile": "Профиль · Карьера РТУ МИРЭА",
  "/vacancies": "Вакансии · Карьера РТУ МИРЭА",
  "/events": "События · Карьера РТУ МИРЭА",
  "/request": "Новая заявка · Карьера РТУ МИРЭА",
  "/consultations": "Мои консультации · Карьера РТУ МИРЭА",
};

// All student entry points share the same screens, including direct links and Back.
export function StudentScreens() {
  const path = usePathname();
  const { firstName, profile, demo, consultations } = useStudentConsultations();
  const name = profile.data?.fullName || consultations[0]?.fullName || firstName;
  const initials = name?.trim().split(/ +/).slice(0, 2).map(part => Array.from(part)[0]).join("").toUpperCase();
  const editing = path === "/request";
  const [keepDraft, setKeepDraft] = useState(editing);
  const [formKey, setFormKey] = useState(0);

  useEffect(() => {
    document.title = titles[path] ?? "Заявка · Карьера РТУ МИРЭА";
    if (editing) setKeepDraft(true);
  }, [path, editing]);

  return (
    <>
      {!editing && !path.startsWith("/consultations/") && (
        <header className="mb-4 flex items-center justify-between gap-2">
          <StudentLink href="/" className="flex items-center gap-2 text-sm font-semibold text-brand-deep">
            <GraduationCap size={25}/>Карьера РТУ МИРЭА
          </StudentLink>
          {demo && <span className="ml-auto rounded-lg bg-attention-soft px-2 py-1 text-xs text-attention">Тест</span>}
          <StudentLink href="/profile" aria-label="Профиль студента" aria-current={path === "/profile" ? "page" : undefined}
            className="grid size-10 shrink-0 place-items-center rounded-full bg-brand text-sm font-semibold text-white aria-[current=page]:ring-3 aria-[current=page]:ring-blue-200">
            {initials || <UserRound size={19}/>}
          </StudentLink>
        </header>
      )}
      {path === "/" && <HomeScreen />}
      {path === "/profile" && <ProfileScreen />}
      {path === "/vacancies" && <VacancyPlaceholder />}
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
