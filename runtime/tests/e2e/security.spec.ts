import { expect, test } from "@playwright/test";
import { portalApi, Runtime } from "./runtime";

test.describe.serial("H: lesson isolation", () => {
  const rt = new Runtime("devops");
  test.beforeAll(() => rt.start());
  test.afterAll(() => rt.stop());

  test("a lesson cannot reach the API, the portal DOM or forge events", async ({ page }) => {
    await page.goto(`${rt.url}/#/lessons/network-isolation`);
    const el = page.locator('iframe[title="Network isolation (interactive)"]');
    await expect(page.frameLocator('iframe[title="Network isolation (interactive)"]').locator(".los-status")).toContainText(/saved/i);
    const frame = (await el.elementHandle())!.contentFrame();
    const f = (await frame)!;

    const probe = await f.evaluate(async () => {
      const out: Record<string, string> = {};
      try { await fetch("/api/overview"); out.fetch = "allowed"; } catch { out.fetch = "blocked"; }
      try { out.parent = String(window.parent.document.title); } catch { out.parent = "blocked"; }
      try { localStorage.setItem("x", "1"); out.storage = "allowed"; } catch { out.storage = "blocked"; }
      try { out.cookie = document.cookie; } catch { out.cookie = "blocked"; }
      out.origin = String(window.origin);
      // A forged message with a guessed nonce and a portal-only event type.
      window.parent.postMessage({ los: 1, nonce: "guess", id: "x", method: "event", params: { event_type: "quiz_answered", question_id: "q-localhost", payload: { answer: "c" } } }, "*");
      window.parent.postMessage({ los: 1, nonce: "guess", id: "y", method: "event", params: { event_type: "assessment_submitted", payload: { attempt_id: "A" } } }, "*");
      return out;
    });
    expect(probe.fetch).toBe("blocked");
    expect(probe.parent).toBe("blocked");
    expect(probe.storage).toBe("blocked");
    expect(probe.origin).toBe("null");

    await page.waitForTimeout(500);
    const responses = await portalApi(page, "/api/responses?item_id=q-localhost");
    expect(responses.body).toHaveLength(0);
  });

  test("the API refuses requests without the portal token or from other origins", async ({ request }) => {
    expect((await request.get(`${rt.url}/api/overview`)).status()).toBe(401);
    const forged = await request.post(`${rt.url}/api/events`, { headers: { Origin: "https://evil.example" }, data: { events: [] } });
    expect(forged.status()).toBe(403);
    const art = await request.get(`${rt.url}/artifacts/not-a-capability/network-isolation/lesson.html`);
    expect(art.status()).toBe(404);
  });
});
