// One assessment item: answer input, confidence, sequential hints and the runtime's feedback.
// Correctness is always decided by the runtime (or an evaluator), never in the browser.
import { useState } from "react";
import { record } from "./api";

const CHOICE = new Set(["multiple_choice", "prediction"]);
const SHORT = new Set(["short_answer"]);

export function outcomeLabel(r: any): string {
  if (!r) return "";
  if (r.status === "queued") return "◌ Saved in this browser. Feedback appears once the runtime receives it.";
  if (r.status === "rejected" || r.status === "conflict") return `! Not recorded: ${r.error}`;
  const x = r.result ?? {};
  if (x.status === "pending") return "◌ Saved. Waiting for your agent to evaluate it against the rubric.";
  if (x.status === "recorded") return "✓ Answer recorded. Feedback comes after you submit the whole assessment.";
  if (x.outcome === "met") return "✓ Correct.";
  if (x.outcome === "partially_met") return "◐ Partly right.";
  if (x.outcome === "not_met") return "↻ Not yet. Read the feedback and try again.";
  return x.note ?? "✓ Saved.";
}

export function ItemCard({ item, number, sessionId, assessmentId, attemptId, mode, allowRetry = true, onAnswered }: {
  item: any; number: number; sessionId: string; assessmentId: string; attemptId?: string; mode: string;
  allowRetry?: boolean; onAnswered?: (r: any) => void;
}) {
  const [answer, setAnswer] = useState<any>(item.type === "multiple_select" ? [] : "");
  const [confidence, setConfidence] = useState<number | undefined>();
  const [result, setResult] = useState<any>(null);
  const [tries, setTries] = useState(0);
  const [hints, setHints] = useState<{ level: number; text: string }[]>([]);
  const [hintMsg, setHintMsg] = useState<string | null>(null);
  const [confirmFull, setConfirmFull] = useState(false);
  const [busy, setBusy] = useState(false);
  const summative = mode === "summative";
  const open = !CHOICE.has(item.type) && !SHORT.has(item.type) && !["true_false", "multiple_select"].includes(item.type);
  const done = result && !allowRetry;
  const empty = Array.isArray(answer) ? answer.length === 0 : String(answer).trim() === "";

  const submit = async () => {
    setBusy(true);
    const practiceTask = mode === "practice" && open;
    const type = practiceTask ? "practice_submitted" : item.type === "prediction" ? "prediction_submitted" : "quiz_answered";
    const value = item.type === "true_false" ? answer === "true" : answer;
    const payload = practiceTask
      ? { response: String(value), assessment_id: assessmentId, confidence }
      : { answer: value, assessment_id: assessmentId, attempt_id: attemptId, attempt_number: tries + 1, confidence };
    const r = await record(type, sessionId, { question_id: item.id, objective_id: item.objective_id }, payload);
    setResult(r);
    setTries((t) => t + 1);
    setBusy(false);
    onAnswered?.(r);
  };

  const hint = async (level: number) => {
    if (level === 5 && !confirmFull) { setConfirmFull(true); return; }
    setConfirmFull(false);
    const r: any = await record("hint_requested", sessionId, { question_id: item.id, objective_id: item.objective_id },
      { hint_level: level, assessment_id: assessmentId, after_attempt: tries > 0, explicit_request: level === 5 });
    if (r.status === "accepted" || r.status === "duplicate") {
      setHints((h) => [...h, { level, text: String(r.result?.hint ?? "") }]);
      setHintMsg(null);
    } else setHintMsg(r.status === "queued" ? "The runtime is unreachable, so hints cannot be shown right now." : r.error);
  };

  // Levels 1..hint_count are hints; level 5 is the full explanation, offered last.
  const last = hints.at(-1)?.level ?? 0;
  const nextHint = last < item.hint_count ? last + 1 : last < 5 && item.has_explanation ? 5 : null;
  const fb = result?.result ?? {};

  return (
    <fieldset className="py-6 border-b border-line" disabled={busy}>
      <legend className="sr-only">Question {number}</legend>
      <p className="text-xs text-muted mb-1">Question {number}{item.transfer ? " · new situation" : ""}{open ? " · written answer, evaluated against the rubric" : ""}</p>
      <p className="font-medium mb-3 max-w-[72ch] whitespace-pre-line">{item.prompt}</p>

      {(CHOICE.has(item.type) || item.type === "true_false") && (
        <div className="space-y-1" role="radiogroup">
          {(item.type === "true_false" ? [{ id: "true", text: "True" }, { id: "false", text: "False" }] : item.choices).map((c: any) => (
            <label key={c.id} className="flex gap-2 items-start py-1 cursor-pointer">
              <input type="radio" name={`${assessmentId}-${item.id}`} value={c.id} checked={answer === c.id}
                onChange={() => setAnswer(c.id)} disabled={done} className="mt-1" />
              <span>{c.text}</span>
            </label>
          ))}
        </div>
      )}
      {item.type === "multiple_select" && (
        <div className="space-y-1">
          <p className="text-sm text-muted">Select all that apply.</p>
          {item.choices.map((c: any) => (
            <label key={c.id} className="flex gap-2 items-start py-1 cursor-pointer">
              <input type="checkbox" checked={answer.includes(c.id)} disabled={done} className="mt-1"
                onChange={(e) => setAnswer((a: string[]) => e.target.checked ? [...a, c.id] : a.filter((x) => x !== c.id))} />
              <span>{c.text}</span>
            </label>
          ))}
        </div>
      )}
      {SHORT.has(item.type) && (
        <input className="field max-w-md" value={answer} disabled={done} aria-label="Your answer" onChange={(e) => setAnswer(e.target.value)} />
      )}
      {open && (
        <textarea className="field min-h-36" value={answer} disabled={done} aria-label="Your answer"
          placeholder="Explain in your own words." onChange={(e) => setAnswer(e.target.value)} />
      )}

      <div className="mt-3 flex flex-wrap items-center gap-3 text-sm">
        <label className="flex items-center gap-2 text-muted">How sure are you?
          <select className="field !w-auto !py-1" value={confidence ?? ""} disabled={done}
            onChange={(e) => setConfidence(e.target.value ? Number(e.target.value) : undefined)}>
            <option value="">Skip</option>
            <option value="1">1 · guessing</option><option value="2">2</option><option value="3">3</option>
            <option value="4">4</option><option value="5">5 · certain</option>
          </select>
        </label>
        {!done && <button className="btn btn-primary" disabled={empty || busy} onClick={submit}>{result ? "Answer again" : "Check answer"}</button>}
        {!summative && nextHint !== null && (
          <button className="btn" onClick={() => hint(nextHint)}>
            {nextHint === 5 ? (confirmFull ? "Confirm: show the full explanation (counts as assistance)" : "Show the full explanation")
              : nextHint === 1 ? "Get a hint" : "Another hint"}
          </button>
        )}
      </div>
      {summative && <p className="text-xs text-muted mt-2">Hints are not available in the final check: it measures what you can do on your own.</p>}

      {hints.length > 0 && (
        <ol className="mt-4 space-y-2 text-sm" aria-label="Hints">
          {hints.map((h) => <li key={h.level} className="border-l-2 border-info pl-3"><span className="text-muted">{h.level === 5 ? "Full explanation" : `Hint ${h.level}`}: </span>{h.text}</li>)}
        </ol>
      )}
      {hintMsg && <p className="text-sm text-danger mt-2">{hintMsg}</p>}

      {result && (
        <div role="status" aria-live="polite" className="mt-4 text-sm max-w-[72ch] space-y-1">
          <p className="font-medium">{outcomeLabel(result)}</p>
          {fb.choice_feedback && <p>{fb.choice_feedback}</p>}
          {fb.feedback && <p>{fb.feedback}</p>}
          {fb.explanation && <p className="text-muted">{fb.explanation}</p>}
        </div>
      )}
    </fieldset>
  );
}
