import { readFileSync } from "node:fs";
import { resolve } from "node:path";

// Keep the crest in one immutable stylesheet, available on the first paint.
const crest = resolve("src/components/mirea-crest.webp");
const inlineCrest = {
  postcssPlugin: "inline-university-crest",
  Declaration: {
    "background-image"(decl, { result }) {
      if (decl.value !== 'url("./mirea-crest.webp")') return;
      result.messages.push({ type: "dependency", plugin: "inline-university-crest", file: crest });
      decl.value = "url(data:image/webp;base64," + readFileSync(crest, "base64") + ")";
    },
  },
};

export default {
  plugins: ["@tailwindcss/postcss", inlineCrest],
};
