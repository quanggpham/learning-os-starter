// Durable outbound event queue (portal side). Every learning event is written to IndexedDB *before*
// delivery, retried with backoff until the runtime confirms it, and kept visibly if the runtime rejects it.
// The server deduplicates by event_id, so retries can never create duplicate records.

import type { SyncStatus } from "./protocol";

export interface LearningEventRecord {
  schema_version: 1;
  event_id: string;
  event_type: string;
  session_id: string;
  occurred_at: string;
  [key: string]: unknown;
}

export interface DeliveryResult {
  event_id: string;
  status: "accepted" | "duplicate" | "conflict" | "rejected" | "queued";
  result?: Record<string, unknown> | null;
  error?: string;
}

export interface QueueEntry {
  event: LearningEventRecord;
  state: "pending" | "failed";
  attempts: number;
  createdAt: number;
  error?: string;
}

export interface QueueStore {
  persistent: boolean;
  put(entry: QueueEntry): Promise<void>;
  delete(eventId: string): Promise<void>;
  all(): Promise<QueueEntry[]>;
}

/** Thrown by a sender when delivery may succeed later (network down, runtime stopped, 5xx, 429). */
export class RetryableError extends Error {}

export type Sender = (events: LearningEventRecord[]) => Promise<DeliveryResult[]>;

export class MemoryStore implements QueueStore {
  persistent = false;
  private map = new Map<string, QueueEntry>();
  async put(e: QueueEntry) {
    this.map.set(e.event.event_id, structuredClone(e));
  }
  async delete(id: string) {
    this.map.delete(id);
  }
  async all() {
    return [...this.map.values()].map((e) => structuredClone(e));
  }
}

export class IndexedDBStore implements QueueStore {
  persistent = true;
  private db: Promise<IDBDatabase>;
  constructor(name = "learning-os-queue", idb: IDBFactory = indexedDB) {
    this.db = new Promise((resolve, reject) => {
      const req = idb.open(name, 1);
      req.onupgradeneeded = () => req.result.createObjectStore("events", { keyPath: "event.event_id" });
      req.onsuccess = () => resolve(req.result);
      req.onerror = () => reject(req.error);
    });
  }
  private async tx<T>(mode: IDBTransactionMode, fn: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
    const db = await this.db;
    return new Promise((resolve, reject) => {
      const t = db.transaction("events", mode);
      const req = fn(t.objectStore("events"));
      t.oncomplete = () => resolve(req.result);
      t.onerror = () => reject(t.error);
      t.onabort = () => reject(t.error);
    });
  }
  async put(e: QueueEntry) {
    await this.tx("readwrite", (s) => s.put(e));
  }
  async delete(id: string) {
    await this.tx("readwrite", (s) => s.delete(id));
  }
  async all() {
    const items = await this.tx<QueueEntry[]>("readonly", (s) => s.getAll());
    return items.sort((a, b) => a.createdAt - b.createdAt);
  }
}

export function defaultStore(): QueueStore {
  try {
    if (typeof indexedDB !== "undefined") return new IndexedDBStore();
  } catch {
    /* private mode or blocked storage */
  }
  return new MemoryStore();
}

type Waiter = (r: DeliveryResult) => void;

export class EventQueue {
  private flushing: Promise<void> | null = null;
  private waiters = new Map<string, Waiter[]>();
  private listeners = new Set<(s: SyncStatus) => void>();
  private timer: ReturnType<typeof setTimeout> | null = null;
  private online = true;
  private lastError: string | undefined;
  private counts = { pending: 0, failed: 0 };
  private seq = 0;

  constructor(
    private send: Sender,
    private store: QueueStore = defaultStore(),
    private opts = { batchSize: 50, baseDelayMs: 1000, maxDelayMs: 30_000, waitMs: 4000 },
  ) {}

