import { readFileSync } from "node:fs";
import path from "node:path";
import type { NextConfig } from "next";

const config: NextConfig = {
  turbopack: { root: path.resolve(process.cwd(), "..") },
  poweredByHeader: false,
  images: { unoptimized: true },
  // Inline the small public crest in the initial HTML, even before hydration.
  env: {
    MIREA_CREST_SRC: "data:image/webp;base64," +
      readFileSync(path.resolve("src/components/mirea-crest.webp"), "base64"),
  },
  async headers() {
    return [{
      source: "/team/:path*",
      headers: [{ key: "Cache-Control", value: "public, max-age=86400" }],
    }, {
      source: "/:path*",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "no-referrer" },
        { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        { key: "X-DNS-Prefetch-Control", value: "off" },
        { key: "Content-Security-Policy", value: "base-uri 'none'; object-src 'none'; form-action 'self'; frame-ancestors 'self' https://web.telegram.org https://*.web.telegram.org" },
      ],
    }];
  },
  devIndicators: false,
  agentRules: false,
  experimental: { agentUpgrade: false },
};

export default config;
