import type { Metadata } from "next";
import { ConsultationDetail } from "@/features/consultations/consultation-detail";

export const metadata: Metadata = { title: "Заявка · Карьера РТУ МИРЭА" };

export default async function ConsultationPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ConsultationDetail id={id} />;
}
