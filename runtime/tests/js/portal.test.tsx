import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../../portal/src/App";
import { ItemCard } from "../../portal/src/Item";
import { conceptStatus, WhyThisPlan } from "../../portal/src/pages/Curriculum";
import { applyTheme } from "../../portal/src/pages/Settings";
import { Markdown, StatusBadge } from "../../portal/src/ui";

const overview = {
  learner: { goals: [{ id: "g", description: "Debug container networking", status: "active" }] },
  current_module: null,
  recommendations: [{ kind: "start_lesson", title: "Start: Network isolation", reason: "No prerequisites.", evidence: [], target: { type: "lesson", id: "network-isolation" } }],
  progress: [], attention: [], open_misconceptions: [], reviews_due: 2, reviews_next_7_days: 3,
  recent_sessions: [], recent_evaluations: [], pending_evaluations: 0,
};

function mockApi(routes: Record<string, unknown>, status = 200) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const path = String(input).split("?")[0];
    const body = routes[path];
    if (body === undefined) return new Response(JSON.stringify({ detail: "not found" }), { status: 404, headers: { "content-type": "application/json" } });
    return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
  });
}

beforeEach(() => { location.hash = "#/"; });
afterEach(() => { cleanup(); vi.restoreAllMocks(); });

describe("portal", () => {
  it("opens with the next step, its reason and goals", async () => {
    mockApi({ "/api/overview": overview });
    render(<App />);
    expect(await screen.findByRole("heading", { level: 1, name: "Start: Network isolation" })).toBeTruthy();
    expect(screen.getByText("No prerequisites.")).toBeTruthy();
    expect(screen.getByText(/Debug container networking/)).toBeTruthy();
    expect(screen.getByRole("link", { name: "Open" }).getAttribute("href")).toBe("#/lessons/network-isolation");
  });

  it("navigates between modules and marks the current page", async () => {
    mockApi({ "/api/overview": overview, "/api/knowledge": { concepts: [], relationships: [], notes: [], sources: [], misconceptions: [] } });
    render(<App />);
    await screen.findByRole("heading", { level: 1 });
    await act(async () => { location.hash = "#/knowledge"; window.dispatchEvent(new HashChangeEvent("hashchange")); });
    expect(await screen.findByRole("heading", { level: 1, name: "Knowledge" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Knowledge" }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByText("No notes yet.")).toBeTruthy();
  });

  it("shows a clear message when the runtime is not reachable", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("fetch failed"));
    render(<App />);
    expect((await screen.findByRole("alert")).textContent).toMatch(/los serve/);
  });

  it("shows server errors with a retry", async () => {
    mockApi({});
    location.hash = "#/lessons/missing";
    render(<App />);
    expect((await screen.findByRole("alert")).textContent).toMatch(/not found/);
    expect(screen.getByRole("button", { name: "Try again" })).toBeTruthy();
  });

  it("shows status with a symbol and a word, never colour alone", () => {
    render(<StatusBadge status="demonstrated_independently" />);
    expect(screen.getByText("Independent").textContent).toContain("★");
  });

  it("summarises a concept by its weakest objective", () => {
    expect(conceptStatus([])).toBe("unassessed");
    expect(conceptStatus(["demonstrated", "developing"])).toBe("developing");
    expect(conceptStatus(["demonstrated_independently", "demonstrated"])).toBe("demonstrated");
    expect(conceptStatus(["demonstrated_independently"])).toBe("demonstrated_independently");
  });

  it("explains the plan from the learner's requirements and flags a stale plan", () => {
    const plan = {
      requirements: { version: 2, goals: ["Run my app in containers"], non_goals: ["Kubernetes"], success_criteria: [], open_questions: [] },
      built_from: 1, excluded: [{ topic: "Troubleshooting", reason: "Not needed yet" }], modules: {},
    };
    render(<WhyThisPlan plan={plan} />);
    expect(screen.getByText("Run my app in containers")).toBeTruthy();
    expect(screen.getByText("Kubernetes")).toBeTruthy();
    expect(screen.getByText(/Troubleshooting/).textContent).toContain("Not needed yet");
    expect(screen.getByRole("status").textContent).toContain("requirements changed");
    cleanup();
    const { container } = render(<WhyThisPlan plan={{ requirements: null, built_from: null, excluded: [], modules: {} }} />);
    expect(container.textContent).toBe("");
  });

  it("renders markdown notes without raw HTML", () => {
    const { container } = render(<Markdown source={'# Title\n\n<img src=x onerror="alert(1)">'} />);
    expect(container.querySelector("h1")?.textContent).toBe("Title");
    expect(container.querySelector("img")).toBeNull();
  });

  it("applies and clears the theme", () => {
    applyTheme("dark");
    expect(document.documentElement.dataset.theme).toBe("dark");
    applyTheme("system");
    expect(document.documentElement.dataset.theme).toBeUndefined();
  });

  it("offers hints one level at a time and the explanation last, after confirmation", async () => {
    const posted: any[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (_i, init) => {
      const events = JSON.parse(String(init!.body)).events;
      posted.push(...events);
      return new Response(JSON.stringify({ results: events.map((e: any) => ({ event_id: e.event_id, status: "accepted", result: { hint: `hint ${e.payload.hint_level}` } })) }),
        { headers: { "content-type": "application/json" } });
    });
    const item = { id: "q1", type: "multiple_choice", objective_id: "o1", prompt: "Which?", choices: [{ id: "a", text: "A" }], hint_count: 1, has_explanation: true };
    render(<ItemCard item={item} number={1} sessionId="S-1" assessmentId="set" mode="checkpoint" />);
    fireEvent.click(screen.getByRole("button", { name: "Get a hint" }));
    expect(await screen.findByText("hint 1")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Show the full explanation" }));
    expect(posted).toHaveLength(1); // first click only asks for confirmation
    fireEvent.click(screen.getByRole("button", { name: /Confirm/ }));
    expect(await screen.findByText("hint 5")).toBeTruthy();
    expect(posted.map((e) => e.payload.hint_level)).toEqual([1, 5]);
    expect(posted[1].payload.explicit_request).toBe(true);
  });

  it("hides hints in a summative check", () => {
    const item = { id: "q1", type: "short_answer", objective_id: "o1", prompt: "Flag?", choices: [], hint_count: 2, has_explanation: true };
    render(<ItemCard item={item} number={1} sessionId="S-1" assessmentId="final" attemptId="A-1" mode="summative" allowRetry={false} />);
    expect(screen.queryByRole("button", { name: "Get a hint" })).toBeNull();
  });
});
