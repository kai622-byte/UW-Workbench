import { defineConfig } from "@playwright/test";

const external = process.env.E2E_BASE_URL;
export default defineConfig({
  testDir: ".",
  outputDir: "../test-results/recorded-summary",
  testMatch: "summary.spec.ts",
  use: { baseURL: external ?? "http://127.0.0.1:5173" },
  webServer: external ? undefined : [
    {
      command: "uv run uvicorn app.main:app --port 8000",
      cwd: "../../api",
      url: "http://127.0.0.1:8000/api/health",
    },
    {
      command: "pnpm dev --host 127.0.0.1 --strictPort",
      cwd: "..",
      url: "http://127.0.0.1:5173",
      env: { API_PROXY_TARGET: "http://127.0.0.1:8000" },
    },
  ],
});
