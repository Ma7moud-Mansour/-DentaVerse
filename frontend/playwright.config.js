import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  timeout: process.env.CI ? 90000 : 75000,
  use: {
    baseURL: "http://127.0.0.1:5174",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        channel:
          process.env.DENTAVERSE_BROWSER_CHANNEL ||
          (process.platform === "win32" ? "msedge" : undefined),
        launchOptions: {
          executablePath: process.env.DENTAVERSE_BROWSER_PATH,
          args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
        },
      },
    },
  ],
  webServer: [
    {
      command:
        process.platform === "win32"
          ? "..\\.venv\\Scripts\\python.exe ..\\tools\\e2e_server.py"
          : "../.venv/bin/python ../tools/e2e_server.py",
      url: "http://127.0.0.1:8001/api/health",
      reuseExistingServer: false,
      env: {
        DENTAVERSE_DB: process.env.DENTAVERSE_TEST_DB || "../data/e2e.db",
        DENTAVERSE_TCP_PORT: "8767",
        // Browser tests drive the workspace directly; the phone gate is covered by its own test.
        DENTAVERSE_PHONE_GATE: process.env.DENTAVERSE_PHONE_GATE || "0",
      },
    },
    {
      command: "npm run dev",
      url: "http://127.0.0.1:5174",
      reuseExistingServer: false,
      env: {
        DENTAVERSE_UI_PORT: "5174",
        DENTAVERSE_API_URL: "http://127.0.0.1:8001",
      },
    },
  ],
});
