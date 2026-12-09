import { useState } from "react";
import { Empty, ErrorBox, Icon, Loading, Markdown, PageHeader, Section, useApi, when } from "../ui";

const MIS_LABEL: Record<string, string> = { open: "Open", remediating: "Being remediated", resolved: "Resolved" };

export default function Knowledge() {
  const { data, error, loading, reload } = useApi("/api/knowledge");
  const [q, setQ] = useState("");
  const [note, setNote] = useState<string | null>(null);
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  const match = (...xs: (string | undefined)[]) => !q || xs.some((x) => x?.toLowerCase().includes(q.toLowerCase()));
  const concepts = data.concepts.filter((c: any) => match(c.title, c.definition, c.description));
  const notes = data.notes.filter((n: any) => match(n.title, n.markdown));
  const current = data.notes.find((n: any) => n.path + n.lesson_id === note);

  return (
    <>
      <PageHeader title="Knowledge" intro="Your notes, concepts, sources and the misunderstandings you have worked through.">
        <input type="search" className="field max-w-sm mt-4" placeholder="Search concepts and notes" aria-label="Search concepts and notes"
          value={q} onChange={(e) => setQ(e.target.value)} />
      </PageHeader>

      {current ? (
        <article className="mb-12">
          <button className="btn btn-sm mb-5" onClick={() => setNote(null)}>All notes</button>
          <div className="max-w-[72ch]"><Markdown source={current.markdown} /></div>
        </article>
      ) : (
        <Section title="Notes">
          {notes.length === 0 ? <Empty>{q ? "No notes match." : "No notes yet."}</Empty> : (
            <ul className="divide-y divide-line-subtle">
              {notes.map((n: any) => (
                <li key={n.lesson_id + n.path} className="py-2.5 flex flex-wrap items-baseline justify-between gap-2">
                  <button className="text-left hover:text-accent hover:underline font-medium text-sm text-ink" onClick={() => setNote(n.path + n.lesson_id)}>{n.title}</button>
                  <span className="text-xs text-muted font-mono">{n.lesson_id}</span>
                </li>
              ))}
            </ul>
          )}
        </Section>
      )}

      <Section title="Concepts">
        {concepts.length === 0 ? <Empty>{q ? "No concepts match." : "No concepts yet."}</Empty> : (
          <dl className="divide-y divide-line-subtle">
            {concepts.map((c: any) => (
              <div key={c.id} className="py-3">
                <dt className="font-medium text-sm text-ink">{c.title}</dt>
                <dd className="text-sm text-ink-secondary max-w-[68ch] mt-0.5">{c.definition || c.description || "No definition recorded."}</dd>
              </div>
            ))}
          </dl>
        )}
      </Section>

      <Section title="Misconceptions">
        {data.misconceptions.length === 0 ? <Empty>No misconceptions recorded. When one is found, it is tracked here until later evidence shows it is resolved.</Empty> : (
          <ul className="divide-y divide-line-subtle">
            {data.misconceptions.map((m: any) => (
              <li key={m.id} className="py-3 max-w-[76ch] space-y-1">
                <div className="flex flex-wrap items-baseline gap-2">
                  <span className={`inline-flex items-center gap-1 text-xs font-medium ${m.status === "resolved" ? "text-success" : "text-warning"}`}>
                    {m.status === "resolved" ? <Icon name="check" className="w-3.5 h-3.5" />
                      : m.status === "remediating" ? <span aria-hidden="true">◐</span>
                      : <Icon name="alert" className="w-3.5 h-3.5" />}
                    <span>{MIS_LABEL[m.status] ?? m.status}</span>
                  </span>
                  <span className="font-medium text-sm text-ink">{m.description}</span>
                </div>
                {m.correction && <p className="text-sm text-ink-secondary">Correct idea: {m.correction}</p>}
                <p className="text-xs text-muted font-mono">{m.id} · {m.concept_id} · {m.severity} severity · first seen {when(m.first_observed_at)}</p>
              </li>
            ))}
          </ul>
        )}
      </Section>

      <Section title="Sources">
        {data.sources.length === 0 ? <Empty>No sources yet.</Empty> : (
          <ul className="space-y-2 text-sm">
            {data.sources.map((s: any, i: number) => (
              <li key={i}>
                {s.url ? <a className="text-accent hover:underline font-medium" href={s.url} target="_blank" rel="noreferrer">{s.title ?? s.url}</a> : <span className="font-medium text-ink">{s.title}</span>}
                <span className="text-xs text-muted"> · {s.lesson_id}{s.type ? ` · ${s.type.replace("_", " ")}` : ""}{s.accessed ? ` · accessed ${s.accessed}` : ""}</span>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </>
  );
}
