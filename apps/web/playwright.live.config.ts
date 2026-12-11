import { defineConfig } from "@playwright/test";
const baseURL = "http://127.0.0.1:3322";
export default defineConfig({
  testDir: "./tests/live", workers: 1,
  use: { baseURL, channel: process.env.PLAYWRIGHT_CHANNEL, trace: "off" },
  webServer: { command: "npm run start -- --hostname 127.0.0.1 --port 3322", url: baseURL,
    env: { CAFE_FINDER_API_ORIGIN: "http://127.0.0.1:8322", CAFE_FINDER_WEB_ORIGIN: baseURL } },
});
