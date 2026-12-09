// Trusted bridge (runs in the portal) between one sandboxed lesson iframe and the event queue.
//
// Checks on every message (an opaque-origin frame makes origin checks meaningless, so we rely on these):
//  1. event.source must be this iframe's contentWindow;
//  2. the per-load capability nonce must match (a frame that navigates away loses it);
//  3. structural validation + event-type allowlist (validateLessonMessage);
//  4. session_id / lesson_id / lesson_version are always taken from the bridge, never from the lesson.

import { type InitMessage, type LessonRequest, newEventId, safeTimestamp, type SyncStatus, validateLessonMessage } from "./protocol";
import type { DeliveryResult, EventQueue, LearningEventRecord } from "./queue";

export interface BridgeOptions {
  iframe: HTMLIFrameElement;
  sessionId: string;
  lessonId: string;
  lessonVersion: number;
  resumeState: Record<string, unknown>;
  theme?: "light" | "dark" | "system";
  queue: EventQueue;
  saveState: (sessionId: string, state: Record<string, unknown>) => Promise<void>;
  onResize?: (height: number) => void;
  onEvent?: (event: LearningEventRecord, result: DeliveryResult) => void;
  onWarning?: (message: string) => void;
  win?: Window; // for tests
}

export class LessonBridge {
  private nonce: string | null = null;
  private loads = 0;
  private unsubscribe: (() => void) | null = null;
  private onMessage = (e: MessageEvent) => void this.handle(e);
  private onLoad = () => this.handleLoad();

  constructor(private o: BridgeOptions) {}

  start() {
    (this.o.win ?? window).addEventListener("message", this.onMessage);
    this.o.iframe.addEventListener("load", this.onLoad);
    this.unsubscribe = this.o.queue.subscribe((s) => this.post({ los: 1, type: "status", status: s }));
  }

  dispose() {
    (this.o.win ?? window).removeEventListener("message", this.onMessage);
    this.o.iframe.removeEventListener("load", this.onLoad);
    this.unsubscribe?.();
    this.nonce = null;
  }

  /** Exposed for tests; normally driven by the iframe 'load' event. */
  handleLoad() {
    this.loads += 1;
    if (this.loads > 1) {
      // The lesson document was replaced (navigation). The new document is not trusted with a capability.
      this.nonce = null;
      this.o.onWarning?.("The lesson navigated away from its original page; recording is stopped. Reload the lesson.");
      return;
    }
    this.nonce = newEventId();
    const init: InitMessage = {
      los: 1, type: "init", nonce: this.nonce, sessionId: this.o.sessionId, lessonId: this.o.lessonId,
      lessonVersion: this.o.lessonVersion, resumeState: this.o.resumeState, theme: this.o.theme,
    };
    this.post(init);
    this.post({ los: 1, type: "status", status: this.o.queue.status() });
  }

  setTheme(theme: "light" | "dark" | "system") {
    if (this.nonce) this.post({ los: 1, type: "theme", theme });
  }

  private post(message: unknown) {
    // Opaque-origin frames cannot be targeted by origin; we address the exact window object instead.
    this.o.iframe.contentWindow?.postMessage(message, "*");
  }

  private reply(id: string, ok: boolean, body: unknown) {
    this.post({ los: 1, type: "reply", id, ok, ...(ok ? { result: body } : { error: body }) });
  }

  async handle(e: MessageEvent) {
    if (e.source !== this.o.iframe.contentWindow || e.source === null) return; // not our frame
    const v = validateLessonMessage(e.data);
    if (!v.ok) {
      const id = typeof (e.data as { id?: unknown })?.id === "string" ? (e.data as { id: string }).id : "";
      if (id) this.reply(id, false, v.error);
      return;
    }
    const msg: LessonRequest = v.value;
    if (!this.nonce || msg.nonce !== this.nonce) {
      this.reply(msg.id, false, "invalid capability");
      return;
    }
    try {
      if (msg.method === "saveState") {
        await this.o.saveState(this.o.sessionId, msg.params);
        this.reply(msg.id, true, { saved: true });
        return;
      }
      if (msg.method === "resize") {
        const height = Math.round(Number(msg.params.height));
        this.o.onResize?.(height);
        this.reply(msg.id, true, { height });
        return;
      }
      const p = msg.params as Record<string, unknown>;
      const event: LearningEventRecord = {
        schema_version: 1,
        event_id: (p.event_id as string) ?? newEventId(),
        event_type: p.event_type as string,
        session_id: this.o.sessionId,
        lesson_id: this.o.lessonId,
        lesson_version: this.o.lessonVersion,
        occurred_at: safeTimestamp(p.occurred_at),
        payload: (p.payload as Record<string, unknown>) ?? {},
      };
      for (const key of ["concept_id", "objective_id", "question_id"]) if (p[key]) event[key] = p[key];
      const result = await this.o.queue.enqueue(event);
      this.o.onEvent?.(event, result);
      this.reply(msg.id, true, result);
    } catch (err) {
      this.reply(msg.id, false, err instanceof Error ? err.message : String(err));
    }
  }
}

export type { SyncStatus };
