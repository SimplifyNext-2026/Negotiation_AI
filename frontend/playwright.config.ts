import { defineConfig } from "@playwright/test";
import path from "node:path";

const repositoryRoot = path.resolve(__dirname, "..");
const testDatabase = path.resolve(__dirname, "test-results", `demo-flow-${process.pid}.sqlite3`);

export default defineConfig({
  testDir: "./tests",
  fullyParallel: false,
  retries: 0,
  reporter: "line",
  use: {
    baseURL: "http://127.0.0.1:3000",
    trace: "retain-on-failure"
  },
  webServer: [
    {
      command: ".venv/bin/python -B -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000",
      cwd: repositoryRoot,
      env: {
        DATABASE_PATH: testDatabase,
        MESSAGING_MODE: "simulator"
      },
      url: "http://127.0.0.1:8000/health",
      reuseExistingServer: false,
      timeout: 120_000
    },
    {
      command: "npm run dev -- --hostname 127.0.0.1 --port 3000",
      cwd: __dirname,
      url: "http://127.0.0.1:3000",
      reuseExistingServer: false,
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
