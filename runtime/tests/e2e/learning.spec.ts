import { cpSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { expect, type Page, test } from "@playwright/test";
import { portalApi, Runtime } from "./runtime";

const LESSON = "#/lessons/network-isolation";
const frame = (page: Page) => page.frameLocator('iframe[title="Network isolation (interactive)"]');

async function answerLocalhost(page: Page, choice: string) {
  const form = frame(page).locator('form[data-question="q-localhost"]');
  await form.locator(`input[value="${choice}"]`).check();
  await form.locator('button[type="submit"]').click();
  return form.locator("[data-los-feedback]");
}

test.describe.serial("learning flow on a real runtime", () => {
  const rt = new Runtime("devops");
  test.beforeAll(() => rt.start());
  test.afterAll(() => rt.stop());

  test("A: full lesson session, agent evaluation, progress updates", async ({ page }) => {
    await page.goto(rt.url);
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Network isolation");
    await page.getByRole("link", { name: "Open" }).click();

    // Interactive lesson inside the sandbox: wrong answer, then right answer.
    let fb = await answerLocalhost(page, "b");
    await expect(fb).toHaveAttribute("data-outcome", "not_met");
    fb = await answerLocalhost(page, "c");
    await expect(fb).toHaveAttribute("data-outcome", "met");

    // Feynman explanation goes to pending evaluation.
    const feynman = frame(page).locator('form[data-question="f-namespace"]');
    await feynman.locator("textarea").fill("Each container has its own network stack, so localhost is the container itself, not the host.");
    await feynman.locator('button[type="submit"]').click();
    await expect(feynman.locator("[data-los-feedback]")).toContainText(/evaluated/i);

    await page.getByRole("button", { name: "Finish session" }).click();
    await expect(page.getByRole("status").filter({ hasText: "wait for evaluation" })).toBeVisible();

    // The agent (here: the CLI) evaluates the pending explanation and records a misconception.
    const pending = rt.los("pending");
    expect(pending).toHaveLength(1);
    rt.los("evaluate", pending[0].evaluation.id, "--outcome", "partially_met",
      "--rationale", "Explains localhost but not what else is isolated.", "--evaluator", "e2e-examiner",
      "--feedback", "Good start: also say what else the namespace isolates.",
      "--misconception", JSON.stringify({ description: "Only localhost is isolated, not ports or interfaces", correction: "Interfaces, routes and ports are all per namespace", severity: "medium" }));

    await page.goto(`${rt.url}/#/`);
    await expect(page.getByText("Only localhost is isolated").first()).toBeVisible(); // scenario D: misconception surfaced
    await page.goto(`${rt.url}/#/curriculum`);
    await expect(page.getByText("Developing").first()).toBeVisible();
  });

  test("B: state survives a runtime restart and the lesson resumes", async ({ page }) => {
    await page.goto(`${rt.url}/${LESSON}`);
    await expect(frame(page).locator(".los-status")).toContainText(/saved/i);
    await rt.stop();
    await rt.start();
    await page.goto(`${rt.url}/#/analytics`);
    await expect(page.getByRole("heading", { name: "Objectives by status" })).toBeVisible();
    const evals = await portalApi(page, "/api/evaluations?status=final");
    expect(evals.body.length).toBeGreaterThanOrEqual(3);
    await page.goto(`${rt.url}/${LESSON}`);
    await expect(page.getByText(/Resumed your session/)).toBeVisible();
  });

  test("C: an agent can continue from the context builder alone", async () => {
    const ctx = rt.los("context", "--json", "--focus", "network-isolation");
    expect(ctx.focus.lesson.id).toBe("network-isolation");
    expect(ctx.objective_status.find((o: any) => o.id === "understand-isolation").status).toBe("developing");
    expect(ctx.open_misconceptions[0].description).toContain("Only localhost");
    expect(ctx.recommendations.length).toBeGreaterThan(0);
  });

  test("E: duplicate deliveries are stored once", async ({ page }) => {
    await page.goto(rt.url);
    const s = await portalApi(page, "/api/sessions", { method: "POST", json: { kind: "lesson", lesson_id: "network-isolation" } });
    const ev = { schema_version: 1, event_id: "e2e-duplicate-0001", event_type: "quiz_answered", session_id: s.body.id,
      question_id: "q-two-port-80", occurred_at: new Date().toISOString(), payload: { answer: true } };
    const first = await portalApi(page, "/api/events", { method: "POST", json: { events: [ev] } });
    const again = await portalApi(page, "/api/events", { method: "POST", json: { events: [ev, ev] } });
    expect(first.body.results[0].status).toBe("accepted");
    expect(again.body.results.map((r: any) => r.status)).toEqual(["duplicate", "duplicate"]);
    const responses = await portalApi(page, "/api/responses?item_id=q-two-port-80");
    expect(responses.body.filter((r: any) => r.session_id === s.body.id)).toHaveLength(1);
    const conflict = await portalApi(page, "/api/events", { method: "POST", json: { events: [{ ...ev, payload: { answer: false } }] } });
    expect(conflict.body.results[0].status).toBe("conflict");
  });

  test("F: new content added by an agent is discovered without a restart", async ({ page }) => {
    const src = resolve(import.meta.dirname, "../../examples/history/learning/01-sourcing-1789");
    const dst = join(rt.workspace, "learning", "03-sourcing");
    mkdirSync(dst, { recursive: true });
    cpSync(src, dst, { recursive: true });
    writeFileSync(join(dst, "manifest.yaml"), readFileSync(join(src, "manifest.yaml"), "utf-8").replace("module: sourcing\n", ""));
    await page.goto(`${rt.url}/#/lessons`);
    await expect(page.getByRole("link", { name: "Sourcing a document from 1789" })).toBeVisible();
  });

  test("G: answers given while the runtime is unreachable are kept and delivered later", async ({ page }) => {
    await page.goto(`${rt.url}/${LESSON}`);
    await expect(frame(page).locator(".los-status")).toContainText(/saved/i);
    await page.route("**/api/events", (route) => route.abort());
    const fb = await answerLocalhost(page, "c");
    await expect(fb).toContainText(/sync/i);
    await expect(page.getByText(/waiting to reach the runtime/)).toBeVisible();
    await page.unroute("**/api/events");
    await page.getByRole("button", { name: "Retry now" }).click();
    await expect(page.getByText(/waiting to reach the runtime/)).toBeHidden();
    const responses = await portalApi(page, "/api/responses?item_id=q-localhost");
    expect(responses.body.filter((r: any) => r.response === "c").length).toBeGreaterThanOrEqual(2);
  });
});
