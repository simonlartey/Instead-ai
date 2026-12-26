import { defineConfig, devices } from "@playwright/test";

const signedIn = { testMatch: /people\.setup\.js/, name: "sign in" };

export default defineConfig({
  testDir: "tests",
  outputDir: "results",
  // The offers of one shop belong to all tests, so they take turns.
  workers: 1,
  retries: 0,
  timeout: 30_000,
  expect: { timeout: 10_000 },
  forbidOnly: Boolean(process.env.CI),
  reporter: [["list"]],
  use: {
    actionTimeout: 10_000,
    baseURL: process.env.INSTEAD_URL ?? "http://localhost:8000",
    trace: process.env.CI ? "retain-on-failure" : "off",
    screenshot: "only-on-failure",
    // Buttons that move would make pictures and clicks differ.
    contextOptions: { reducedMotion: "reduce" },
  },
  projects: [
    signedIn,
    {
      name: "laptop",
      dependencies: [signedIn.name],
      use: { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 860 } },
    },
    {
      name: "phone",
      dependencies: [signedIn.name],
      use: { ...devices["Pixel 7"], viewport: { width: 390, height: 844 } },
    },
  ],
});
