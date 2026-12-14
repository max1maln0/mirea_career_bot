import { headers } from "next/headers";
import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { BottomNav } from "@/components/bottom-nav";
import { ConsultationProvider } from "@/features/consultations/model/provider";
import "./globals.css";

// Start the first inbox request as soon as the SDK is available, even if the
// rest of the streamed page hasn't arrived. Only signal ready after the splash.
const startTelegram = `
(() => {
  const script = document.getElementById("telegram-sdk");
  const sdk = new Promise(resolve => {
    if (window.Telegram?.WebApp || !script) return resolve();
    const done = () => { clearTimeout(timer); resolve(); };
    const timer = setTimeout(done, 10000);
    script.addEventListener("load", done, { once: true });
    script.addEventListener("error", done, { once: true });
  });
  window.careerStartup = sdk.then(async () => {
    const app = window.Telegram?.WebApp;
    if (!app) return;
    if (!app.initData || document.hidden) return;
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 12000);
    try {
      return await fetch("/api/consultations", {
        headers: { "X-Mini-App": "1", "X-Telegram-Init-Data": app.initData },
        cache: "no-store", mode: "same-origin", redirect: "error", signal: controller.signal
      });
    } finally { clearTimeout(timer); }
  }).catch(() => undefined);
})();`;

const showSplash = `
(() => {
  const ready = () => window.Telegram?.WebApp?.ready();
  if (window.Telegram?.WebApp) ready();
  else document.getElementById("telegram-sdk")?.addEventListener("load", ready, { once: true });
})();`;

export const metadata: Metadata = {
  title: "Карьера РТУ МИРЭА",
  description: "Карьерные консультации для студентов РТУ МИРЭА",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#f5f7fb",
};

export default async function RootLayout({ children }: { children: ReactNode }) {
  const nonce = (await headers()).get("x-nonce") ?? undefined;
  return (
    <html lang="ru">
      <head>
        {process.env.NODE_ENV === "production" && (
          <>
            <script id="telegram-sdk" nonce={nonce} src="https://telegram.org/js/telegram-web-app.js?65" async />
            <script nonce={nonce} dangerouslySetInnerHTML={{ __html: startTelegram }} />
          </>
        )}
      </head>
      <body className="font-sans antialiased">
        <ConsultationProvider>
          <div className="mx-auto min-h-dvh max-w-[30rem] px-4 pb-[calc(6rem+env(safe-area-inset-bottom))] pt-[calc(1rem+env(safe-area-inset-top))] sm:px-5">
            {children}
          </div>
          <BottomNav />
        </ConsultationProvider>
        {process.env.NODE_ENV === "production" && (
          <script nonce={nonce} dangerouslySetInnerHTML={{ __html: showSplash }} />
        )}
      </body>
    </html>
  );
}
