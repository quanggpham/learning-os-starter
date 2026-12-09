// Learning SDK for generated lessons (runs inside the sandboxed iframe).
//
// Lessons include:  <link rel="stylesheet" href="/sdk/lesson.css"> <script src="/sdk/learning-sdk.js" defer></script>
// and either call window.Learning.* or use declarative components (see DESIGN.md "Lesson components"):
//   <form data-los="quiz|prediction|feynman|reflection|explain|practice" data-question="..." ...>
// The SDK never contacts the runtime; it asks the trusted portal bridge over postMessage.

import "./lesson.css";
import { type InitMessage, newEventId, type SyncStatus } from "./protocol";

type Result = { event_id?: string; status: string; result?: Record<string, any> | null; error?: string };

interface Ctx {
  sessionId: string;
  lessonId: string;
  lessonVersion: number;
  resumeState: Record<string, any>;
}

const RPC_TIMEOUT_MS = 15_000;
let nonce: string | null = null;
let ctx: Ctx | null = null;
let lastStatus: SyncStatus | null = null;
let connectedResolve: (c: Ctx | null) => void;
const ready: Promise<Ctx | null> = new Promise((r) => (connectedResolve = r));
const pending = new Map<string, (r: { ok: boolean; result?: any; error?: string }) => void>();
const statusListeners = new Set<(s: LessonStatus) => void>();
let state: Record<string, any> = {};
let saveTimer: ReturnType<typeof setTimeout> | null = null;

export interface LessonStatus {
  connected: boolean;
  pending: number;
  failed: number;
  message: string;
}

function emitStatus() {
  const s: LessonStatus = {
    connected: !!ctx,
    pending: lastStatus?.pending ?? 0,
    failed: lastStatus?.failed ?? 0,
    message: !ctx
      ? "Not connected to Learning OS: open this lesson from the portal to record your work."
      : lastStatus?.failed
        ? `${lastStatus.failed} record(s) could not be saved. See the portal banner.`
        : lastStatus?.pending
          ? `${lastStatus.pending} record(s) saved on this device, waiting to sync.`
          : "All work saved.",
  };
  const pill = document.querySelector<HTMLElement>(".los-status");
  if (pill) {
    pill.textContent = s.message;
    pill.dataset.state = !ctx ? "offline" : s.failed ? "error" : s.pending ? "pending" : "ok";
  }
  statusListeners.forEach((fn) => fn(s));
}

function applyFrameTheme(theme?: string) {
  if (theme === "light" || theme === "dark") document.documentElement.dataset.theme = theme;
  else if (theme === "system") delete document.documentElement.dataset.theme;
}

window.addEventListener("message", (e: MessageEvent) => {
  if (e.source !== window.parent || window.parent === window) return;
  const m = e.data;
  if (!m || m.los !== 1) return;
  if (m.type === "init" && !nonce) {
    const init = m as InitMessage;
    nonce = init.nonce;
    ctx = { sessionId: init.sessionId, lessonId: init.lessonId, lessonVersion: init.lessonVersion,
            resumeState: init.resumeState ?? {} };
    state = { ...ctx.resumeState };
    applyFrameTheme(init.theme);
    connectedResolve(ctx);
    emitStatus();
  } else if (m.type === "theme") {
    applyFrameTheme(m.theme);
  } else if (m.type === "status") {
    lastStatus = m.status;
    emitStatus();
  } else if (m.type === "reply" && pending.has(m.id)) {
    pending.get(m.id)!(m);
    pending.delete(m.id);
  }
});

// Not embedded, or the portal did not answer: run standalone and say so clearly.
setTimeout(() => {
  if (!ctx) {
    connectedResolve(null);
    emitStatus();
  }
}, window.parent === window ? 0 : 3000);

function rpc(method: "event" | "saveState" | "resize", params: Record<string, unknown>): Promise<any> {
  return ready.then((c) => {
    if (!c || !nonce) throw new Error("Not connected to Learning OS; nothing was recorded.");
    const id = newEventId();
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        pending.delete(id);
        reject(new Error("The portal did not respond. Your work may not be saved."));
      }, RPC_TIMEOUT_MS);
      pending.set(id, (r) => {
        clearTimeout(timer);
        r.ok ? resolve(r.result) : reject(new Error(r.error || "rejected"));
      });
      window.parent.postMessage({ los: 1, nonce, id, method, params }, "*");
    });
  });
}

function send(event_type: string, fields: Record<string, unknown>, payload: Record<string, unknown> = {}): Promise<Result> {
  const clean = Object.fromEntries(Object.entries(payload).filter(([, v]) => v !== undefined && v !== ""));
  return rpc("event", { event_id: newEventId(), event_type, occurred_at: new Date().toISOString(), ...fields, payload: clean });
}

