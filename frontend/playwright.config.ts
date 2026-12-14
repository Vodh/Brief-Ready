import { defineConfig, devices } from "@playwright/test";

// End-to-end: the real backend and frontend, with the backend limited to SAVED RESPONSES
// (LLM_PROVIDER_ORDER=fixture) so the run is deterministic and uses no API quota.
// Separate ports, so it never clashes with ./scripts/dev.sh.
const API_PORT = 8010;
const WEB_PORT = 5180;

export default defineConfig({
  testDir: "e2e",
  timeout: 60_000,
  reporter: [["list"]],
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    // The design's intro animations take about six seconds; tests check the settled screens.
    reducedMotion: "reduce",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: `.venv/bin/uvicorn backend.main:app --port ${API_PORT}`,
      cwd: "..",
      url: `http://localhost:${API_PORT}/api/health`,
      // Every test runs from one machine, so the per-IP AI limit is raised for this run only.
      // A placeholder feedback form, so the landing page's feedback section is tested too.
      env: {
        LLM_PROVIDER_ORDER: "fixture",
        RATE_LIMIT_PER_MINUTE: "200",
        FEEDBACK_FORM_URL: "https://forms.gle/e2e-placeholder",
      },
      reuseExistingServer: false,
    },
    {
      command: `npx vite --port ${WEB_PORT} --strictPort --bypass-lock`,
      url: `http://localhost:${WEB_PORT}`,
      env: { BRIEFREADY_API: `http://localhost:${API_PORT}` },
      reuseExistingServer: false,
    },
  ],
});
