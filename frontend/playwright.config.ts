import { defineConfig } from "@playwright/test";
import path from "node:path";

const repositoryRoot = path.resolve(__dirname, "..");
const testDatabase = path.resolve(__dirname, "test-results", `demo-flow-${process.pid}.sqlite3`);
const reuseExistingServer = process.env.PLAYWRIGHT_REUSE_SERVERS === "1";

export default defineConfig({
  testDir: "./tests",
  fullyParallel: false,
  // Every spec shares one backend and one SQLite database, and some of them reset
  // the demo. Separate files would otherwise run across workers and wipe state out
  // from under each other.
  workers: 1,
  retries: 0,
  expect: { timeout: 15_000 },
  timeout: 90_000,
  reporter: "line",
  use: {
    baseURL: "http://127.0.0.1:3000",
    trace: "retain-on-failure"
  },
  webServer: [
    {
      command: "node scripts/python.mjs -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000",
      cwd: repositoryRoot,
      env: {
        DATABASE_PATH: testDatabase,
        ANTHROPIC_API_KEY: "",
        SIMULATOR_RESPONSE_DELAY_MS: "0",
      },
      url: "http://127.0.0.1:8000/health",
      reuseExistingServer,
      timeout: 120_000
    },
    {
      command: "npm run dev -- --hostname 127.0.0.1 --port 3000",
      cwd: __dirname,
      url: "http://127.0.0.1:3000",
      reuseExistingServer,
      timeout: 120_000
    }
  ],
  projects: [
    {
      name: "chromium",
      use: { browserName: "chromium" }
    }
  ]
});
