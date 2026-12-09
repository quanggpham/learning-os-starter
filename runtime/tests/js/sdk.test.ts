import { IDBFactory } from "fake-indexeddb";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LessonBridge } from "../../sdk/src/bridge";
import { safeTimestamp, validateLessonMessage } from "../../sdk/src/protocol";
import { type DeliveryResult, EventQueue, IndexedDBStore, type LearningEventRecord, MemoryStore, RetryableError } from "../../sdk/src/queue";

const ev = (id: string, type = "quiz_answered"): LearningEventRecord => ({
  schema_version: 1, event_id: id, event_type: type, session_id: "S-1", occurred_at: new Date().toISOString(), payload: {},
});
const accept = (events: LearningEventRecord[]): Promise<DeliveryResult[]> =>
  Promise.resolve(events.map((e) => ({ event_id: e.event_id, status: "accepted", result: {} })));
const fast = { batchSize: 50, baseDelayMs: 5, maxDelayMs: 20, waitMs: 50 };
const msg = (params: Record<string, unknown>, extra: Record<string, unknown> = {}) =>
  ({ los: 1, nonce: "n", id: "1", method: "event", params, ...extra });

describe("protocol validation", () => {
  it("accepts an allowed lesson event", () => {
    expect(validateLessonMessage(msg({ event_type: "quiz_answered", question_id: "q1", payload: { answer: "a" } })).ok).toBe(true);
  });
  it.each([
    ["non-object", "hello"],
    ["wrong protocol", { ...msg({ event_type: "quiz_answered" }), los: 2 }],
    ["portal-only event type", msg({ event_type: "assessment_submitted" })],
    ["review scheduling from a lesson", msg({ event_type: "review_completed" })],
    ["session override", msg({ event_type: "quiz_answered", session_id: "S-other" })],
    ["lesson override", msg({ event_type: "quiz_answered", lesson_id: "x" })],
    ["bad id", msg({ event_type: "quiz_answered", question_id: "../etc" })],
    ["bad event id", msg({ event_type: "quiz_answered", event_id: "x" })],
    ["unknown method", msg({}, { method: "fetch" })],
    ["oversized", msg({ event_type: "quiz_answered", payload: { a: "x".repeat(70_000) } })],
  ])("rejects %s", (_name, data) => {
    expect(validateLessonMessage(data).ok).toBe(false);
  });
  it("accepts valid resize messages and rejects invalid heights", () => {
    expect(validateLessonMessage({ los: 1, nonce: "n", id: "r1", method: "resize", params: { height: 900 } }).ok).toBe(true);
    expect(validateLessonMessage({ los: 1, nonce: "n", id: "r2", method: "resize", params: { height: 50 } }).ok).toBe(false);
    expect(validateLessonMessage({ los: 1, nonce: "n", id: "r3", method: "resize", params: { height: "tall" } }).ok).toBe(false);
  });
  it("replaces implausible timestamps with the bridge clock", () => {
    const now = new Date("2026-01-01T12:00:00Z");
    expect(safeTimestamp("2026-01-01T11:00:00Z", now)).toBe("2026-01-01T11:00:00.000Z");
    expect(safeTimestamp("1999-01-01T00:00:00Z", now)).toBe(now.toISOString());
    expect(safeTimestamp("2026-01-01T11:00:00", now)).toBe(now.toISOString()); // no timezone
  });
});

describe("event queue", () => {
  afterEach(() => vi.useRealTimers());

  it("delivers and returns the runtime result", async () => {
    const q = new EventQueue(accept, new MemoryStore(), fast);
    expect((await q.enqueue(ev("event-0001"))).status).toBe("accepted");
    expect(q.status().pending).toBe(0);
  });

  it("buffers while offline, then delivers once with the same event_id", async () => {
    let online = false;
    const sent: string[] = [];
    const send = async (events: LearningEventRecord[]) => {
      if (!online) throw new TypeError("network down");
      events.forEach((e) => sent.push(e.event_id));
      return accept(events);
    };
    const q = new EventQueue(send, new MemoryStore(), fast);
    expect((await q.enqueue(ev("event-0002"))).status).toBe("queued");
    expect(q.status()).toMatchObject({ pending: 1, online: false });
    online = true;
    await q.retryNow();
    expect(sent).toEqual(["event-0002"]);
    expect(q.status().pending).toBe(0);
  });

  it("retries server errors with backoff", async () => {
    let calls = 0;
    const send = async (events: LearningEventRecord[]) => {
      if (++calls < 3) throw new RetryableError("503");
      return accept(events);
    };
    const q = new EventQueue(send, new MemoryStore(), { ...fast, waitMs: 500 });
    expect((await q.enqueue(ev("event-0003"))).status).toBe("accepted");
    expect(calls).toBe(3);
  });

  it("keeps rejected events visible instead of dropping them", async () => {
    const send = async (events: LearningEventRecord[]) =>
      events.map((e) => ({ event_id: e.event_id, status: "rejected" as const, error: "unknown session" }));
    const q = new EventQueue(send, new MemoryStore(), fast);
    const r = await q.enqueue(ev("event-0004"));
    expect(r).toMatchObject({ status: "rejected", error: "unknown session" });
    expect(q.status().failed).toBe(1);
    expect((await q.failed())[0].error).toBe("unknown session");
    await q.discard("event-0004");
    expect(q.status().failed).toBe(0);
  });

  it("never enqueues the same event twice (idempotent retry)", async () => {
    const store = new MemoryStore();
    const q = new EventQueue(async () => { throw new TypeError("down"); }, store, fast);
    await q.enqueue(ev("event-0005"));
    await q.enqueue(ev("event-0005"));
    expect((await store.all()).length).toBe(1);
  });

  it("survives a page reload: IndexedDB keeps unsent events", async () => {
    const idb = new IDBFactory();
    const q1 = new EventQueue(async () => { throw new TypeError("down"); }, new IndexedDBStore("t", idb), fast);
    await q1.enqueue(ev("event-0006"));
    const sent: string[] = [];
    const q2 = new EventQueue(async (es) => { es.forEach((e) => sent.push(e.event_id)); return accept(es); },
      new IndexedDBStore("t", idb), fast);
    await q2.retryNow();
    expect(sent).toEqual(["event-0006"]);
  });
});

