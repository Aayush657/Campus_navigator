import { defineConfig, devices } from '@playwright/test'

/**
 * End-to-end test: a real browser against the real backend and database.
 *   npx playwright test      (needs PostgreSQL from docker-compose.dev.yml and the backend's Python on PATH)
 * The backend starts on a fresh copy of the test database, so every run begins from the same state.
 */
const API_PORT = 8766
const WEB_PORT = 5392
const DATABASE_URL = process.env.E2E_DATABASE_URL ?? 'postgresql+psycopg://navigator:navigator-dev-password@127.0.0.1:5433/navigator_test'

export const ADMIN = { email: 'e2e-admin@example.com', password: 'e2e-admin-pass-1' }

export default defineConfig({
  testDir: 'e2e',
  testMatch: '*.e2e.ts', // not *.test.ts, which Vitest runs
  timeout: 90_000,
  workers: 1, // the tests share one database
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? 'github' : 'list',
  use: { baseURL: `http://127.0.0.1:${WEB_PORT}`, trace: 'retain-on-failure' },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'] } },
    { name: 'phone', use: { ...devices['Pixel 7'] } }, // small screen with touch: the layout most students use
  ],
  webServer: [
    {
      cwd: '../backend',
      command: `python -m alembic downgrade base && python -m alembic upgrade head && python -m app.cli seed && python -m uvicorn app.main:create_app --factory --port ${API_PORT}`,
      url: `http://127.0.0.1:${API_PORT}/api/v1/health`,
      env: {
        DATABASE_URL,
        JWT_SECRET: 'e2e-only-secret-not-used-anywhere-else-0123456789',
        ADMIN_EMAIL: ADMIN.email,
        ADMIN_PASSWORD: ADMIN.password,
        LOGIN_RATE_LIMIT: '100',
      },
      timeout: 120_000,
      reuseExistingServer: false,
    },
    {
      command: `npm run dev -- --host 127.0.0.1 --port ${WEB_PORT} --strictPort --bypass-lock`,
      url: `http://127.0.0.1:${WEB_PORT}`,
      env: { VITE_API_PROXY: `http://127.0.0.1:${API_PORT}` },
      timeout: 120_000,
      reuseExistingServer: false,
    },
  ],
})
