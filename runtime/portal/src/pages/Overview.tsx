import { Empty, ErrorBox, Icon, Loading, Section, StatusBadge, STATUS, useApi, when } from "../ui";

export function targetHref(t: Record<string, any>): string | null {
  switch (t.type) {
    case "lesson": return `#/lessons/${encodeURIComponent(t.id)}`;
    case "practice": return `#/practice/${encodeURIComponent(t.id)}`;
    case "assessment": return t.assessment_id ? `#/assessments/${encodeURIComponent(t.assessment_id)}` : `#/lessons/${encodeURIComponent(t.id)}`;
    case "review": return "#/review";
    default: return null;
  }
}

const ACTION: Record<string, string> = {
  process_evaluations: "Your next step happens with your learning agent",
  resume: "Continue where you stopped",
  misconception_review: "Revisit a misunderstanding",
  review: "Time to recall",
  reassess: "Check it still holds",
  practice: "Practise the weak spot",
  start_lesson: "Begin the next lesson",
  assessment: "Show what you can do",
  independent_practice: "Try it without help",
  extend: "Plan what comes next",
  initialize: "Set up your learning plan",
};

export default function Overview() {
  const { data, error, loading, reload } = useApi("/api/overview");
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  const o = data;
  const [next, ...later] = o.recommendations;
  const goals = o.learner.goals?.filter((g: any) => g.status === "active") ?? [];

  return (
    <>
      <div className="mb-6 flex flex-wrap items-center justify-between gap-2 text-xs text-muted border-b border-line-subtle pb-3">
        <p className="max-w-[72ch]">
          {goals.length ? <><span className="font-medium text-ink-secondary">Working towards:</span> {goals.map((g: any) => g.description).join("; ")}</> : "No goals recorded yet."}
          {o.current_module && <> · <span className="text-ink-secondary">{o.current_module.title}</span></>}
        </p>
        <div className="flex items-center gap-4 tabular-nums">
          <a href="#/review" className="hover:text-ink hover:underline">{o.reviews_due} review{o.reviews_due === 1 ? "" : "s"} due</a>
          {o.pending_evaluations > 0 && <span className="text-warning">{o.pending_evaluations} awaiting evaluation</span>}
        </div>
      </div>

      {next && (
        <header className="mb-10 rounded-lg border border-line bg-surface p-6 md:p-7">
          <p className="text-xs font-semibold uppercase tracking-wider text-accent mb-2">{ACTION[next.kind] ?? "Recommended next"}</p>
          <h1 className="text-[length:var(--los-text-3xl)] font-semibold tracking-tight leading-[1.15] text-ink max-w-[28ch]">{next.title}</h1>
          <p className="mt-3 text-[length:var(--los-text-base)] text-ink-secondary max-w-[64ch] leading-relaxed">{next.reason}</p>
          <div className="mt-5 flex flex-wrap items-center gap-4">
            {targetHref(next.target) && (
              <a className="btn btn-primary" href={targetHref(next.target)!}>
                <span>Open</span>
                <Icon name="arrow-right" className="w-3.5 h-3.5" />
              </a>
            )}
            {next.kind === "process_evaluations" && (
              <p className="text-sm text-ink-secondary max-w-[60ch]">
                Tell your agent: <q>Please check my pending answers.</q> It evaluates them against the rubrics and updates your progress.
              </p>
            )}
            {next.evidence.length > 0 && (
              <span className="text-xs text-muted font-mono">Based on {next.evidence.slice(0, 4).join(", ")}{next.evidence.length > 4 ? "…" : ""}</span>
            )}
          </div>
        </header>
      )}

      {later.length > 0 && (
        <Section title="Also worth doing">
          <ul className="divide-y divide-line-subtle">
            {later.map((r: any, i: number) => (
              <li key={i} className="py-3 flex gap-4 justify-between items-baseline">
                <div>
                  <p className="font-medium text-sm text-ink">
                    {targetHref(r.target) ? <a className="hover:text-accent hover:underline" href={targetHref(r.target)!}>{r.title}</a> : r.title}
                  </p>
                  <p className="text-xs text-muted max-w-[70ch] mt-0.5">{r.reason}</p>
                </div>
                {targetHref(r.target) && (
                  <a href={targetHref(r.target)!} className="text-xs text-muted hover:text-accent shrink-0 inline-flex items-center gap-1">
                    Open <Icon name="chevron-right" className="w-3.5 h-3.5" />
                  </a>
                )}
              </li>
            ))}
          </ul>
        </Section>
      )}

      <div className="grid md:grid-cols-2 gap-x-10">
        <Section title="Progress by module">
          {o.progress.length === 0 ? <Empty>No lessons yet. Ask your agent to build your curriculum.</Empty> : (
            <ul className="space-y-4">
              {o.progress.map((m: any) => <ModuleProgress key={m.module_id ?? "other"} m={m} />)}
            </ul>
          )}
        </Section>
        <Section title="Needs attention">
          {o.attention.length === 0 && o.open_misconceptions.length === 0 ? <Empty>Nothing flagged by the evidence so far.</Empty> : (
            <ul className="divide-y divide-line-subtle">
              {o.open_misconceptions.map((m: any) => (
                <li key={m.id} className="py-2.5 text-sm flex items-start gap-2">
                  <Icon name="alert" className="w-4 h-4 text-warning mt-0.5 shrink-0" />
                  <div>
                    <span className="font-mono text-xs text-warning mr-1.5">{m.id}</span>
                    <span className="text-ink-secondary">{m.description}</span>
                    <span className="text-xs text-muted ml-1.5">({m.severity})</span>
                  </div>
                </li>
              ))}
              {o.attention.map((a: any) => (
                <li key={a.objective_id} className="py-2.5 text-sm flex justify-between items-baseline gap-3">
                  <span className="text-ink-secondary">{a.description}</span>
                  <StatusBadge status={a.status} />
                </li>
              ))}
            </ul>
          )}
          <p className="mt-4 text-xs text-muted">
            <a className="text-accent hover:underline font-medium" href="#/review">{o.reviews_due} review item(s) due now</a>
            <span> · {o.reviews_next_7_days} in the next 7 days · {o.pending_evaluations} answer(s) waiting for evaluation</span>
          </p>
        </Section>
      </div>

      <div className="grid md:grid-cols-2 gap-x-10">
        <Section title="Recent sessions">
          {o.recent_sessions.length === 0 ? <Empty>No sessions yet.</Empty> : (
            <ul className="divide-y divide-line-subtle text-sm">
              {o.recent_sessions.map((s: any) => (
                <li key={s.id} className="py-2 flex justify-between gap-3 items-baseline">
                  <span className="font-medium text-ink">
                    {s.lesson_id ? <a className="hover:text-accent hover:underline" href={`#/lessons/${s.lesson_id}`}>{s.lesson_id}</a> : s.kind}
                  </span>
                  <span className="text-xs text-muted tabular-nums">{s.state.replace("_", " ")} · {when(s.updated_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </Section>
        <Section title="Recent assessment outcomes">
          {o.recent_evaluations.length === 0 ? <Empty>No evaluated evidence yet.</Empty> : (
            <ul className="divide-y divide-line-subtle text-sm">
              {o.recent_evaluations.map((e: any) => (
                <li key={e.id} className="py-2 flex justify-between gap-3 items-baseline">
                  <span className="text-ink-secondary">{e.description ?? e.objective_id}</span>
                  <span className={`text-xs font-medium whitespace-nowrap ${e.outcome === "met" ? "text-success" : e.outcome === "partially_met" ? "text-warning" : "text-muted"}`}>
                    {e.outcome === "met" ? "✓ met" : e.outcome === "partially_met" ? "◐ partly" : "↻ not yet"}
                    {e.independent ? "" : " (assisted)"}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Section>
      </div>
    </>
  );
}

function ModuleProgress({ m }: { m: any }) {
  const order = ["demonstrated_independently", "demonstrated", "requires_review", "developing", "insufficient_evidence", "unassessed"];
  const total = m.objectives || 1;
  return (
    <li>
      <div className="flex justify-between text-sm mb-1.5">
        <span className="font-medium text-ink">{m.title}</span>
        <span className="text-xs text-muted tabular-nums">{m.objectives} objective{m.objectives === 1 ? "" : "s"}</span>
      </div>
      <div className="flex h-1.5 rounded-full overflow-hidden bg-neutral-soft" aria-hidden="true">
        {order.map((s) => m.objective_status[s] ? (
          <span key={s} style={{ width: `${(m.objective_status[s] / total) * 100}%` }}
            className={s.startsWith("demonstrated") ? "bg-success" : s === "requires_review" ? "bg-info" : s === "developing" ? "bg-warning" : "bg-line-strong"} />
        ) : null)}
      </div>
      <p className="text-xs text-muted mt-1.5">
        {order.filter((s) => m.objective_status[s]).map((s) => `${STATUS[s].icon} ${m.objective_status[s]} ${STATUS[s].label.toLowerCase()}`).join(" · ") || "No objectives"}
      </p>
    </li>
  );
}