describe("lesson bridge", () => {
  function setup() {
    const iframe = document.createElement("iframe");
    document.body.appendChild(iframe);
    const frameWin = iframe.contentWindow!;
    const posted: any[] = [];
    vi.spyOn(frameWin, "postMessage").mockImplementation((m: any) => void posted.push(m));
    const sent: LearningEventRecord[] = [];
    const queue = new EventQueue(async (es) => { sent.push(...es); return accept(es); }, new MemoryStore(), fast);
    const saved: any[] = [];
    const warnings: string[] = [];
    const bridge = new LessonBridge({
      iframe, sessionId: "S-real", lessonId: "lesson-a", lessonVersion: 2, resumeState: { step: 3 }, queue,
      saveState: async (_s, st) => void saved.push(st), onWarning: (w) => warnings.push(w),
    });
    bridge.start();
    bridge.handleLoad();
    const nonce = posted.find((m) => m.type === "init").nonce;
    const send = (data: unknown, source: unknown = frameWin) => bridge.handle({ source, data } as MessageEvent);
    return { bridge, posted, sent, saved, warnings, nonce, send, frameWin };
  }

  it("sends init with the resume state and a nonce", () => {
    const { posted } = setup();
    expect(posted.find((m) => m.type === "init")).toMatchObject({ type: "init", sessionId: "S-real", lessonId: "lesson-a", resumeState: { step: 3 } });
  });

  it("records events with session and lesson set by the bridge", async () => {
    const { send, sent, nonce } = setup();
    await send(msg({ event_type: "quiz_answered", question_id: "q1", payload: { answer: "b" } }, { nonce }));
    expect(sent[0]).toMatchObject({ session_id: "S-real", lesson_id: "lesson-a", lesson_version: 2, question_id: "q1" });
  });

  it("ignores messages from other windows", async () => {
    const { send, sent, nonce } = setup();
    await send(msg({ event_type: "quiz_answered" }, { nonce }), window);
    expect(sent).toHaveLength(0);
  });

  it("rejects a wrong nonce and forbidden event types", async () => {
    const { send, sent, posted, nonce } = setup();
    await send(msg({ event_type: "quiz_answered" }, { nonce: "guess", id: "a" }));
    await send(msg({ event_type: "assessment_submitted", payload: { attempt_id: "x" } }, { nonce, id: "b" }));
    expect(sent).toHaveLength(0);
    expect(posted.filter((m) => m.type === "reply").map((m) => m.ok)).toEqual([false, false]);
  });

  it("revokes the capability after the frame navigates", async () => {
    const { bridge, send, sent, nonce, warnings } = setup();
    bridge.handleLoad();
    await send(msg({ event_type: "quiz_answered" }, { nonce }));
    expect(sent).toHaveLength(0);
    expect(warnings).toHaveLength(1);
  });

  it("saves resume state through the portal", async () => {
    const { send, saved, nonce } = setup();
    await send({ los: 1, nonce, id: "s", method: "saveState", params: { step: 4 } });
    expect(saved).toEqual([{ step: 4 }]);
  });

  it("relays resize and theme updates through the bridge", async () => {
    const iframe = document.createElement("iframe");
    document.body.appendChild(iframe);
    const frameWin = iframe.contentWindow!;
    const posted: any[] = [];
    const sizes: number[] = [];
    vi.spyOn(frameWin, "postMessage").mockImplementation((m: any) => void posted.push(m));
    const queue = new EventQueue(async (es) => accept(es), new MemoryStore(), fast);
    const bridge = new LessonBridge({
      iframe, sessionId: "S-r", lessonId: "l", lessonVersion: 1, resumeState: {}, queue,
      saveState: async () => {}, onResize: (h) => sizes.push(h),
    });
    bridge.start();
    bridge.handleLoad();
    const nonce = posted.find((m) => m.type === "init").nonce;
    await bridge.handle({ source: frameWin, data: { los: 1, nonce, id: "rz", method: "resize", params: { height: 1120 } } } as MessageEvent);
    expect(sizes).toEqual([1120]);
    bridge.setTheme("dark");
    expect(posted.some((m) => m.type === "theme" && m.theme === "dark")).toBe(true);
  });
});
