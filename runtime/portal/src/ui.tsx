// Shared portal components. Status is always shown with a symbol and a word, never colour alone.
import MarkdownIt from "markdown-it";
import { type ReactNode, useCallback, useEffect, useState } from "react";
import { api, queue } from "./api";
import type { SyncStatus } from "../../sdk/src/protocol";

export function useApi<T = any>(path: string | null, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const load = useCallback(async () => {
    if (!path) return;
    setLoading(true);
    try {
      setData(await api<T>(path));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, ...deps]);
  useEffect(() => void load(), [load]);
  return { data, error, loading, reload: load };
}

export const STATUS: Record<string, { label: string; icon: string; cls: string; help: string }> = {
  unassessed: { label: "Not assessed", icon: "○", cls: "text-muted", help: "No evidence yet. That is not the same as not knowing it." },
  insufficient_evidence: { label: "Needs evidence", icon: "◌", cls: "text-muted", help: "Some evidence, but not enough for this level (or still waiting for evaluation)." },
  developing: { label: "Developing", icon: "◐", cls: "text-warning", help: "Latest evidence shows partial or not-yet-met." },
  demonstrated: { label: "Demonstrated", icon: "●", cls: "text-success", help: "Met, with some assistance." },
  demonstrated_independently: { label: "Independent", icon: "★", cls: "text-success", help: "Met without hints or prompting." },
  requires_review: { label: "Review needed", icon: "↻", cls: "text-info", help: "Demonstrated before; retention or later evidence says revisit it." },
};

export function StatusBadge({ status }: { status: string }) {
  const s = STATUS[status] ?? STATUS.unassessed;
  return (
    <span className={`inline-flex items-center gap-1 whitespace-nowrap text-sm font-medium ${s.cls}`} title={s.help}>
      <span aria-hidden="true">{s.icon}</span>
      {s.label}
    </span>
  );
}

export const BLOOM = ["remember", "understand", "apply", "analyze", "evaluate", "create"];

/** Bloom ladder: the target levels of a concept's objectives, each with its evidence-based status. */
export function BloomLadder({ objectives }: { objectives: { bloom: string; status: string; id: string }[] }) {
  return (
    <ol className="flex flex-wrap gap-x-1 gap-y-1 text-xs" aria-label="Cognitive levels for this lesson">
      {BLOOM.map((level) => {
        const objs = objectives.filter((o) => o.bloom === level);
        if (!objs.length) return (
          <li key={level} className="px-2 py-1 rounded-sm text-muted/60" aria-hidden="true">{level}</li>
        );
        const s = STATUS[objs[objs.length - 1].status] ?? STATUS.unassessed;
        return (
          <li key={level} className="px-2 py-1 rounded-sm bg-surface border border-line">
            <span className="capitalize">{level}</span> <span className={s.cls}>{s.icon} {s.label}</span>
          </li>
        );
      })}
    </ol>
  );
}

export function PageHeader({ title, intro, children }: { title: string; intro?: ReactNode; children?: ReactNode }) {
  return (
    <header className="mb-10">
      <h1 className="text-[length:var(--los-text-2xl)] font-bold tracking-tight leading-tight">{title}</h1>
      {intro && <p className="mt-2 text-muted max-w-[64ch]">{intro}</p>}
      {children}
    </header>
  );
}

export function Section({ title, children, aside }: { title: string; children: ReactNode; aside?: ReactNode }) {
  return (
    <section className="mb-12" aria-label={title}>
      <div className="flex items-baseline justify-between gap-4 border-b border-line pb-2 mb-4">
        <h2 className="text-[length:var(--los-text-lg)] font-semibold">{title}</h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="text-muted py-6">{children}</div>;
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="rounded-md bg-danger-soft text-danger px-4 py-3 my-4 flex items-center justify-between gap-4">
      <span>{message}</span>
      {onRetry && <button className="btn" onClick={onRetry}>Try again</button>}
    </div>
  );
}

export function Loading() {
  return <p className="text-muted" role="status">Loading…</p>;
}

const md = new MarkdownIt({ html: false, linkify: true, typographer: true });
// Links in notes leave the portal in a new tab without referrer.
const defaultLink = md.renderer.rules.link_open ?? ((t, i, o, _e, s) => s.renderToken(t, i, o));
md.renderer.rules.link_open = (tokens, idx, options, env, self) => {
  tokens[idx].attrSet("target", "_blank");
  tokens[idx].attrSet("rel", "noreferrer noopener");
  return defaultLink(tokens, idx, options, env, self);
};

/** Markdown with raw HTML disabled: agent-written notes cannot inject markup into the trusted portal. */
export function Markdown({ source }: { source: string }) {
  return <div className="prose-los" dangerouslySetInnerHTML={{ __html: md.render(source) }} />;
}

export function useSyncStatus(): SyncStatus {
  const [s, set] = useState<SyncStatus>(queue.status());
  useEffect(() => queue.subscribe(set), []);
  return s;
}

/** Always-visible persistence status: learners must know when records are not yet saved. */
export function SyncBanner() {
  const s = useSyncStatus();
  if (!s.pending && !s.failed && s.persistent) return null;
  return (
    <div role="status" aria-live="polite"
      className={`px-4 py-2 text-sm flex flex-wrap gap-x-4 gap-y-1 items-center ${s.failed ? "bg-danger-soft text-danger" : "bg-warning-soft text-warning"}`}>
      {s.pending > 0 && <span>◌ {s.pending} learning record(s) saved in this browser, waiting to reach the runtime{s.online ? "" : " (runtime unreachable)"}.</span>}
      {s.failed > 0 && <span>! {s.failed} record(s) were refused by the runtime. Review them in Settings → Sync.</span>}
      {!s.persistent && <span>! This browser blocks storage: unsent records would be lost if you close the tab.</span>}
      {s.pending > 0 && <button className="btn" onClick={() => void queue.retryNow()}>Retry now</button>}
    </div>
  );
}

export function when(iso?: string | null) {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}