const ids = (o: { conceptId?: string; objectiveId?: string; questionId?: string }) => ({
  ...(o.conceptId ? { concept_id: o.conceptId } : {}),
  ...(o.objectiveId ? { objective_id: o.objectiveId } : {}),
  ...(o.questionId ? { question_id: o.questionId } : {}),
});

let simTimer = 0;

export const Learning = {
  version: "1.0.0",
  /** Resolves with the session context, or null when the lesson is not opened from the portal. */
  ready,
  /** Spec-compatible entry point. Returns the portal-created session (lessons never create sessions). */
  async startLesson(_opts: { lessonId?: string; lessonVersion?: number } = {}) {
    const c = await ready;
    if (!c) return null;
    if (!state.__started) {
      state.__started = true;
      await send("lesson_started", {});
      Learning.saveState({});
    }
    return { id: c.sessionId, lessonId: c.lessonId, lessonVersion: c.lessonVersion, resumeState: c.resumeState };
  },
  recordAnswer(o: { sessionId?: string; questionId: string; objectiveId?: string; answer: unknown; assessmentId?: string;
                    confidence?: number; attemptNumber?: number }) {
    return send("quiz_answered", ids(o), { answer: o.answer, assessment_id: o.assessmentId, confidence: o.confidence,
                                           attempt_number: o.attemptNumber });
  },
  submitPrediction(o: { questionId: string; answer: unknown; confidence?: number }) {
    return send("prediction_submitted", ids(o), { answer: o.answer, confidence: o.confidence });
  },
  requestHint(o: { sessionId?: string; questionId: string; hintLevel: number; explicitRequest?: boolean }) {
    return send("hint_requested", ids(o), { hint_level: o.hintLevel, explicit_request: o.explicitRequest || undefined });
  },
  submitFeynman(o: { sessionId?: string; conceptId?: string; questionId?: string; objectiveId?: string; response: string;
                     confidence?: number }) {
    return send("feynman_submitted", ids(o), { response: o.response, confidence: o.confidence });
  },
  submitReflection(o: { prompt?: string; response: string; confidence?: number; conceptId?: string }) {
    return send("reflection_submitted", ids(o), { response: o.response, prompt: o.prompt, confidence: o.confidence });
  },
  submitPractice(o: { questionId: string; response: string; confidence?: number }) {
    return send("practice_submitted", ids(o), { response: o.response, confidence: o.confidence });
  },
  startPractice(o: { questionId?: string } = {}) {
    return send("practice_started", ids(o));
  },
  /** Throttled (1 per 2 s): records that the learner manipulated a simulation, with its state. */
  recordSimulation(o: { action: string; state?: Record<string, unknown>; conceptId?: string }) {
    const now = Date.now();
    if (now - simTimer < 2000) return Promise.resolve({ status: "throttled" } as Result);
    simTimer = now;
    return send("simulation_interacted", ids(o), { action: o.action.slice(0, 200), state: o.state ?? {} });
  },
  submitSimulationExplanation(o: { questionId?: string; objectiveId?: string; conceptId?: string; response: string }) {
    return send("simulation_explanation_submitted", ids(o), { response: o.response });
  },
  completeLesson(_o: { sessionId?: string } = {}) {
    return send("lesson_completed", {});
  },
  /** Non-authoritative UI state for resuming (open panels, drafts). Debounced. */
  saveState(patch: Record<string, unknown>) {
    Object.assign(state, patch);
    if (saveTimer) clearTimeout(saveTimer);
    saveTimer = setTimeout(() => void rpc("saveState", state).catch(() => undefined), 800);
  },
  getState() {
    return { ...state };
  },
  onStatus(fn: (s: LessonStatus) => void) {
    statusListeners.add(fn);
    return () => statusListeners.delete(fn);
  },
};

// ------------------------------------------------------------------ declarative components

function el<K extends keyof HTMLElementTagNameMap>(tag: K, cls: string, text?: string) {
  const e = document.createElement(tag);
  e.className = cls;
  if (text) e.textContent = text;
  return e;
}

function readAnswer(form: HTMLFormElement): unknown {
  const type = form.dataset.type ?? "multiple_choice";
  const data = new FormData(form);
  if (type === "multiple_select") return data.getAll("answer").map(String);
  const v = data.get("answer");
  if (type === "true_false") return v === "true";
  return v === null ? "" : String(v);
}

