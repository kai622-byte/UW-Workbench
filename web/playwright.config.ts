import { defineConfig, devices } from "@playwright/test";

// Browser tests run against a deployed app: the review link's throwaway twin on Azure
// (.github/workflows/review-link.yml), or a local stack. Set E2E_BASE_URL.
export default defineConfig({
  testDir: "./e2e",
  timeout: 90_000,
  expect: { timeout: 30_000 },
  // These projects share a mutable book. A second writer changes portfolio counts mid-read.
  workers: 1,
  retries: 1,
  reporter: [["list"], ["html", { open: "never" }]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:5173",
    // On the Azure twin, keep the trace of a test that failed its first try (a flaky one
    // included), so what it sent and got back can be read afterwards.
    trace: process.env.CI ? "retain-on-first-failure" : "off",
    screenshot: "only-on-failure",
    // An app that was asleep can take a while to answer its first request.
    navigationTimeout: 120_000,
    launchOptions: process.env.PLAYWRIGHT_CHROMIUM_PATH
      ? { executablePath: process.env.PLAYWRIGHT_CHROMIUM_PATH }
      : {},
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
      testIgnore: /(clearance-depth|brief|standing-switch|zz-score-settings)\.spec\.ts/,
    },
    // The brief's follow-ups move today three weeks on, and read what the
    // brief says on the day a follow-up is first ready: after the rest, before clearance's.
    {
      name: "follow-ups",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
      testMatch: /brief\.spec\.ts/,
      dependencies: ["chromium"],
    },
    // The switch for file status and follow-ups (depth contract 18) is the organisation's:
    // after the specs that read the Brief page, and it puts the switch back on.
    {
      name: "the switch",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
      testMatch: /standing-switch\.spec\.ts/,
      dependencies: ["follow-ups"],
    },
    // Tests that move "today" several days on run after the rest, so the
    // others never see the date jump under them.
    {
      name: "after the rest",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
      testMatch: /clearance-depth\.spec\.ts/,
      dependencies: ["the switch"],
    },
    // Approves new score settings and re-scores the open book: last of all, then reseed.
    {
      name: "the score settings",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
      testMatch: /zz-score-settings\.spec\.ts/,
      dependencies: ["after the rest"],
    },
  ],
});
