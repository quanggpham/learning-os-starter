// Shared portal UI primitives. Status is always shown with a symbol and a word, never colour alone.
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

export type IconName =
  | "brand"
  | "overview"
  | "curriculum"
  | "lessons"
  | "practice"
  | "review"
  | "assessments"
  | "knowledge"
  | "analytics"
  | "settings"
  | "sun"
  | "moon"
  | "monitor"
  | "chevron-right"
  | "arrow-right"
  | "alert"
  | "check"
  | "focus"
  | "external";

export function Icon({ name, className = "w-4 h-4 shrink-0" }: { name: IconName; className?: string }) {
  const props = {
    viewBox: "0 0 16 16",
    fill: "none",
    stroke: "currentColor",
    strokeWidth: 1.5,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
    className,
    "aria-hidden": true as const,
  };
  switch (name) {
    case "brand":
      return (
        <svg {...props}>
          <rect x="2.25" y="2.25" width="11.5" height="11.5" rx="2.5" />
          <path d="M5.5 5.5v5h5" />
          <circle cx="10.25" cy="5.75" r="1" fill="currentColor" stroke="none" />
        </svg>
      );
    case "overview":
      return (
        <svg {...props}>
          <rect x="2.25" y="2.25" width="4.75" height="4.75" rx="1" />
          <rect x="9" y="2.25" width="4.75" height="4.75" rx="1" />
          <rect x="2.25" y="9" width="4.75" height="4.75" rx="1" />
          <rect x="9" y="9" width="4.75" height="4.75" rx="1" />
        </svg>
      );
    case "curriculum":
      return (
        <svg {...props}>
          <circle cx="3.5" cy="4" r="1.5" />
          <circle cx="3.5" cy="12" r="1.5" />
          <circle cx="12.5" cy="8" r="1.5" />
          <path d="M5 4.5 11 7.5M5 11.5 11 8.5" />
        </svg>
      );
    case "lessons":
      return (
        <svg {...props}>
          <path d="M2.5 3.5h4.25c.7 0 1.25.55 1.25 1.25v8.25c0-.55-.45-1-1-1H2.5V3.5Z" />
          <path d="M13.5 3.5H9.25C8.55 3.5 8 4.05 8 4.75v8.25c0-.55.45-1 1-1h4.5V3.5Z" />
        </svg>
      );
    case "practice":
      return (
        <svg {...props}>
          <path d="M5.5 4.5 2.5 8l3 3.5M10.5 4.5 13.5 8l-3 3.5M8.75 3.5 7.25 12.5" />
        </svg>
      );
    case "review":
      return (
        <svg {...props}>
          <path d="M13 7.5A5 5 0 1 0 11.75 11" />
          <path d="M13.25 4.5v3h-3" />
        </svg>
      );
    case "assessments":
      return (
        <svg {...props}>
          <rect x="3" y="2.25" width="10" height="11.5" rx="1.5" />
          <path d="M5.75 6.25h4.5M5.75 9.25h3" />
        </svg>
      );
    case "knowledge":
      return (
        <svg {...props}>
          <path d="M4 2.5h8v11H4a1.25 1.25 0 0 1-1.25-1.25v-8.5A1.25 1.25 0 0 1 4 2.5Z" />
          <path d="M5.75 6h4.25M5.75 8.75h3" />
        </svg>
      );
    case "analytics":
      return (
        <svg {...props}>
          <path d="M3 13V9.5M8 13V4.5M13 13V7" />
        </svg>
      );
    case "settings":
      return (
        <svg {...props}>
          <circle cx="8" cy="8" r="2.25" />
          <path d="M8 2.25v1.5M8 12.25v1.5M2.25 8h1.5M12.25 8h1.5M3.9 3.9l1.05 1.05M11.05 11.05l1.05 1.05M12.1 3.9l-1.05 1.05M4.95 11.05 3.9 12.1" />
        </svg>
      );
    case "sun":
      return (
        <svg {...props}>
          <circle cx="8" cy="8" r="2.75" />
          <path d="M8 2v1.25M8 12.75V14M2 8h1.25M12.75 8H14M3.75 3.75l.9.9M11.35 11.35l.9.9M12.25 3.75l-.9.9M4.65 11.35l-.9.9" />
        </svg>
      );
    case "moon":
      return (
        <svg {...props}>
          <path d="M12.75 9.8A5.25 5.25 0 0 1 6.2 3.25a5.25 5.25 0 1 0 6.55 6.55Z" />
        </svg>
      );
    case "monitor":
      return (
        <svg {...props}>
          <rect x="2" y="2.75" width="12" height="8" rx="1.25" />
          <path d="M5.5 13.25h5M8 10.75v2.5" />
        </svg>
      );
    case "chevron-right":
      return (
        <svg {...props}>
          <path d="M6 3.75 10.25 8 6 12.25" />
        </svg>
      );
    case "arrow-right":
      return (
        <svg {...props}>
          <path d="M3 8h10M9.5 4.5 13 8l-3.5 3.5" />
        </svg>
      );
    case "alert":
      return (
        <svg {...props}>
          <path d="M8 2.5 14 13H2L8 2.5Z" />
          <path d="M8 6.5v3M8 11.25h.01" />
        </svg>
      );
    case "check":
      return (
        <svg {...props}>
          <path d="M3.25 8.5 6.25 11.5 12.75 4.5" />
        </svg>
      );
    case "focus":
      return (
        <svg {...props}>
          <path d="M5.5 2.5H3a.5.5 0 0 0-.5.5v2.5M10.5 2.5H13a.5.5 0 0 1 .5.5v2.5M5.5 13.5H3a.5.5 0 0 1-.5-.5v-2.5M10.5 13.5H13a.5.5 0 0 0 .5-.5v-2.5" />
        </svg>
      );
    case "external":
      return (
        <svg {...props}>
          <path d="M9.5 2.75h3.75V6.5M13 3 7.5 8.5M12 9.5v3.25a.75.75 0 0 1-.75.75h-8a.75.75 0 0 1-.75-.75v-8A.75.75 0 0 1 3.25 4H6.5" />
        </svg>
      );
  }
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
    <span className={`inline-flex items-center gap-1.5 whitespace-nowrap text-xs font-medium ${s.cls}`} title={s.help}>
      <span aria-hidden="true">{s.icon}</span>
      {s.label}
    </span>
  );
}

