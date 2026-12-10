import type { Metadata } from "next";
import { RequestForm } from "@/features/consultations/request-form";

export const metadata: Metadata = {
  title: "Новая заявка · Карьера РТУ МИРЭА",
};

export default function RequestPage() {
  return <RequestForm />;
}
