import { defineConfig, devices } from "@playwright/test";

// E2E config. Assumes the backend is reachable (proxied via Vite) when running
// the full flow; the smoke tests that don't need the backend run anywhere.
export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  use: {
    baseURL: "http://localhost:5173",
    ...devices["Desktop Chrome"],
  },
  webServer: {
    command: "npm run dev",
    url: "http://localhost:5173",
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
  },
});
