import { headers } from "next/headers";
import Script from "next/script";
import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { BottomNav } from "@/components/bottom-nav";
import { ConsultationProvider } from "@/features/consultations/model/provider";
import "./globals.css";

export const metadata: Metadata = {
  title: "Карьера РТУ МИРЭА",
  description: "Карьерные консультации для студентов РТУ МИРЭА",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#f3f5f8",
};

export default async function RootLayout({ children }: { children: ReactNode }) {
  const nonce = (await headers()).get("x-nonce") ?? undefined;
  return (
    <html lang="ru">
      <head>
        {process.env.NODE_ENV === "production" && (
          <Script nonce={nonce} src="https://telegram.org/js/telegram-web-app.js?65" strategy="beforeInteractive" />
        )}
      </head>
      <body className="font-sans antialiased">
        <ConsultationProvider>
          <div className="mx-auto min-h-dvh max-w-[30rem] px-4 pb-[calc(7rem+env(safe-area-inset-bottom))] pt-[calc(1.25rem+env(safe-area-inset-top))] sm:px-5">
            {children}
          </div>
          <BottomNav />
        </ConsultationProvider>
      </body>
    </html>
  );
}
