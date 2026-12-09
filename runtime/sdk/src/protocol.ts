// Message protocol between a sandboxed lesson frame and the trusted portal bridge (version 1).
// The lesson never talks to the runtime API: it can only ask the bridge to record a lesson event.

export const PROTOCOL = 1;
export const MAX_MESSAGE_BYTES = 64_000;
export const EVENT_ID = /^[A-Za-z0-9_-]{8,80}$/;
export const ID = /^[a-z0-9][a-z0-9._-]{0,79}$/;

// Mirrors LESSON_EVENT_TYPES in runtime/server/learning_os/contracts.py.
export const LESSON_EVENT_TYPES = new Set([
  "lesson_started", "lesson_completed", "quiz_answered", "hint_requested", "prediction_submitted",
  "simulation_interacted", "simulation_explanation_submitted", "feynman_submitted", "practice_started",
  "practice_submitted", "reflection_submitted",
]);

export type LessonMethod = "event" | "saveState" | "resize";

export interface LessonRequest {
  los: 1;
  nonce: string;
  id: string; // rpc id
  method: LessonMethod;
  params: Record<string, unknown>;
}

export interface LessonEventParams {
  event_id?: string;
  event_type: string;
  concept_id?: string;
  objective_id?: string;
  question_id?: string;
  occurred_at?: string;
  payload?: Record<string, unknown>;
}

export interface InitMessage {
  los: 1;
  type: "init";
  nonce: string;
  sessionId: string;
  lessonId: string;
  lessonVersion: number;
  resumeState: Record<string, unknown>;
  theme?: "light" | "dark" | "system";
}

export interface ThemeMessage {
  los: 1;
  type: "theme";
  theme: "light" | "dark" | "system";
}

export interface SyncStatus {
  pending: number;
  failed: number;
  online: boolean;
  persistent: boolean; // false when IndexedDB is unavailable and the queue lives only in memory
  lastError?: string;
}

export type Validation = { ok: true; value: LessonRequest } | { ok: false; error: string };

export function newEventId(): string {
  const c = globalThis.crypto;
  if (c?.randomUUID) {
    try {
      return c.randomUUID();
    } catch {
      /* randomUUID needs a secure context; fall through */
    }
  }
  const bytes = new Uint8Array(16);
  c.getRandomValues(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}

function isPlainObject(v: unknown): v is Record<string, unknown> {
  return typeof v === "object" && v !== null && !Array.isArray(v);
}

/** Structural validation of anything a lesson frame posts. Unknown or oversized input is rejected. */
export function validateLessonMessage(data: unknown): Validation {
  if (!isPlainObject(data) || data.los !== PROTOCOL) return { ok: false, error: "not a Learning OS message" };
  let size = 0;
  try {
    size = JSON.stringify(data).length;
  } catch {
    return { ok: false, error: "message is not serialisable" };
  }
  if (size > MAX_MESSAGE_BYTES) return { ok: false, error: "message too large" };
  if (typeof data.nonce !== "string" || typeof data.id !== "string" || data.id.length > 80)
    return { ok: false, error: "missing nonce or id" };
  if (data.method !== "event" && data.method !== "saveState" && data.method !== "resize")
    return { ok: false, error: "unknown method" };
  if (!isPlainObject(data.params)) return { ok: false, error: "params must be an object" };
  if (data.method === "resize") {
    const h = data.params.height;
    if (typeof h !== "number" || !Number.isFinite(h) || h < 200 || h > 20_000)
      return { ok: false, error: "invalid resize height" };
  }
  if (data.method === "event") {
    const p = data.params;
    if (typeof p.event_type !== "string" || !LESSON_EVENT_TYPES.has(p.event_type))
      return { ok: false, error: `event type not allowed from a lesson: ${String(p.event_type)}` };
    if (p.event_id !== undefined && (typeof p.event_id !== "string" || !EVENT_ID.test(p.event_id)))
      return { ok: false, error: "invalid event_id" };
    for (const key of ["concept_id", "objective_id", "question_id"]) {
      if (p[key] !== undefined && (typeof p[key] !== "string" || !ID.test(p[key] as string)))
        return { ok: false, error: `invalid ${key}` };
    }
    if (p.payload !== undefined && !isPlainObject(p.payload)) return { ok: false, error: "payload must be an object" };
    for (const forbidden of ["session_id", "lesson_id", "lesson_version"]) {
      if (forbidden in p) return { ok: false, error: `${forbidden} is set by the portal, not the lesson` };
    }
  }
  return { ok: true, value: data as unknown as LessonRequest };
}

/** Use the lesson's timestamp only if it is plausible; otherwise the bridge's clock. */
export function safeTimestamp(value: unknown, now = new Date()): string {
  if (typeof value === "string") {
    const t = Date.parse(value);
    if (!Number.isNaN(t) && /([zZ]|[+-]\d\d:\d\d)$/.test(value) && Math.abs(t - now.getTime()) < 24 * 3600_000)
      return new Date(t).toISOString();
  }
  return now.toISOString();
}
