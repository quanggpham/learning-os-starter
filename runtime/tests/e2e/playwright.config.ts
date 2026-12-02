import { defineConfig, devices } from "@playwright/test";

// Each spec starts its own `los serve` on a fresh temporary workspace (see runtime.ts),
// so tests can restart the runtime and simulate it going away.
export default defineConfig({
  testDir: import.meta.dirname,
  fullyParallel: false,
  workers: 1,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: [["list"]],
  use: { ...devices["Desktop Chrome"], trace: "retain-on-failure" },
});
