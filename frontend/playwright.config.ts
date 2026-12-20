// End-to-end test of the main flow, run against the live dev servers.
// Start them first (.\start.ps1), then:  npm run e2e
// Uses the Chrome already installed on the machine; no browser download.
import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.CERTIGUARD_WEB_URL ?? "http://localhost:5173",
    channel: "chrome",
    headless: true,
    viewport: { width: 360, height: 780 },   // R5: phone width
  },
});
