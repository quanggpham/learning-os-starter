import { BLOOM, Empty, ErrorBox, Loading, PageHeader, Section, STATUS, useApi } from "../ui";

const ORDER = ["demonstrated_independently", "demonstrated", "requires_review", "developing", "insufficient_evidence", "unassessed"];
const pct = (x: number | null | undefined) => (x === null || x === undefined ? "—" : `${Math.round(x * 100)}%`);

export default function Analytics() {
  const { data, error, loading, reload } = useApi("/api/analytics");
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  const a = data;
  const cov = a.objective_coverage;
  const blooms = BLOOM.filter((b) => a.objective_coverage.by_bloom[b]);

  return (
    <>
      <PageHeader title="Analytics" intro={a.note} />

      <Section title="Objectives by status">
        {cov.total === 0 ? <Empty>No objectives yet.</Empty> : (
          <table className="text-sm w-full max-w-2xl">
            <caption className="sr-only">Number of objectives in each status</caption>
            <tbody>
              {ORDER.map((s) => {
                const n = cov.by_status[s] ?? 0;
                return (
                  <tr key={s} className="border-b border-line">
                    <th scope="row" className="text-left font-normal py-2 pr-4 whitespace-nowrap"><span className={STATUS[s].cls}>{STATUS[s].icon}</span> {STATUS[s].label}</th>
                    <td className="w-full py-2"><div className="h-2 rounded-full bg-accent" style={{ width: `${(n / cov.total) * 100}%`, minWidth: n ? 4 : 0 }} aria-hidden="true" /></td>
                    <td className="py-2 pl-4 text-right tabular-nums">{n}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </Section>

      {blooms.length > 0 && (
        <Section title="Status by cognitive level">
          <div className="overflow-x-auto">
            <table className="text-sm">
              <thead><tr><th scope="col" className="text-left pr-6 py-1">Level</th>{ORDER.map((s) => <th key={s} scope="col" className="px-3 py-1 font-normal text-muted">{STATUS[s].label}</th>)}</tr></thead>
              <tbody>
                {blooms.map((b) => (
                  <tr key={b} className="border-t border-line">
                    <th scope="row" className="text-left pr-6 py-1 capitalize font-normal">{b}</th>
                    {ORDER.map((s) => <td key={s} className="px-3 py-1 text-center tabular-nums">{a.objective_coverage.by_bloom[b][s] ?? ""}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}

      <div className="grid md:grid-cols-2 gap-x-12">
        <Section title="Independence">
          <p className="text-[length:var(--los-text-2xl)] font-semibold tabular-nums">{pct(a.independence.rate)}</p>
          <p className="text-sm text-muted">of {a.independence.met_evaluations} successful answer(s) were produced without hints or prompting.</p>
        </Section>
        <Section title="Hints used">
          {a.hint_usage.length === 0 ? <Empty>No hints used yet.</Empty> : (
            <ul className="text-sm">{a.hint_usage.map((h: any) => <li key={h.level}>{h.level === 5 ? "Full explanation" : `Level ${h.level}`}: {h.n}</li>)}</ul>
          )}
        </Section>
      </div>

      <div className="grid md:grid-cols-2 gap-x-12">
        <Section title="Review habit">
          <p className="text-sm">{a.review_adherence.reviews} review(s) done; {pct(a.review_adherence.on_time_rate)} within a day of being due.</p>
          <p className="text-xs text-muted mt-1">A habit indicator only: reviewing on time is not itself evidence of understanding.</p>
        </Section>
        <Section title="Confidence calibration">
          {!a.calibration ? <Empty>Rate your confidence when answering to see how well it matches your results.</Empty> : (
            <ul className="text-sm space-y-1">
              <li>Average confidence when correct: {a.calibration.avg_confidence_when_met ?? "—"} / 5</li>
              <li>Average confidence when not yet correct: {a.calibration.avg_confidence_when_not_met ?? "—"} / 5</li>
              <li>Confident but wrong: {a.calibration.overconfident} · Unsure but right: {a.calibration.underconfident}</li>
              <li className="text-muted">Based on {a.calibration.samples} answer(s).</li>
            </ul>
          )}
        </Section>
      </div>

      <Section title="Evaluated answers over time">
        {a.assessment_trend.length === 0 ? <Empty>No evaluated answers yet.</Empty> : (
          <table className="text-sm">
            <thead><tr><th scope="col" className="text-left pr-6">Day</th><th scope="col" className="px-3 font-normal">✓ Met</th><th scope="col" className="px-3 font-normal">◐ Partly</th><th scope="col" className="px-3 font-normal">↻ Not yet</th></tr></thead>
            <tbody>
              {[...new Set(a.assessment_trend.map((t: any) => t.day))].map((day: any) => {
                const n = (o: string) => a.assessment_trend.find((t: any) => t.day === day && t.outcome === o)?.n ?? 0;
                return <tr key={day} className="border-t border-line"><th scope="row" className="text-left pr-6 font-normal">{day}</th><td className="px-3 text-center">{n("met")}</td><td className="px-3 text-center">{n("partially_met")}</td><td className="px-3 text-center">{n("not_met")}</td></tr>;
              })}
            </tbody>
          </table>
        )}
      </Section>

      <Section title="Recurring misconceptions">
        {a.recurring_misconceptions.length === 0 ? <Empty>None recorded.</Empty> : (
          <ul className="divide-y divide-line text-sm">
            {a.recurring_misconceptions.map((m: any) => (
              <li key={m.id} className="py-2 flex justify-between gap-3"><span>{m.description}</span><span className="text-muted whitespace-nowrap">seen {m.observations}× · {m.status}</span></li>
            ))}
          </ul>
        )}
      </Section>
    </>
  );
}
