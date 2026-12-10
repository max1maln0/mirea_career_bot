import path from "node:path";
import type { NextConfig } from "next";

const config: NextConfig = {
  turbopack: { root: path.resolve(process.cwd(), "..") },
  poweredByHeader: false,
  images: { unoptimized: true },
  async headers() {
    return [{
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
