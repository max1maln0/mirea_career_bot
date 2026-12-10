import type { Metadata } from "next";
import { ConsultationsScreen } from "@/features/consultations/student/list";

export const metadata: Metadata = { title: "Мои консультации · Карьера РТУ МИРЭА" };

export default function ConsultationsPage() {
  return <ConsultationsScreen />;
}
