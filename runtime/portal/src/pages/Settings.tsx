import { useEffect, useState } from "react";
import { api, queue } from "../api";
import type { QueueEntry } from "../../../sdk/src/queue";
import { ErrorBox, Loading, PageHeader, Section, useApi, useSyncStatus, when } from "../ui";

type Theme = "light" | "dark" | "system";
export const currentTheme = (): Theme => (localStorage.getItem("los.theme") as Theme) ?? "system";
export function applyTheme(theme: Theme = currentTheme()) {
  if (theme === "system") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = theme;
}

export default function Settings() {
  return (
    <>
      <PageHeader title="Settings" intro="Your profile, the look of the portal, and everything about your data: it lives in this workspace and nowhere else." />
      <Profile />
      <Appearance />
      <SyncRecords />
      <Runtime />
      <Backups />
      <Privacy />
    </>
  );
}

function Profile() {
  const { data, error, loading, reload } = useApi("/api/learner");
  const [form, setForm] = useState<any>(null);
  const [goal, setGoal] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  useEffect(() => {
    if (data) setForm({ display_name: data.display_name ?? "", language: data.language ?? "", weekly_minutes: data.weekly_minutes ?? "",
      prior_knowledge: data.prior_knowledge ?? "", intended_outcomes: data.intended_outcomes ?? "", constraints: data.constraints_text ?? "" });
  }, [data]);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!form) return null;
  const save = async (extra: any = {}) => {
    try {
      await api("/api/learner", { method: "PUT", json: { ...form, weekly_minutes: form.weekly_minutes === "" ? undefined : Number(form.weekly_minutes), ...extra } });
      setMsg("Saved.");
      reload();
    } catch (e) { setMsg(e instanceof Error ? e.message : String(e)); }
  };
  const field = (key: string, label: string, area = false) => (
    <label className="block mb-4"><span className="block text-sm font-medium mb-1">{label}</span>
      {area ? <textarea className="field min-h-20" value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />
        : <input className="field" value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} />}
    </label>
  );
  return (
    <Section title="Learner profile">
      <form className="max-w-xl" onSubmit={(e) => { e.preventDefault(); void save(); }}>
        {field("display_name", "Name")}
        {field("language", "Preferred language")}
        <label className="block mb-4"><span className="block text-sm font-medium mb-1">Minutes per week for learning</span>
          <input className="field max-w-40" type="number" min={0} max={10080} value={form.weekly_minutes} onChange={(e) => setForm({ ...form, weekly_minutes: e.target.value })} />
        </label>
        {field("prior_knowledge", "What you already know", true)}
        {field("intended_outcomes", "What you want to be able to do", true)}
        {field("constraints", "Constraints (time, tools, accessibility)", true)}
        <button className="btn btn-primary" type="submit">Save profile</button>
        {msg && <span role="status" className="ml-3 text-sm">{msg}</span>}
      </form>
      <h3 className="font-semibold mt-8 mb-2">Goals</h3>
      <ul className="divide-y divide-line max-w-xl">
        {data.goals.map((g: any) => (
          <li key={g.id} className="py-2 flex justify-between gap-3 text-sm">
            <span className={g.status === "active" ? "" : "text-muted line-through"}>{g.description}</span>
            <select className="field !w-auto !py-1" aria-label={`Status of goal: ${g.description}`} value={g.status}
              onChange={(e) => void save({ goals: [{ ...g, status: e.target.value }] })}>
              <option value="active">Active</option><option value="achieved">Achieved</option><option value="dropped">Dropped</option>
            </select>
          </li>
        ))}
      </ul>
      <form className="flex gap-2 mt-3 max-w-xl" onSubmit={(e) => { e.preventDefault(); if (goal.trim()) void save({ goals: [goal.trim()] }).then(() => setGoal("")); }}>
        <input className="field" placeholder="Add a goal, e.g. Debug container networking on my own" aria-label="New goal" value={goal} onChange={(e) => setGoal(e.target.value)} />
        <button className="btn" type="submit">Add</button>
      </form>
    </Section>
  );
}

function Appearance() {
  const [theme, setTheme] = useState<Theme>(currentTheme());
  const choose = (t: Theme) => { localStorage.setItem("los.theme", t); applyTheme(t); setTheme(t); };
  return (
    <Section title="Appearance">
      <fieldset className="flex gap-4">
        <legend className="sr-only">Theme</legend>
        {(["system", "light", "dark"] as Theme[]).map((t) => (
          <label key={t} className="flex items-center gap-2 capitalize">
            <input type="radio" name="theme" checked={theme === t} onChange={() => choose(t)} />{t === "system" ? "Match my system" : t}
          </label>
        ))}
      </fieldset>
      <p className="text-sm text-muted mt-2">Lessons opened after a change use the same theme.</p>
    </Section>
  );
}

function SyncRecords() {
  const status = useSyncStatus();
  const [failed, setFailed] = useState<QueueEntry[]>([]);
  useEffect(() => { void queue.failed().then(setFailed); }, [status.failed, status.pending]);
  return (
    <Section title="Sync">
      <p className="text-sm mb-3">
        {status.pending ? `◌ ${status.pending} record(s) waiting to be sent.` : "✓ All learning records have reached the runtime."}
        {status.persistent ? " Unsent records are kept in this browser until they are delivered." : " ! This browser does not allow storage: keep this tab open until records are sent."}
      </p>
      {failed.length > 0 && (
        <>
          <p className="text-sm text-danger mb-2">The runtime refused these records. Nothing was lost: retry them (for example after restarting the runtime) or discard them.</p>
          <ul className="divide-y divide-line text-sm mb-3">
            {failed.map((f) => (
              <li key={f.event.event_id} className="py-2 flex justify-between gap-3">
                <span>{f.event.event_type} · {when(f.event.occurred_at)} · <span className="text-danger">{f.error}</span></span>
                <button className="btn" onClick={async () => { await queue.discard(f.event.event_id); setFailed(await queue.failed()); }}>Discard</button>
              </li>
            ))}
          </ul>
          <button className="btn" onClick={() => void queue.retryFailed()}>Retry all</button>
        </>
      )}
    </Section>
  );
}

