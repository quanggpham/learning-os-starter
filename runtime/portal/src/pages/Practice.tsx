import { useEffect, useState } from "react";
import { ensureSession } from "../api";
import { ItemCard } from "../Item";
import { Breadcrumbs, Empty, ErrorBox, Loading, PageHeader, Section, useApi, when } from "../ui";

export default function Practice({ focus }: { focus?: string }) {
  const { data, error, loading, reload } = useApi("/api/assessments");
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  const practice = data.filter((a: any) => a.mode === "practice");
  if (focus) {
    const sets = practice.filter((a: any) => a.lesson_id === focus);
    return <PracticeLesson lessonId={focus} sets={sets} />;
  }
  return (
    <>
      <PageHeader title="Practice" intro="Deliberate practice on realistic tasks. Hints are there to use; they are recorded so independent success can be told apart from assisted success." />
      {practice.length === 0 ? <Empty>No practice sets yet. Ask your agent for targeted practice on what you find hard.</Empty> : (
        <ul className="divide-y divide-line">
          {practice.map((a: any) => (
            <li key={a.id} className="py-4">
              <a className="font-semibold text-ink hover:text-accent hover:underline" href={`#/practice/${a.lesson_id}`}>{a.title}</a>
              <p className="text-xs text-muted mt-0.5">{a.lesson_title} · {a.objectives.length} objective(s)</p>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function PracticeLesson({ lessonId, sets }: { lessonId: string; sets: any[] }) {
  const lesson = useApi(`/api/lessons/${encodeURIComponent(lessonId)}`, [lessonId]);
  const [session, setSession] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    ensureSession("practice", lessonId).then(setSession, (e) => setErr(e.message));
  }, [lessonId]);

  if (lesson.loading && !lesson.data) return <Loading />;
  if (lesson.error) return <ErrorBox message={lesson.error} onRetry={lesson.reload} />;
  const l = lesson.data;
  return (
    <div className="max-w-[780px]">
      <Breadcrumbs items={[{ label: "Practice", href: "#/practice" }, { label: l.title }]} />
      <PageHeader title={`Practice: ${l.title}`} intro="Work on the task first. Ask for a hint when you are stuck; the full explanation comes last." />
      {err && <ErrorBox message={err} />}
      {l.practice_files.length > 0 && (
        <Section title="Practice material">
          <p className="text-xs text-muted mb-3">These files are also in your workspace under <code>learning/</code>. Nothing here is run by the portal.</p>
          {l.practice_files.map((f: any) => (
            <details key={f.path} className="mb-3 rounded-md border border-line bg-bg-subtle" open={l.practice_files.length <= 2}>
              <summary className="cursor-pointer font-mono text-xs px-3.5 py-2 text-ink font-medium">{f.path}</summary>
              {f.content === null ? <p className="text-xs text-muted px-3.5 pb-3">{f.note}</p>
                : <pre className={`p-3.5 border-t border-line-subtle overflow-x-auto text-xs font-mono leading-relaxed ${f.path.endsWith(".md") ? "whitespace-pre-wrap" : ""}`}><code>{f.content}</code></pre>}
            </details>
          ))}
        </Section>
      )}
      {sets.length === 0 && <Empty>This lesson has no practice set yet.</Empty>}
      {session && sets.map((a) => <PracticeSet key={a.id} id={a.id} session={session} />)}
    </div>
  );
}

function PracticeSet({ id, session }: { id: string; session: string }) {
  const def = useApi(`/api/assessments/${id}`, [id]);
  const [round, setRound] = useState(0);
  const history = useApi(`/api/responses?assessment_id=${encodeURIComponent(id)}`, [id, round]);
  if (def.loading && !def.data) return <Loading />;
  if (def.error) return <ErrorBox message={def.error} onRetry={def.reload} />;
  const a = def.data;
  return (
    <Section title={a.title}>
      {a.instructions && <p className="text-sm text-ink-secondary max-w-[66ch] mb-3">{a.instructions}</p>}
      {a.success_criteria.length > 0 && (
        <div className="text-sm mb-4 rounded-md border border-line bg-bg-subtle px-4 py-3 max-w-[66ch]">
          <p className="text-xs font-medium text-muted mb-1">Done well, your answer will:</p>
          <ul className="list-disc pl-5 text-ink-secondary space-y-0.5">{a.success_criteria.map((c: string) => <li key={c}>{c}</li>)}</ul>
        </div>
      )}
      {a.items.map((item: any, i: number) => (
        <ItemCard key={item.id} item={item} number={i + 1} sessionId={session} assessmentId={a.id} mode="practice"
          onAnswered={() => setRound((r) => r + 1)} />
      ))}
      <Previous rows={history.data ?? []} items={a.items} />
    </Section>
  );
}

function Previous({ rows, items }: { rows: any[]; items: any[] }) {
  if (!rows.length) return null;
  return (
    <details className="mt-6 rounded-md border border-line bg-bg-subtle px-4 py-3">
      <summary className="cursor-pointer text-xs font-medium text-muted">Previous attempts ({rows.length})</summary>
      <ul className="divide-y divide-line-subtle text-sm mt-2">
        {rows.map((r) => (
          <li key={r.id} className="py-2.5 space-y-1">
            <p className="text-xs text-muted">{when(r.created_at)} · {items.find((i) => i.id === r.item_id)?.prompt.slice(0, 60) ?? r.item_id}
              {r.max_hint_level > 0 ? ` · used hints up to level ${r.max_hint_level}` : " · no hints"}</p>
            <p className="whitespace-pre-line text-ink-secondary">{typeof r.response === "string" ? r.response : JSON.stringify(r.response)}</p>
            <p className="text-xs font-medium">{r.status === "pending" ? "◌ waiting for evaluation" : r.outcome === "met" ? "✓ met" : r.outcome === "partially_met" ? "◐ partly met" : r.outcome ? "↻ not yet" : ""}
              {r.feedback ? ` · ${r.feedback}` : ""}</p>
          </li>
        ))}
      </ul>
    </details>
  );
}