function renderFeedback(box: HTMLElement, r: Result, kind: string) {
  box.replaceChildren();
  box.removeAttribute("data-outcome");
  if (r.status === "queued") {
    box.append(el("p", "", "Saved on this device. It will sync when the Learning OS runtime is reachable."));
    return;
  }
  if (r.status === "rejected" || r.status === "conflict") {
    box.dataset.outcome = "error";
    box.append(el("p", "", `Not saved: ${r.error ?? "rejected by the runtime"}`));
    return;
  }
  const res = r.result ?? {};
  if (res.outcome) {
    box.dataset.outcome = res.outcome;
    const label = res.outcome === "met" ? "Correct" : res.outcome === "partially_met" ? "Partly right" : "Not yet";
    box.append(el("p", "los-feedback-title", label));
    if (res.choice_feedback) box.append(el("p", "", res.choice_feedback));
    if (res.explanation) box.append(el("p", "", res.explanation));
    else if (res.outcome !== "met") box.append(el("p", "los-muted", "Think again, or ask for a hint. You can answer again."));
  } else {
    box.append(el("p", "", res.note ?? (kind === "reflection" ? "Reflection saved." : "Saved.")));
  }
}

/** Sandboxed lessons have no 'allow-forms', so the browser blocks native submission before any 'submit'
 *  event fires. Handle submit buttons and Enter ourselves and never let the form submit natively. */
function onSubmit(form: HTMLFormElement, handler: () => void) {
  form.addEventListener("submit", (e) => { e.preventDefault(); handler(); });
  form.addEventListener("click", (e) => {
    const b = (e.target as HTMLElement).closest("button");
    if (b && b.form === form && b.type === "submit") { e.preventDefault(); handler(); }
  });
  form.addEventListener("keydown", (e) => {
    const t = e.target as HTMLElement;
    if (e.key === "Enter" && t.tagName === "INPUT" && (t as HTMLInputElement).type !== "button") { e.preventDefault(); handler(); }
  });
}

function bindForm(form: HTMLFormElement) {
  const kind = form.dataset.los!;
  const q = form.dataset.question;
  const key = `form:${kind}:${q ?? form.dataset.concept ?? form.dataset.prompt ?? ""}`;
  let feedback = form.querySelector<HTMLElement>("[data-los-feedback]");
  if (!feedback) {
    feedback = el("div", "los-feedback");
    feedback.setAttribute("data-los-feedback", "");
    form.append(feedback);
  }
  feedback.setAttribute("role", "status");
  feedback.setAttribute("aria-live", "polite");
  let attempts = 0;

  const textarea = form.querySelector<HTMLTextAreaElement>("textarea[name=response]");
  const saved = state[key];
  if (textarea && saved?.draft) textarea.value = saved.draft;
  if (saved?.done) feedback.textContent = "You completed this earlier in this session.";
  let countEl: HTMLElement | null = null;
  if (textarea && (kind === "feynman" || kind === "explain")) {
    countEl = el("p", "los-word-count");
    const updateCount = () => {
      const words = textarea.value.trim() ? textarea.value.trim().split(/\s+/).length : 0;
      countEl!.textContent = `${words} word${words === 1 ? "" : "s"}`;
    };
    updateCount();
    textarea.insertAdjacentElement("afterend", countEl);
    textarea.addEventListener("input", updateCount);
  }
  textarea?.addEventListener("input", () => Learning.saveState({ [key]: { ...(state[key] ?? {}), draft: textarea.value } }));

  onSubmit(form, async () => {
    const button = form.querySelector<HTMLButtonElement>("button[type=submit], button:not([type])");
    if (button?.disabled) return; // in flight: prevents duplicate submissions
    const confidenceField = form.querySelector<HTMLSelectElement | HTMLInputElement>("[name=confidence]");
    const confidence = confidenceField?.value ? Number(confidenceField.value) : undefined;
    const response = textarea?.value.trim() ?? "";
    if (textarea && !response) {
      feedback!.textContent = "Write your answer in your own words first.";
      return;
    }
    const answer = textarea ? response : readAnswer(form);
    if (!textarea && (answer === "" || (Array.isArray(answer) && !answer.length))) {
      feedback!.textContent = "Choose or type an answer first.";
      return;
    }
    if (button) button.disabled = true;
    feedback!.textContent = "Saving…";
    try {
      attempts += 1;
      const common = { questionId: q, objectiveId: form.dataset.objective, conceptId: form.dataset.concept, confidence };
      let r: Result;
      if (kind === "quiz") r = await Learning.recordAnswer({ ...common, questionId: q!, answer, attemptNumber: attempts,
                                                              assessmentId: form.dataset.assessment });
      else if (kind === "prediction") r = await Learning.submitPrediction({ ...common, questionId: q!, answer });
      else if (kind === "feynman") r = await Learning.submitFeynman({ ...common, response });
      else if (kind === "reflection") r = await Learning.submitReflection({ ...common, prompt: form.dataset.prompt, response });
      else if (kind === "practice") r = await Learning.submitPractice({ questionId: q!, response, confidence });
      else r = await Learning.submitSimulationExplanation({ ...common, response });
      renderFeedback(feedback!, r, kind);
      if (r.status !== "rejected") {
        Learning.saveState({ [key]: { done: true } });
        if (kind === "prediction" && q) {
          document.querySelectorAll<HTMLElement>(`[data-los-reveal-after="${CSS.escape(q)}"]`).forEach((n) => (n.hidden = false));
        }
      }
    } catch (err) {
      feedback!.dataset.outcome = "error";
      feedback!.textContent = err instanceof Error ? err.message : String(err);
    } finally {
      if (button) button.disabled = false;
    }
  });

  const hintButton = form.querySelector<HTMLButtonElement>("[data-los-hint]");
  if (hintButton && q) {
    let level = 0;
    const max = Number(form.dataset.hints ?? 4);
    const list = form.querySelector<HTMLElement>("[data-los-hints]") ?? form.insertBefore(el("ol", "los-hints"), feedback);
    list.setAttribute("aria-live", "polite");
    hintButton.addEventListener("click", async () => {
      const next = level + 1 > max ? 5 : level + 1;
      // Dialogs are blocked in the sandbox, so confirm an early full reveal with a second click instead.
      if (next === 5 && !attempts && hintButton.dataset.confirm !== "1") {
        hintButton.dataset.confirm = "1";
        hintButton.textContent = "Trying first helps you learn. Click again to see the full explanation";
        return;
      }
      hintButton.disabled = true;
      try {
        const r = await Learning.requestHint({ questionId: q, hintLevel: next, explicitRequest: next === 5 });
        if (r.status === "accepted" || r.status === "duplicate") {
          level = next;
          const li = el("li", "", r.result?.hint ?? "");
          li.dataset.level = String(next);
          list.append(li);
          hintButton.textContent = level >= max ? "Show full explanation" : `Another hint (${level + 1}/${max})`;
          if (level === 5) hintButton.hidden = true;
        } else {
          list.append(el("li", "los-muted", r.status === "queued" ? "You are offline; hints need the runtime." : r.error ?? "No hint available."));
        }
      } catch (err) {
        list.append(el("li", "los-muted", err instanceof Error ? err.message : String(err)));
      } finally {
        hintButton.disabled = false;
      }
    });
  }
}

