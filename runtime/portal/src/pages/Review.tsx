import { useEffect, useState } from "react";
import { api, ensureSession, record } from "../api";
import { outcomeLabel } from "../Item";
import { Empty, ErrorBox, Loading, PageHeader, Section, useApi, when } from "../ui";

const RATINGS = [
  { value: 1, label: "Again", help: "Could not recall" },
  { value: 2, label: "Hard", help: "With real effort" },
  { value: 3, label: "Good", help: "Recalled correctly" },
  { value: 4, label: "Easy", help: "Instant and certain" },
];
const KIND: Record<string, string> = {
  recall: "Active recall", reassessment: "Delayed check", misconception: "Revisit a misunderstanding",
};

export default function Review() {
  const due = useApi("/api/reviews/due?limit=50");
  const history = useApi("/api/reviews/history?limit=20");
  const [index, setIndex] = useState(0);
  const [done, setDone] = useState<any[]>([]);
  const [session, setSession] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => { ensureSession("review").then(setSession, (e) => setErr(e.message)); }, []);

  if (due.loading && !due.data) return <Loading />;
  if (due.error) return <ErrorBox message={due.error} onRetry={due.reload} />;
  const items: any[] = due.data;
  const current = items[index];

  const next = (result: any) => {
    setDone((d) => [...d, { item: current, result }]);
    setIndex((i) => i + 1);
  };

  return (
    <div className="max-w-[780px]">
      <PageHeader title="Review" intro="Retrieve first, then check. Ratings schedule the next review; they are not used as evidence of understanding." />
      {err && <ErrorBox message={err} />}
      {items.length === 0 && <Empty>Nothing is due. Upcoming reviews appear here when their time comes.</Empty>}
      {current && session && (
        <section aria-label="Review item" className="mb-10 rounded-lg border border-line bg-surface p-5 md:p-6">
          <div className="flex items-center justify-between gap-4 mb-3">
            <span className="text-xs font-semibold uppercase tracking-wider text-accent">{KIND[current.kind] ?? current.kind}</span>
            <span className="text-xs text-muted tabular-nums">{index + 1} of {items.length}</span>
          </div>
          <div className="h-1 w-full rounded-full bg-neutral-soft overflow-hidden mb-5" aria-hidden="true">
            <div className="h-full bg-accent transition-all" style={{ width: `${((index + 1) / items.length) * 100}%` }} />
          </div>
          {current.kind === "recall"
            ? <RecallCard key={current.id} item={current} session={session} onDone={next} />
            : <WrittenCard key={current.id} item={current} session={session} onDone={next} />}
        </section>
      )}
      {items.length > 0 && !current && (
        <div className="mb-10 rounded-lg border border-success-border bg-success-soft px-5 py-4 text-sm">
          <p className="font-medium text-ink">
            Done for now: {done.length} item(s) reviewed.{" "}
            <button className="text-accent hover:underline font-semibold ml-1" onClick={() => { setIndex(0); setDone([]); due.reload(); history.reload(); }}>Check for more</button>
          </p>
        </div>
      )}
      <Section title="Recent reviews">
        {!history.data?.length ? <Empty>No reviews yet.</Empty> : (
          <ul className="divide-y divide-line-subtle text-sm">
            {history.data.map((h: any) => (
              <li key={h.event_id} className="py-2.5 grid grid-cols-[1fr_auto] gap-3 items-baseline">
                <span className="text-ink-secondary">{h.prompt.slice(0, 90)}</span>
                <span className="text-xs text-muted whitespace-nowrap tabular-nums">{RATINGS.find((r) => r.value === h.rating)?.label} · next {when(h.due_at_after)}</span>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}

function useDraft(id: string): [string, (v: string) => void, () => void] {
  const key = `los.draft.review.${id}`;
  const [v, setV] = useState(() => localStorage.getItem(key) ?? "");
  return [v, (x) => { setV(x); localStorage.setItem(key, x); }, () => localStorage.removeItem(key)];
}

function RecallCard({ item, session, onDone }: { item: any; session: string; onDone: (r: any) => void }) {
  const [attempt, setAttempt, clear] = useDraft(item.id);
  const [answer, setAnswer] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const reveal = async () => {
    try {
      setAnswer((await api(`/api/reviews/${item.id}/reveal`, { method: "POST" })).answer);
    } catch (e) { setError(e instanceof Error ? e.message : String(e)); }
  };
  const rate = async (rating: number) => {
    setBusy(true);
    const r = await record("review_completed", session, { concept_id: item.concept_id ?? undefined }, { review_item_id: item.id, rating, response: attempt.trim() });
    setBusy(false);
    if (r.status === "rejected") { setError(r.error ?? "Not recorded"); return; }
    clear();
    onDone(r);
  };

  return (
    <div className="max-w-[66ch]">
      <p className="text-[length:var(--los-text-xl)] font-semibold leading-snug text-ink mb-4 whitespace-pre-line">{item.prompt}</p>
      <label className="block text-xs text-muted mb-1.5" htmlFor={`a-${item.id}`}>Your answer from memory (optional, but typing makes recall honest)</label>
      <textarea id={`a-${item.id}`} className="field min-h-24" value={attempt} disabled={answer !== null} onChange={(e) => setAttempt(e.target.value)} />
      {answer === null ? (
        <button className="btn btn-primary mt-4" onClick={reveal}>Show answer</button>
      ) : (
        <>
          <div className="mt-4 p-4 rounded-md bg-bg-subtle border border-line">
            <p className="text-xs font-medium text-muted mb-1">Answer</p>
            <p className="text-sm text-ink whitespace-pre-line">{answer}</p>
          </div>
          <p className="mt-4 text-xs font-medium text-muted">How well did you recall it?</p>
          <div className="mt-2 grid grid-cols-2 sm:grid-cols-4 gap-2">
            {RATINGS.map((r) => (
              <button key={r.value} className="btn flex-col !items-start !py-2 !px-3 text-left" disabled={busy} onClick={() => rate(r.value)} title={r.help}>
                <span className="font-semibold text-sm">{r.label}</span>
                <span className="text-[11px] font-normal text-muted">{r.help}</span>
              </button>
            ))}
          </div>
        </>
      )}
      {error && <p role="alert" className="text-danger text-sm mt-2">{error}</p>}
    </div>
  );
}

function WrittenCard({ item, session, onDone }: { item: any; session: string; onDone: (r: any) => void }) {
  const [text, setText, clear] = useDraft(item.id);
  const [result, setResult] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    const r = await record("review_completed", session, { concept_id: item.concept_id ?? undefined }, { review_item_id: item.id, rating: 3, response: text.trim() });
    setBusy(false);
    setResult(r);
    if (r.status !== "rejected") clear();
  };
  return (
    <div className="max-w-[66ch]">
      <p className="text-[length:var(--los-text-xl)] font-semibold leading-snug text-ink mb-2 whitespace-pre-line">{item.prompt}</p>
      <p className="text-xs text-muted mb-3">Answer in your own words. Your agent evaluates it against the rubric; this is how the evidence stays current.</p>
      <textarea className="field min-h-36" value={text} disabled={!!result} aria-label="Your answer" onChange={(e) => setText(e.target.value)} />
      {!result ? (
        <button className="btn btn-primary mt-4" disabled={busy || !text.trim()} onClick={submit}>Submit for evaluation</button>
      ) : (
        <div className="mt-4 flex flex-wrap gap-3 items-center text-sm">
          <p role="status">{outcomeLabel(result)}</p>
          <button className="btn" onClick={() => onDone(result)}>Next</button>
        </div>
      )}
    </div>
  );
}
