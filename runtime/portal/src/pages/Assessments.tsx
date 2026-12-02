import { useEffect, useState } from "react";
import { api, ensureSession, queue, record } from "../api";
import { ItemCard, outcomeLabel } from "../Item";
import { Empty, ErrorBox, Loading, PageHeader, Section, useApi, when } from "../ui";

const MODE: Record<string, string> = {
  diagnostic: "Diagnostic: finds out where to start",
  checkpoint: "Checkpoint: formative, retry as often as you like",
  summative: "Final check: on your own, feedback after you submit",
};

export function AssessmentList() {
  const { data, error, loading, reload } = useApi("/api/assessments");
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  const list = data.filter((a: any) => a.mode !== "practice");
  return (
    <>
      <PageHeader title="Assessments" intro="Assessments produce the evidence behind every status in Learning OS. Written answers are evaluated against published rubrics." />
      {list.length === 0 ? <Empty>No assessments yet.</Empty> : (
        <ul className="divide-y divide-line">
          {list.map((a: any) => (
            <li key={a.id} className="py-4 grid md:grid-cols-[1fr_auto] gap-2">
              <div>
                <a className="font-semibold hover:underline" href={`#/assessments/${a.id}`}>{a.title}</a>
                <p className="text-sm text-muted">{a.lesson_title} · {MODE[a.mode] ?? a.mode}</p>
              </div>
              <p className="text-sm text-muted md:text-right">
                {a.attempts.length ? `Last attempt ${when(a.attempts[0].started_at)} (${a.attempts[0].status.replace("_", " ")})` : "Not attempted"}
              </p>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

export function TakeAssessment({ id }: { id: string }) {
  const list = useApi("/api/assessments");
  const def = useApi(`/api/assessments/${encodeURIComponent(id)}`, [id]);
  const [session, setSession] = useState<string | null>(null);
  const [attempt, setAttempt] = useState<any>(null);
  const [results, setResults] = useState<any>(null);
  const [answered, setAnswered] = useState<Set<string>>(new Set());
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const meta = list.data?.find((a: any) => a.id === id);

  useEffect(() => {
    if (!meta) return;
    ensureSession("assessment", meta.lesson_id).then(setSession, (e) => setErr(e.message));
  }, [meta?.lesson_id]);

  if ((def.loading && !def.data) || (list.loading && !list.data)) return <Loading />;
  if (def.error || list.error) return <ErrorBox message={(def.error ?? list.error)!} onRetry={def.reload} />;
  const a = def.data;
  const graded = a.mode !== "checkpoint"; // diagnostic and summative answers belong to one submitted attempt

  const start = async () => {
    setErr(null);
    try { setAttempt(await api(`/api/assessments/${id}/attempts`, { method: "POST", json: { session_id: session } })); }
    catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
  };
  const submit = async () => {
    setBusy(true);
    await queue.retryNow(); // every answer must reach the runtime before the attempt closes
    const r: any = await record("assessment_submitted", session!, {}, { attempt_id: attempt.id });
    setBusy(false);
    if (r.status === "accepted" || r.status === "duplicate") setResults(r.result);
    else setErr(r.status === "queued" ? "Saved in this browser. Results appear when the runtime is reachable." : r.error);
  };

  return (
    <>
      <p className="text-sm mb-2"><a className="text-muted hover:underline" href="#/assessments">Assessments</a></p>
      <PageHeader title={a.title} intro={MODE[a.mode] ?? a.mode}>
        {a.description && <p className="mt-3 max-w-[72ch]">{a.description}</p>}
      </PageHeader>
      {err && <ErrorBox message={err} />}

      {a.instructions && <p className="max-w-[72ch] mb-4">{a.instructions}</p>}
      {a.success_criteria.length > 0 && (
        <Section title="What success looks like">
          <ul className="list-disc pl-5 max-w-[72ch]">{a.success_criteria.map((c: string) => <li key={c}>{c}</li>)}</ul>
        </Section>
      )}
      <Rubrics rubrics={a.rubrics} />

      {!session ? <Loading /> : graded && !attempt ? (
        <div className="mb-12">
          <button className="btn btn-primary" onClick={start}>Start {a.mode === "summative" ? "the final check" : "the assessment"}</button>
          <PastAttempts attempts={meta?.attempts ?? []} />
        </div>
      ) : results ? (
        <Results results={results} items={a.items} />
      ) : (
        <Section title={`${a.items.length} question(s)`}>
          {a.items.map((item: any, i: number) => (
            <ItemCard key={item.id} item={item} number={i + 1} sessionId={session} assessmentId={a.id} attemptId={attempt?.id}
              mode={a.mode} allowRetry={!graded} onAnswered={(r) => r.status !== "rejected" && setAnswered((s) => new Set(s).add(item.id))} />
          ))}
          {graded && (
            <div className="mt-6 flex items-center gap-3">
              <button className="btn btn-primary" disabled={busy || answered.size === 0} onClick={submit}>Submit answers</button>
              <span className="text-sm text-muted">{answered.size} of {a.items.length} answered. Unanswered questions count as no evidence, not as wrong.</span>
            </div>
          )}
        </Section>
      )}
    </>
  );
}

function Rubrics({ rubrics }: { rubrics: Record<string, any> }) {
  const list = Object.values(rubrics);
  if (!list.length) return null;
  return (
    <details className="mb-8">
      <summary className="cursor-pointer text-sm text-accent">How written answers are evaluated ({list.length} rubric{list.length > 1 ? "s" : ""})</summary>
      {list.map((r: any) => (
        <div key={r.id} className="mt-3 text-sm max-w-[72ch]">
          <p className="font-medium">Rubric {r.id} (version {r.version})</p>
          <p className="text-muted">Expected evidence:</p>
          <ul className="list-disc pl-5">{r.expected_evidence.map((e: string) => <li key={e}>{e}</li>)}</ul>
          <p className="text-muted mt-1">Criteria:</p>
          <ul className="list-disc pl-5">{r.criteria.map((c: any) => <li key={c.id}>{c.description}</li>)}</ul>
          {r.independence_requirements && <p className="mt-1 text-muted">Independence: {r.independence_requirements}</p>}
        </div>
      ))}
    </details>
  );
}

function Results({ results, items }: { results: any; items: any[] }) {
  return (
    <Section title="Results">
      <p className="mb-4">{results.met} of {results.items.length} answered question(s) met{results.pending ? `; ${results.pending} written answer(s) wait for your agent's evaluation` : ""}.</p>
      <ul className="divide-y divide-line">
        {results.items.map((r: any) => {
          const item = items.find((i) => i.id === r.item_id);
          return (
            <li key={r.item_id} className="py-3 text-sm max-w-[72ch]">
              <p className="font-medium">{item?.prompt ?? r.item_id}</p>
              <p>{outcomeLabel({ status: "accepted", result: r })}</p>
              {r.choice_feedback && <p>{r.choice_feedback}</p>}
              {r.feedback && <p>{r.feedback}</p>}
              {r.explanation && <p className="text-muted">{r.explanation}</p>}
            </li>
          );
        })}
      </ul>
    </Section>
  );
}

function PastAttempts({ attempts }: { attempts: any[] }) {
  const [open, setOpen] = useState<any>(null);
  if (!attempts.length) return null;
  return (
    <div className="mt-8">
      <h2 className="font-semibold mb-2">Previous attempts</h2>
      <ul className="text-sm space-y-1">
        {attempts.map((t) => (
          <li key={t.id}>
            {when(t.started_at)} · {t.status.replace("_", " ")}{" "}
            {t.status === "submitted" && <button className="text-accent hover:underline" onClick={async () => setOpen(await api(`/api/attempts/${t.id}`))}>Show results</button>}
          </li>
        ))}
      </ul>
      {open && <Results results={open} items={[]} />}
    </div>
  );
}
