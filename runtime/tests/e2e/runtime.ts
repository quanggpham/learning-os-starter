// Starts a real Learning OS runtime on a temporary copy of an example workspace, and runs `los` commands
// against it the way a learning agent would.
import { type ChildProcess, execFileSync, spawn } from "node:child_process";
import { existsSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import type { Page } from "@playwright/test";

const ROOT = resolve(import.meta.dirname, "../../..");
const PYTHON = [join(ROOT, ".venv/Scripts/python.exe"), join(ROOT, ".venv/bin/python")].find(existsSync) ?? "python";

export class Runtime {
  proc: ChildProcess | null = null;
  workspace: string;
  url: string;

  constructor(public example = "devops", public port = 8800 + Math.floor(Math.random() * 400)) {
    this.workspace = join(mkdtempSync(join(tmpdir(), "los-e2e-")), "ws");
    this.url = `http://127.0.0.1:${port}`;
    this.los("demo", example, this.workspace);
  }

  /** Run `los` against this workspace; returns parsed JSON when the command prints JSON. */
  los(...args: string[]): any {
    const ws = args[0] === "demo" ? [] : ["--workspace", this.workspace];
    const out = execFileSync(PYTHON, ["-m", "learning_os", ...ws, ...args], { encoding: "utf-8", env: { ...process.env, PYTHONIOENCODING: "utf-8" } });
    try { return JSON.parse(out); } catch { return out; }
  }

  async start() {
    this.proc = spawn(PYTHON, ["-m", "learning_os", "--workspace", this.workspace, "serve", "--port", String(this.port)], { stdio: "ignore" });
    for (let i = 0; i < 100; i++) {
      try {
        if ((await fetch(`${this.url}/api/health`)).ok) return;
      } catch { /* not up yet */ }
      await new Promise((r) => setTimeout(r, 150));
    }
    throw new Error("runtime did not start");
  }

  async stop() {
    if (!this.proc) return;
    const p = this.proc;
    this.proc = null;
    await new Promise<void>((done) => { p.once("exit", () => done()); p.kill(); });
  }
}

/** Authenticated API call from inside the portal page (uses the token the runtime injected). */
export function portalApi(page: Page, path: string, init: { method?: string; json?: unknown } = {}) {
  return page.evaluate(async ({ path, init }) => {
    const token = document.querySelector<HTMLMetaElement>('meta[name="los-token"]')!.content;
    const res = await fetch(path, {
      method: init.method ?? "GET",
      headers: { "X-LOS-Token": token, ...(init.json ? { "Content-Type": "application/json" } : {}) },
      body: init.json ? JSON.stringify(init.json) : undefined,
    });
    return { status: res.status, body: await res.json() };
  }, { path, init });
}
