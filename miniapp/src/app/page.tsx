import { HomeScreen } from "@/features/consultations/home-screen";
import { demoConsultations } from "@/features/consultations/demo-data";

export default function Page() {
  return <HomeScreen consultations={demoConsultations} />;
}
