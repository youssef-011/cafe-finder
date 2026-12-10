import { defineConfig } from "@playwright/test";

const baseURL = "http://127.0.0.1:3219";

export default defineConfig({
  testDir: "./tests/browser",
  forbidOnly: Boolean(process.env.CI),
  use: { baseURL, channel: process.env.PLAYWRIGHT_CHANNEL, trace: "retain-on-failure" },
  webServer: {
    command: "npm run start -- --hostname 127.0.0.1 --port 3219",
    url: baseURL,
    env: { CAFE_FINDER_WEB_ORIGIN: baseURL, CAFE_FINDER_API_ORIGIN: "http://127.0.0.1:1" },
  },
});
