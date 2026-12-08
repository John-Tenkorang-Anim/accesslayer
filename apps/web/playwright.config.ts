import { defineConfig } from "@playwright/test";

/**
 * End-to-end + automated accessibility tests.
 * Starts a throwaway API (own data folder) and the web app, then drives Chromium.
 *
 *   npm run test:e2e
 *
 * Automated checks catch only part of accessibility problems; see
 * docs/accessibility/README.md for the manual VoiceOver/NVDA/keyboard checklist.
 */

const API_PORT = 8100;
const WEB_PORT = 3100;
const CI = Boolean(process.env.CI);

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command: `.venv/bin/uvicorn accesslayer.api.app:app --port ${API_PORT}`,
      cwd: "../../services/api",
      url: `http://localhost:${API_PORT}/health`,
      reuseExistingServer: false,
      env: {
        ACCESSLAYER_DATA_DIR: "../../apps/web/test-results/e2e-data",
        ACCESSLAYER_CORS_ORIGINS: `["http://localhost:${WEB_PORT}"]`,
        ACCESSLAYER_MODEL_PROVIDER: "none",
      },
    },
    {
      // CI tests the production build (`npm run build` with API_URL set to the
      // test API), so no page is compiled during a test. Locally, a dev server
      // with its own build folder, beside `make dev`.
      command: CI ? `npx next start --port ${WEB_PORT}` : `npx next dev --port ${WEB_PORT}`,
      url: `http://localhost:${WEB_PORT}`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        API_URL: `http://localhost:${API_PORT}`,
        NEXT_DIST_DIR: CI ? (process.env.NEXT_DIST_DIR ?? ".next") : ".next-e2e",
        NEXT_TELEMETRY_DISABLED: "1",
      },
    },
  ],
});
