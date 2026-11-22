import { fileURLToPath } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

// The web app only ever talks to the API. In development the dev server
// forwards /api to it, so the browser sees a single origin.
const apiTarget = process.env.API_PROXY_TARGET ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  // The PDF viewer is loaded lazily, so the dev server would find pdf.js only when a
  // preview first opens, bundle it again and serve the page a stale copy (a 504).
  optimizeDeps: { include: ["pdfjs-dist"] },
  server: {
    port: 5173,
    proxy: { "/api": { target: apiTarget, changeOrigin: true } },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    // Dates are shown in the reader's time zone; tests expect UTC on every machine.
    env: { TZ: "UTC" },
    // Browser tests in e2e/ run with Playwright against a deployed app.
    include: ["src/**/*.test.{ts,tsx}"],
    css: false,
  },
});