function wireCodeBlocks() {
  document.querySelectorAll<HTMLButtonElement>("[data-los-copy]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const block = btn.closest(".los-code-block");
      const code = block?.querySelector("pre code")?.textContent ?? "";
      if (!code) return;
      try {
        await navigator.clipboard.writeText(code);
        btn.textContent = "Copied";
        setTimeout(() => (btn.textContent = "Copy"), 1500);
      } catch {
        btn.textContent = "Select to copy";
        setTimeout(() => (btn.textContent = "Copy"), 1800);
      }
    });
  });
}

function observeFrameHeight() {
  if (window.parent === window || typeof ResizeObserver === "undefined") return;
  let lastHeight = 0;
  let timer: ReturnType<typeof setTimeout> | null = null;
  const sendHeight = () => {
    if (!ctx || !nonce) return;
    const h = Math.max(400, Math.min(20_000, Math.ceil(document.documentElement.scrollHeight)));
    if (Math.abs(h - lastHeight) < 8) return;
    lastHeight = h;
    void rpc("resize", { height: h }).catch(() => undefined);
  };
  const schedule = () => {
    if (timer) clearTimeout(timer);
    timer = setTimeout(sendHeight, 120);
  };
  const ro = new ResizeObserver(schedule);
  ro.observe(document.body);
  ready.then((c) => { if (c) schedule(); });
}

function boot() {
  if (!document.querySelector(".los-status")) {
    const pill = el("div", "los-status");
    pill.setAttribute("role", "status");
    pill.setAttribute("aria-live", "polite");
    document.body.append(pill);
  }
  emitStatus();
  wireCodeBlocks();
  observeFrameHeight();
  ready.then((c) => {
    if (!c) return;
    document.querySelectorAll<HTMLFormElement>("form[data-los]").forEach(bindForm);
    if (document.body.dataset.losAutostart !== "false") void Learning.startLesson();
  });
  ready.then((c) => {
    if (c) return;
    document.querySelectorAll<HTMLFormElement>("form[data-los]").forEach((f) => {
      onSubmit(f, () => {
        const box = f.querySelector<HTMLElement>("[data-los-feedback]") ?? f.appendChild(el("div", "los-feedback"));
        box.textContent = "Not connected to Learning OS: open this lesson from the portal to record and check answers.";
      });
    });
  });
  document.querySelectorAll<HTMLButtonElement>("[data-los-complete]").forEach((b) =>
    b.addEventListener("click", async () => {
      b.disabled = true;
      try {
        const r = await Learning.completeLesson();
        b.textContent = r.status === "queued" ? "Saved offline: will sync" : "Lesson marked complete";
      } catch (err) {
        b.disabled = false;
        b.textContent = err instanceof Error ? err.message : "Could not save";
      }
    }),
  );
}

(window as any).Learning = Learning;
if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
else boot();