function Runtime() {
  const { data, error, reload } = useApi("/api/runtime");
  const [scan, setScan] = useState<any>(null);
  if (error) return <Section title="Runtime"><ErrorBox message={error} onRetry={reload} /></Section>;
  if (!data) return null;
  const content = scan ?? data.content;
  return (
    <Section title="Runtime and content">
      <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm mb-4">
        <dt className="text-muted">Version</dt><dd>{data.version}</dd>
        <dt className="text-muted">Workspace</dt><dd>{data.workspace}</dd>
        <dt className="text-muted">Domain</dt><dd>{data.domain || "not set yet"}</dd>
        <dt className="text-muted">Address</dt><dd>http://{data.host}:{data.port} (this computer only)</dd>
        <dt className="text-muted">Evaluation of written answers</dt><dd>{data.evaluation_mode === "manual" ? "By your agent when you ask" : data.evaluation_mode}</dd>
      </dl>
      {content?.errors?.length > 0 ? (
        <div role="alert" className="text-sm text-danger mb-3">
          <p>Some learning content is invalid and was not loaded:</p>
          <ul className="list-disc pl-5">{content.errors.map((e: string) => <li key={e}>{e}</li>)}</ul>
        </div>
      ) : <p className="text-sm mb-3">✓ Learning content is valid.</p>}
      <button className="btn" onClick={async () => setScan(await api("/api/content/rescan", { method: "POST" }))}>Rescan learning content</button>
    </Section>
  );
}

function Backups() {
  const { data, reload } = useApi("/api/backups");
  const [msg, setMsg] = useState<string | null>(null);
  const [restoring, setRestoring] = useState<string | null>(null);
  const [confirm, setConfirm] = useState("");
  const run = async (fn: () => Promise<any>, ok: string) => {
    try { await fn(); setMsg(ok); reload(); } catch (e) { setMsg(e instanceof Error ? e.message : String(e)); }
  };
  const download = async () => {
    const blob: Blob = await api("/api/export");
    const a = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: "learning-os-export.zip" });
    a.click();
    URL.revokeObjectURL(a.href);
  };
  return (
    <Section title="Backups and export">
      <div className="flex flex-wrap gap-3 mb-4">
        <button className="btn" onClick={() => run(() => api("/api/backups", { method: "POST" }), "Backup created.")}>Create backup now</button>
        <button className="btn" onClick={() => run(download, "Export downloaded.")}>Download all my data (zip)</button>
      </div>
      {msg && <p role="status" className="text-sm mb-3">{msg}</p>}
      {data?.length ? (
        <ul className="divide-y divide-line text-sm">
          {data.map((b: any) => (
            <li key={b.name} className="py-2">
              <div className="flex justify-between gap-3">
                <span>{b.name} <span className="text-muted">· {(b.size / 1024).toFixed(0)} KB · {when(b.created_at)}</span></span>
                <button className="text-accent hover:underline" onClick={() => { setRestoring(b.name); setConfirm(""); }}>Restore…</button>
              </div>
              {restoring === b.name && (
                <form className="mt-2 flex flex-wrap gap-2 items-center" onSubmit={(e) => {
                  e.preventDefault();
                  void run(() => api("/api/backups/restore", { method: "POST", json: { name: b.name, confirm } }), "Restored. A safety backup of the previous state was made first.");
                  setRestoring(null);
                }}>
                  <label className="text-sm">Replaces your current learning records. Type RESTORE to confirm
                    <input className="field !w-40 ml-2" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
                  </label>
                  <button className="btn btn-danger" disabled={confirm !== "RESTORE"} type="submit">Restore this backup</button>
                </form>
              )}
            </li>
          ))}
        </ul>
      ) : <p className="text-sm text-muted">No backups yet.</p>}
    </Section>
  );
}

function Privacy() {
  const PHRASE = "DELETE MY LEARNING DATA";
  const [confirm, setConfirm] = useState("");
  const [backups, setBackups] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const del = async () => {
    try {
      await api("/api/privacy/delete", { method: "POST", json: { confirm, include_backups: backups } });
      sessionStorage.clear();
      setMsg("Your learning records were deleted. Lessons and content files are kept.");
      setConfirm("");
    } catch (e) { setMsg(e instanceof Error ? e.message : String(e)); }
  };
  return (
    <Section title="Delete learning data">
      <p className="text-sm max-w-[70ch] mb-3">Removes your profile, sessions, answers, evaluations, reviews and misconceptions from this workspace. Lesson content in <code>learning/</code> is not touched. This cannot be undone unless you keep a backup.</p>
      <label className="flex items-center gap-2 text-sm mb-3"><input type="checkbox" checked={backups} onChange={(e) => setBackups(e.target.checked)} /> Also delete all backups</label>
      <label className="block text-sm mb-2">Type <strong>{PHRASE}</strong> to confirm
        <input className="field max-w-sm mt-1" value={confirm} onChange={(e) => setConfirm(e.target.value)} />
      </label>
      <button className="btn btn-danger" disabled={confirm !== PHRASE} onClick={del}>Delete my learning data</button>
      {msg && <p role="status" className="text-sm mt-3">{msg}</p>}
    </Section>
  );
}
