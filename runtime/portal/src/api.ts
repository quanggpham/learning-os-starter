// Trusted portal client: authenticated API calls and the shared durable event queue.
import { newEventId } from "../../sdk/src/protocol";
import { type DeliveryResult, EventQueue, type LearningEventRecord, RetryableError } from "../../sdk/src/queue";

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

export const OFFLINE_MESSAGE =
  "The Learning OS runtime is not reachable. Start it with `los serve` (your saved work is not lost).";

function token(): string {
  return document.querySelector<HTMLMetaElement>('meta[name="los-token"]')?.content ?? "";
}

export async function api<T = any>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("X-LOS-Token", token());
  let body = init.body;
  if (init.json !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(init.json);
  }
  let res: Response;
  try {
    res = await fetch(path, { ...init, headers, body });
  } catch {
    throw new ApiError(OFFLINE_MESSAGE, 0);
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {
      /* not json */
    }
    throw new ApiError(detail || `Request failed (${res.status})`, res.status);
  }
  const type = res.headers.get("content-type") ?? "";
  return (type.includes("application/json") ? res.json() : res.blob()) as Promise<T>;
}

async function sendEvents(events: LearningEventRecord[]): Promise<DeliveryResult[]> {
  let res: Response;
  try {
    res = await fetch("/api/events", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-LOS-Token": token() },
      body: JSON.stringify({ events }),
    });
  } catch {
    throw new TypeError("network unavailable"); // retried by the queue
  }
  if (res.status >= 500 || res.status === 429 || res.status === 408) throw new RetryableError(`runtime error ${res.status}`);
  if (!res.ok) throw new Error(`The runtime refused these records (${res.status}).`);
  return (await res.json()).results;
}

export const queue = new EventQueue(sendEvents);
window.addEventListener("online", () => void queue.retryNow());
setInterval(() => void queue.retryNow(), 15_000); // also recovers when the runtime restarts

/** Record a learning event from the trusted portal itself (reviews, assessments, practice). */
export function record(event_type: string, session_id: string, fields: Record<string, unknown> = {},
                       payload: Record<string, unknown> = {}) {
  const clean = Object.fromEntries(Object.entries(payload).filter(([, v]) => v !== undefined && v !== ""));
  return queue.enqueue({
    schema_version: 1, event_id: newEventId(), event_type, session_id, occurred_at: new Date().toISOString(),
    ...fields, payload: clean,
  });
}

export async function ensureSession(kind: string, lessonId?: string): Promise<string> {
  const key = `los.session.${kind}.${lessonId ?? ""}`;
  const known = sessionStorage.getItem(key);
  if (known) {
    try {
      const s = await api(`/api/sessions/${known}`);
      if (s.state === "active") return known;
      if (s.state === "paused") {
        await api(`/api/sessions/${known}/transition`, { method: "POST", json: { to: "active" } });
        return known;
      }
    } catch {
      /* fall through: create a new one */
    }
  }
  const s = await api("/api/sessions", { method: "POST", json: { kind, lesson_id: lessonId } });
  sessionStorage.setItem(key, s.id);
  return s.id;
}
