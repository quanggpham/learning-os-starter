import { expect, test } from "@playwright/test";
import { Runtime } from "./runtime";

// Scenario I: the same portal and SDK work for every example domain, with no domain-specific code.
for (const [example, lesson, title, question, answer] of [
  ["history", "sourcing-1789", "Sourcing 1789 (interactive)", "q-primary", "b"],
  ["music", "major-scale", "The major scale (interactive keyboard)", "q-pattern", "a"],
] as const) {
  test(`I: ${example} lesson records graded evidence`, async ({ page }) => {
    const rt = new Runtime(example);
    await rt.start();
    try {
      await page.goto(`${rt.url}/#/lessons/${lesson}`);
      const f = page.frameLocator(`iframe[title="${title}"]`);
      if (example === "music") {
        // The checkpoint is revealed after the prediction.
        const p = f.locator('form[data-question="p-white-keys"]');
        await p.locator('input[value="different"]').check();
        await p.locator('button[type="submit"]').click();
        await expect(p.locator("[data-los-feedback]")).toHaveAttribute("data-outcome", "met");
        await f.getByRole("button", { name: "E 4", exact: true }).click();
        await f.getByRole("button", { name: "F 4", exact: true }).click();
        await expect(f.locator("#kb-readout")).toContainText("1 half step");
      }
      const form = f.locator(`form[data-question="${question}"]`);
      await form.locator(`input[value="${answer}"]`).check();
      await form.locator('button[type="submit"]').click();
      await expect(form.locator("[data-los-feedback]")).toHaveAttribute("data-outcome", "met");
      const ctx = rt.los("context", "--json", "--focus", lesson);
      expect(ctx.objective_status.some((o: any) => o.status !== "unassessed")).toBe(true);
    } finally {
      await rt.stop();
    }
  });
}
