import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  reporter: "line",
  use: { baseURL: "http://127.0.0.1:3120", browserName: "chromium", channel: "chrome", screenshot: "only-on-failure" },
  webServer: { command: "npm run dev", url: "http://127.0.0.1:3120/app/", reuseExistingServer: true },
});
