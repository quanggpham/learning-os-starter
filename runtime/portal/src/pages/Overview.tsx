import { Empty, ErrorBox, Loading, Section, StatusBadge, STATUS, useApi, when } from "../ui";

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
      <header className="mb-14">
        <p className="text-muted mb-3">
          {goals.length ? <>Working towards: {goals.map((g: any) => g.description).join("; ")}</> : "No goals recorded yet."}
          {o.current_module && <> · Current module: {o.current_module.title}</>}
        </p>
        {next && (
          <div>
            <p className="text-muted text-sm mb-1">{ACTION[next.kind] ?? "Next"}</p>
            <h1 className="text-[length:var(--los-text-3xl)] font-bold tracking-tight leading-[1.08] max-w-[22ch]">{next.title}</h1>
            <p className="mt-4 text-[length:var(--los-text-lg)] text-muted max-w-[60ch]">{next.reason}</p>
            <div className="mt-6 flex flex-wrap items-center gap-3">
              {targetHref(next.target) && <a className="btn btn-primary" href={targetHref(next.target)!}>Open</a>}
              {next.kind === "process_evaluations" && (
                <p className="text-sm max-w-[60ch]">Tell your agent: <q>Please check my pending answers.</q> It evaluates them against the rubrics and updates your progress.</p>
              )}
              {next.evidence.length > 0 && <span className="text-xs text-muted">Based on {next.evidence.slice(0, 4).join(", ")}{next.evidence.length > 4 ? "…" : ""}</span>}
            </div>
          </div>
        )}
      </header>

      {later.length > 0 && (
        <Section title="Also worth doing">
          <ul className="divide-y divide-line">
            {later.map((r: any, i: number) => (
              <li key={i} className="py-3 flex gap-4 justify-between items-start">
                <div>
                  <p className="font-medium">{targetHref(r.target) ? <a className="hover:underline" href={targetHref(r.target)!}>{r.title}</a> : r.title}</p>
                  <p className="text-sm text-muted max-w-[70ch]">{r.reason}</p>
                </div>
              </li>
            ))}
          </ul>
        </Section>
      )}

      <div className="grid md:grid-cols-2 gap-x-12">
        <Section title="Progress by module">
          {o.progress.length === 0 ? <Empty>No lessons yet. Ask your agent to build your curriculum.</Empty> : (
            <ul className="space-y-4">
              {o.progress.map((m: any) => <ModuleProgress key={m.module_id ?? "other"} m={m} />)}
            </ul>
          )}
        </Section>
        <Section title="Needs attention">
          {o.attention.length === 0 && o.open_misconceptions.length === 0 ? <Empty>Nothing flagged by the evidence so far.</Empty> : (
            <ul className="divide-y divide-line">
              {o.open_misconceptions.map((m: any) => (
                <li key={m.id} className="py-2 text-sm"><span className="text-warning">⚠ {m.id}</span> {m.description} <span className="text-muted">({m.severity})</span></li>
              ))}
              {o.attention.map((a: any) => (
                <li key={a.objective_id} className="py-2 text-sm flex justify-between gap-3"><span>{a.description}</span><StatusBadge status={a.status} /></li>
              ))}
            </ul>
          )}
          <p className="mt-4 text-sm">
            <a className="text-accent hover:underline" href="#/review">{o.reviews_due} review item(s) due now</a>
            <span className="text-muted"> · {o.reviews_next_7_days} in the next 7 days · {o.pending_evaluations} answer(s) waiting for evaluation</span>
          </p>
        </Section>
      </div>

      <div className="grid md:grid-cols-2 gap-x-12">
        <Section title="Recent sessions">
          {o.recent_sessions.length === 0 ? <Empty>No sessions yet.</Empty> : (
            <ul className="divide-y divide-line text-sm">
              {o.recent_sessions.map((s: any) => (
                <li key={s.id} className="py-2 flex justify-between gap-3">
                  <span>{s.lesson_id ? <a className="hover:underline" href={`#/lessons/${s.lesson_id}`}>{s.lesson_id}</a> : s.kind}</span>
                  <span className="text-muted">{s.state.replace("_", " ")} · {when(s.updated_at)}</span>
                </li>
              ))}
            </ul>
          )}
        </Section>
        <Section title="Recent assessment outcomes">
          {o.recent_evaluations.length === 0 ? <Empty>No evaluated evidence yet.</Empty> : (
            <ul className="divide-y divide-line text-sm">
              {o.recent_evaluations.map((e: any) => (
                <li key={e.id} className="py-2 flex justify-between gap-3">
                  <span>{e.description ?? e.objective_id}</span>
                  <span className="whitespace-nowrap">{e.outcome === "met" ? "✓ met" : e.outcome === "partially_met" ? "◐ partly" : "↻ not yet"}{e.independent ? "" : " (assisted)"}</span>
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
      <div className="flex justify-between text-sm mb-1"><span className="font-medium">{m.title}</span><span className="text-muted">{m.objectives} objectives</span></div>
      <div className="flex h-2 rounded-full overflow-hidden bg-neutral-soft" aria-hidden="true">
        {order.map((s) => m.objective_status[s] ? (
          <span key={s} style={{ width: `${(m.objective_status[s] / total) * 100}%` }}
            className={s.startsWith("demonstrated") ? "bg-success" : s === "requires_review" ? "bg-info" : s === "developing" ? "bg-warning" : "bg-line-strong"} />
        ) : null)}
      </div>
      <p className="text-xs text-muted mt-1">
        {order.filter((s) => m.objective_status[s]).map((s) => `${STATUS[s].icon} ${m.objective_status[s]} ${STATUS[s].label.toLowerCase()}`).join(" · ") || "No objectives"}
      </p>
    </li>
  );
}
