import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests",
  workers: 1,
  use: { baseURL: "http://127.0.0.1:18128", trace: "retain-on-failure" },
  webServer: {
    command: "uv run uvicorn raindance.server:app --port 18128 --no-access-log",
    url: "http://127.0.0.1:18128/api/health",
    timeout: 90000,
  },
});
