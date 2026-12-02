import { BloomLadder, Empty, ErrorBox, Loading, PageHeader, Section, STATUS, StatusBadge, useApi } from "../ui";

/** One status per concept, summarising its objectives (the weakest signal wins). */
export function conceptStatus(statuses: string[]): string {
  if (!statuses.length) return "unassessed";
  for (const s of ["developing", "requires_review", "insufficient_evidence"]) if (statuses.includes(s)) return s;
  if (statuses.every((s) => s === "demonstrated_independently")) return "demonstrated_independently";
  if (statuses.every((s) => s.startsWith("demonstrated"))) return "demonstrated";
  return statuses.some((s) => s !== "unassessed") ? "insufficient_evidence" : "unassessed";
}

export default function Curriculum() {
  const { data, error, loading, reload } = useApi("/api/curriculum");
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  const { modules, concepts, relationships, lessons, plan } = data;
  if (!lessons.length && !concepts.length) {
    return (
      <>
        <PageHeader title="Curriculum" />
        <Empty>No curriculum yet. Tell your agent what you want to learn and why; it will propose modules, concepts and a first lesson.</Empty>
      </>
    );
  }
  const statusOf: Record<string, string> = {};
  for (const c of concepts) {
    statusOf[c.id] = conceptStatus(lessons.flatMap((l: any) => l.objectives).filter((o: any) => o.concept_id === c.id).map((o: any) => o.status));
  }
  const groups = [...modules.map((m: any) => ({ ...m, lessons: lessons.filter((l: any) => l.module_id === m.id) })),
    ...(lessons.some((l: any) => !modules.find((m: any) => m.id === l.module_id))
      ? [{ id: "_other", title: "Other lessons", description: "", lessons: lessons.filter((l: any) => !modules.find((m: any) => m.id === l.module_id)) }] : [])];

  return (
    <>
      <PageHeader title="Curriculum" intro="Modules, lessons and the cognitive level each objective targets. Each level shows the evidence-based status, from remembering to creating." />
      <WhyThisPlan plan={plan} />
      {groups.map((m: any) => (
        <Section key={m.id} title={m.title}>
          {m.description && <p className="text-muted mb-4 max-w-[70ch]">{m.description}</p>}
          {plan?.modules[m.id]?.rationale && <p className="mb-4 max-w-[70ch]"><span className="text-muted">Why it is in your plan:</span> {plan.modules[m.id].rationale}</p>}
          {m.lessons.length === 0 ? <Empty>No lessons in this module yet.</Empty> : (
            <ol className="space-y-6">
              {m.lessons.map((l: any) => (
                <li key={l.id}>
                  <a className="font-semibold hover:underline" href={`#/lessons/${l.id}`}>{l.title}</a>
                  <div className="mt-2"><BloomLadder objectives={l.objectives} /></div>
                  <ul className="mt-2 text-sm divide-y divide-line">
                    {l.objectives.map((o: any) => (
                      <li key={o.id} className="py-1.5 grid grid-cols-[1fr_auto] gap-3">
                        <span><span className="text-muted capitalize">{o.bloom}:</span> {o.description}</span>
                        <StatusBadge status={o.status} />
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ol>
          )}
        </Section>
      ))}
      {concepts.length > 0 && (
        <Section title="Concept map">
          <ConceptMap concepts={concepts} relationships={relationships} statusOf={statusOf} />
        </Section>
      )}
    </>
  );
}

/** The learner's requirements the plan was built from, and what it deliberately leaves out. */
export function WhyThisPlan({ plan }: { plan: any }) {
  const req = plan?.requirements;
  if (!req && !plan?.excluded?.length) return null;
  const stale = req && plan.built_from !== req.version;
  return (
    <Section title="Why this plan">
      {stale && (
        <p role="status" className="mb-4 max-w-[70ch] text-warning">
          ↻ Your learning requirements changed after this plan was made. Ask your agent to review the plan.
        </p>
      )}
      <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-[12rem_1fr] max-w-[80ch]">
        {req?.goals.length > 0 && <><dt className="text-muted">Built for</dt><dd><ul>{req.goals.map((g: string) => <li key={g}>{g}</li>)}</ul></dd></>}
        {req?.success_criteria.length > 0 && <><dt className="text-muted">Success looks like</dt><dd><ul>{req.success_criteria.map((g: string) => <li key={g}>{g}</li>)}</ul></dd></>}
        {req?.non_goals.length > 0 && <><dt className="text-muted">Not in scope</dt><dd><ul>{req.non_goals.map((g: string) => <li key={g}>{g}</li>)}</ul></dd></>}
        {plan.excluded.length > 0 && <><dt className="text-muted">Left out on purpose</dt><dd><ul>{plan.excluded.map((x: any) => <li key={x.topic}>{x.topic}: <span className="text-muted">{x.reason}</span></li>)}</ul></dd></>}
        {req?.open_questions.length > 0 && <><dt className="text-muted">Still to decide</dt><dd><ul>{req.open_questions.map((g: string) => <li key={g}>{g}</li>)}</ul></dd></>}
      </dl>
      <p className="mt-3 text-sm text-muted">To change any of this, tell your agent what changed. It keeps a history of your requirements.</p>
    </Section>
  );
}

const FILL: Record<string, string> = { "text-muted": "fill-muted", "text-warning": "fill-warning", "text-success": "fill-success", "text-info": "fill-info" };
const W = 190, H = 46, GX = 70, GY = 22;

function ConceptMap({ concepts, relationships, statusOf }: { concepts: any[]; relationships: any[]; statusOf: Record<string, string> }) {
  const prereq = relationships.filter((r) => r.type === "prerequisite");
  // Column = length of the longest prerequisite chain (the graph is validated acyclic on sync).
  const depth: Record<string, number> = {};
  const d = (id: string, seen = new Set<string>()): number => {
    if (depth[id] !== undefined) return depth[id];
    if (seen.has(id)) return 0;
    seen.add(id);
    const ps = prereq.filter((r) => r.source_id === id).map((r) => r.target_id);
    return (depth[id] = ps.length ? 1 + Math.max(...ps.map((p) => d(p, seen))) : 0);
  };
  concepts.forEach((c) => d(c.id));
  const cols: string[][] = [];
  concepts.forEach((c) => (cols[depth[c.id]] ??= []).push(c.id));
  const pos: Record<string, { x: number; y: number }> = {};
  cols.forEach((col, i) => col.forEach((id, j) => (pos[id] = { x: 10 + i * (W + GX), y: 10 + j * (H + GY) })));
  const width = 20 + cols.length * (W + GX) - GX;
  const height = 20 + Math.max(...cols.map((c) => c.length)) * (H + GY) - GY;
  const title = (id: string) => concepts.find((c) => c.id === id)?.title ?? id;

  return (
    <>
      <div className="overflow-x-auto">
        <svg role="img" aria-labelledby="map-title" width={width} height={height} viewBox={`0 0 ${width} ${height}`} className="max-w-none">
          <title id="map-title">Concept map: arrows lead from a prerequisite to the concept that builds on it. The same information is listed below.</title>
          <defs>
            <marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
              <path d="M0,0 L10,5 L0,10 z" className="fill-line-strong" />
            </marker>
          </defs>
          {prereq.filter((r) => pos[r.source_id] && pos[r.target_id]).map((r) => {
            const a = pos[r.target_id], b = pos[r.source_id];
            return <path key={`${r.source_id}-${r.target_id}`} d={`M${a.x + W},${a.y + H / 2} C${a.x + W + GX / 2},${a.y + H / 2} ${b.x - GX / 2},${b.y + H / 2} ${b.x},${b.y + H / 2}`}
              className="stroke-line-strong fill-none" strokeWidth="1.5" markerEnd="url(#arrow)" />;
          })}
          {concepts.map((c) => {
            const p = pos[c.id], s = STATUS[statusOf[c.id]];
            const done = statusOf[c.id].startsWith("demonstrated");
            return (
              <g key={c.id} transform={`translate(${p.x},${p.y})`}>
                <rect width={W} height={H} rx="8" className={`${done ? "fill-success-soft stroke-success" : statusOf[c.id] === "developing" ? "fill-warning-soft stroke-warning" : "fill-elevated stroke-line-strong"}`} strokeWidth="1.25" />
                <text x="12" y="19" className="fill-ink text-[13px] font-semibold">{c.title.length > 24 ? c.title.slice(0, 23) + "…" : c.title}</text>
                <text x="12" y="36" className={`text-[11px] ${FILL[s.cls]}`}>{s.icon} {s.label}</text>
              </g>
            );
          })}
        </svg>
      </div>
      <ul className="mt-4 text-sm divide-y divide-line">
        {concepts.map((c) => {
          const needs = prereq.filter((r) => r.source_id === c.id).map((r) => title(r.target_id));
          return (
            <li key={c.id} className="py-2 grid grid-cols-[1fr_auto] gap-3">
              <span><span className="font-medium">{c.title}</span>{c.definition && <span className="text-muted">: {c.definition}</span>}
                {needs.length > 0 && <span className="block text-xs text-muted">Builds on {needs.join(", ")}</span>}</span>
              <StatusBadge status={statusOf[c.id]} />
            </li>
          );
        })}
      </ul>
    </>
  );
}