export const BLOOM = ["remember", "understand", "apply", "analyze", "evaluate", "create"];

/** Bloom ladder: the target levels of a concept's objectives, each with its evidence-based status. */
export function BloomLadder({ objectives }: { objectives: { bloom: string; status: string; id: string }[] }) {
  return (
    <ol className="flex flex-wrap gap-1.5 text-xs" aria-label="Cognitive levels for this lesson">
      {BLOOM.map((level) => {
        const objs = objectives.filter((o) => o.bloom === level);
        if (!objs.length) return (
          <li key={level} className="px-2 py-0.5 rounded-xs text-muted/55 capitalize" aria-hidden="true">{level}</li>
        );
        const s = STATUS[objs[objs.length - 1].status] ?? STATUS.unassessed;
        return (
          <li key={level} className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded-xs bg-surface border border-line">
            <span className="capitalize font-medium text-ink">{level}</span>
            <span className={s.cls}>{s.icon} {s.label}</span>
          </li>
        );
      })}
    </ol>
  );
}

export function Breadcrumbs({ items }: { items: { label: string; href?: string }[] }) {
  return (
    <nav aria-label="Breadcrumb" className="mb-3">
      <ol className="flex flex-wrap items-center gap-1.5 text-xs text-muted">
        {items.map((item, idx) => (
          <li key={idx} className="inline-flex items-center gap-1.5">
            {idx > 0 && <Icon name="chevron-right" className="w-3.5 h-3.5 text-muted/60" />}
            {item.href ? <a href={item.href} className="hover:text-ink hover:underline">{item.label}</a>
              : <span className="text-ink-secondary font-medium">{item.label}</span>}
          </li>
        ))}
      </ol>
    </nav>
  );
}

export function PageHeader({ title, intro, eyebrow, children }: { title: string; intro?: ReactNode; eyebrow?: string; children?: ReactNode }) {
  return (
    <header className="mb-8 pb-6 border-b border-line">
      {eyebrow && <p className="text-xs font-semibold uppercase tracking-wider text-muted mb-1.5">{eyebrow}</p>}
      <h1 className="text-[length:var(--los-text-2xl)] font-semibold tracking-tight leading-tight text-ink">{title}</h1>
      {intro && <p className="mt-2 text-sm text-muted max-w-[66ch] leading-relaxed">{intro}</p>}
      {children}
    </header>
  );
}

export function Section({ title, children, aside }: { title: string; children: ReactNode; aside?: ReactNode }) {
  return (
    <section className="mb-10" aria-label={title}>
      <div className="flex items-baseline justify-between gap-4 border-b border-line pb-2 mb-4">
        <h2 className="text-[length:var(--los-text-base)] font-semibold text-ink tracking-tight">{title}</h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-md border border-dashed border-line bg-bg-subtle/60 px-4 py-5 text-sm text-muted max-w-[66ch]">
      {children}
    </div>
  );
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="rounded-md border border-danger-border bg-danger-soft text-danger px-4 py-3 my-4 flex items-center justify-between gap-4 text-sm">
      <span className="flex items-center gap-2"><Icon name="alert" className="w-4 h-4 shrink-0" /><span>{message}</span></span>
      {onRetry && <button className="btn btn-sm" onClick={onRetry}>Try again</button>}
    </div>
  );
}

export function Loading() {
  return (
    <div className="flex items-center gap-2.5 text-sm text-muted py-6" role="status">
      <span className="inline-block w-3.5 h-3.5 rounded-full border-2 border-line-strong border-t-accent animate-spin" aria-hidden="true" />
      <span>Loading…</span>
    </div>
  );
}

const md = new MarkdownIt({ html: false, linkify: true, typographer: true });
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
      className={`px-5 py-2 border-b text-xs flex flex-wrap gap-x-4 gap-y-1 items-center ${s.failed ? "bg-danger-soft border-danger-border text-danger" : "bg-warning-soft border-warning-border text-warning"}`}>
      {s.pending > 0 && <span>◌ {s.pending} learning record(s) saved in this browser, waiting to reach the runtime{s.online ? "" : " (runtime unreachable)"}.</span>}
      {s.failed > 0 && <span>! {s.failed} record(s) were refused by the runtime. Review them in Settings → Sync.</span>}
      {!s.persistent && <span>! This browser blocks storage: unsent records would be lost if you close the tab.</span>}
      {s.pending > 0 && <button className="btn btn-sm" onClick={() => void queue.retryNow()}>Retry now</button>}
    </div>
  );
}

export function when(iso?: string | null) {
  if (!iso) return "—";
  const d = new Date(iso);
  return d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}
