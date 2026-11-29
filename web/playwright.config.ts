import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "./tests",
  testMatch: "*.spec.ts",
  fullyParallel: false,
  workers: 1,
  reporter: "list",
  outputDir: "/tmp/basketready-ui-test-results",
  use: {
    baseURL: "http://127.0.0.1:5178",
    colorScheme: "light",
    locale: "en-US",
    launchOptions: process.env.BR_CHROMIUM
      ? { executablePath: process.env.BR_CHROMIUM }
      : {},
  },
  webServer: {
    command: "npm run dev:fixtures",
    url: "http://127.0.0.1:5178",
    reuseExistingServer: true,
  },
});