  /** Persist the event, try to deliver it, and resolve with the server result, or 'queued' if offline. */
  async enqueue(event: LearningEventRecord): Promise<DeliveryResult> {
    const existing = (await this.store.all()).find((e) => e.event.event_id === event.event_id);
    if (!existing) {
      // createdAt keeps FIFO order even for events created within the same millisecond.
      await this.store.put({ event, state: "pending", attempts: 0, createdAt: Date.now() * 1000 + (this.seq++ % 1000) });
    }
    const result = new Promise<DeliveryResult>((resolve) => {
      const list = this.waiters.get(event.event_id) ?? [];
      list.push(resolve);
      this.waiters.set(event.event_id, list);
    });
    await this.refresh();
    void this.flush();
    const timeout = new Promise<DeliveryResult>((resolve) =>
      setTimeout(() => resolve({ event_id: event.event_id, status: "queued" }), this.opts.waitMs),
    );
    return Promise.race([result, timeout]);
  }

  flush(): Promise<void> {
    if (!this.flushing) this.flushing = this.doFlush().finally(() => (this.flushing = null));
    return this.flushing;
  }

  private async doFlush(): Promise<void> {
    for (;;) {
      const pending = (await this.store.all()).filter((e) => e.state === "pending").slice(0, this.opts.batchSize);
      if (!pending.length) break;
      let results: DeliveryResult[];
      try {
        results = await this.send(pending.map((e) => e.event));
      } catch (err) {
        const retryable = err instanceof RetryableError || err instanceof TypeError;
        this.online = !(err instanceof TypeError);
        this.lastError = err instanceof Error ? err.message : String(err);
        for (const e of pending) {
          e.attempts += 1;
          if (!retryable) {
            e.state = "failed";
            e.error = this.lastError;
            this.resolve(e.event.event_id, { event_id: e.event.event_id, status: "rejected", error: e.error });
          }
          await this.store.put(e);
        }
        await this.refresh();
        if (retryable) this.schedule(pending[0].attempts);
        return;
      }
      this.online = true;
      this.lastError = undefined;
      const byId = new Map(results.map((r) => [r.event_id, r]));
      for (const e of pending) {
        const r = byId.get(e.event.event_id) ?? { event_id: e.event.event_id, status: "rejected", error: "no result" };
        if (r.status === "accepted" || r.status === "duplicate") {
          await this.store.delete(e.event.event_id);
        } else {
          e.state = "failed";
          e.error = r.error ?? r.status;
          this.lastError = e.error;
          await this.store.put(e);
        }
        this.resolve(e.event.event_id, r as DeliveryResult);
      }
      await this.refresh();
    }
  }

  private schedule(attempts: number) {
    if (this.timer) return;
    const delay = Math.min(this.opts.maxDelayMs, this.opts.baseDelayMs * 2 ** Math.max(0, attempts - 1));
    this.timer = setTimeout(() => {
      this.timer = null;
      void this.flush();
    }, delay);
  }

  private resolve(id: string, r: DeliveryResult) {
    for (const w of this.waiters.get(id) ?? []) w(r);
    this.waiters.delete(id);
  }

  /** Call when connectivity returns (e.g. window 'online'). */
  retryNow() {
    if (this.timer) {
      clearTimeout(this.timer);
      this.timer = null;
    }
    return this.flush();
  }

  /** Move failed events back to pending (after the learner fixes the cause) or discard them explicitly. */
  async retryFailed() {
    for (const e of await this.store.all()) {
      if (e.state === "failed") {
        e.state = "pending";
        e.error = undefined;
        await this.store.put(e);
      }
    }
    await this.refresh();
    return this.flush();
  }

  async failed(): Promise<QueueEntry[]> {
    return (await this.store.all()).filter((e) => e.state === "failed");
  }

  async discard(eventId: string) {
    await this.store.delete(eventId);
    await this.refresh();
  }

  status(): SyncStatus {
    return { ...this.counts, online: this.online, persistent: this.store.persistent, lastError: this.lastError };
  }

  subscribe(fn: (s: SyncStatus) => void): () => void {
    this.listeners.add(fn);
    fn(this.status());
    return () => this.listeners.delete(fn);
  }

  private async refresh() {
    const all = await this.store.all();
    this.counts = {
      pending: all.filter((e) => e.state === "pending").length,
      failed: all.filter((e) => e.state === "failed").length,
    };
    const s = this.status();
    for (const fn of this.listeners) fn(s);
  }
}
