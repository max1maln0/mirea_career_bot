import type { Metadata } from "next";
import { ConsultationsScreen } from "@/features/consultations/consultations-screen";

export const metadata: Metadata = { title: "Мои консультации · Карьера РТУ МИРЭА" };

export default function ConsultationsPage() {
  return <ConsultationsScreen />;
}
