import { useEffect, useRef, useState } from "react";
import { LessonBridge } from "../../../sdk/src/bridge";
import { api, queue } from "../api";
import { BloomLadder, Breadcrumbs, Empty, ErrorBox, Icon, Loading, Markdown, PageHeader, Section, StatusBadge, useApi, when } from "../ui";
import { currentTheme, type Theme } from "./Settings";

const FRAME_TYPES = ["interactive_lesson", "simulation", "visualization", "animation", "diagram", "timeline", "map",
  "playground", "knowledge_map"];

export function LessonList() {
  const { data, error, loading, reload } = useApi("/api/curriculum");
  if (loading && !data) return <Loading />;
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  const lessons = data.lessons;
  return (
    <>
      <PageHeader title="Lessons" intro="Each lesson is built for your goals. Status reflects evidence you have produced, not time spent." />
      {lessons.length === 0 ? <Empty>No lessons yet. Tell your agent what you want to learn and it will design the first one.</Empty> : (
        <ol className="divide-y divide-line">
          {lessons.map((l: any) => (
            <li key={l.id} className="py-5 grid md:grid-cols-[1fr_auto] gap-4 items-start">
              <div>
                <h2 className="font-semibold text-[length:var(--los-text-lg)] text-ink">
                  <a className="hover:text-accent hover:underline" href={`#/lessons/${l.id}`}>{l.title}</a>
                </h2>
                {l.description && <p className="text-sm text-ink-secondary max-w-[68ch] mt-1">{l.description}</p>}
                <div className="mt-3"><BloomLadder objectives={l.objectives} /></div>
                {l.unmet_prerequisites.length > 0 && (
                  <p className="text-xs text-warning mt-2.5 flex items-center gap-1.5">
                    <Icon name="alert" className="w-3.5 h-3.5 shrink-0" />
                    <span>Prerequisites not yet demonstrated: {l.unmet_prerequisites.join(", ")}. You can still open it.</span>
                  </p>
                )}
              </div>
              <div className="text-xs text-muted md:text-right tabular-nums space-y-1">
                {l.estimated_minutes && <p>About {l.estimated_minutes} min</p>}
                <p>Version {l.current_version}</p>
              </div>
            </li>
          ))}
        </ol>
      )}
    </>
  );
}

export function LessonView({ id }: { id: string }) {
  const { data: lesson, error, loading, reload } = useApi(`/api/lessons/${encodeURIComponent(id)}`, [id]);
  const [session, setSession] = useState<any>(null);
  const [sessionError, setSessionError] = useState<string | null>(null);
  const [tab, setTab] = useState<string>("lesson");
  const [focusMode, setFocusMode] = useState(false);

  // One session per lesson visit: resume the open one, otherwise start a new one.
  useEffect(() => {
    if (!lesson) return;
    let cancelled = false;
    (async () => {
      try {
        let s = lesson.resumable_session;
        if (s && s.state === "paused") s = await api(`/api/sessions/${s.id}/transition`, { method: "POST", json: { to: "active" } });
        if (!s) s = await api("/api/sessions", { method: "POST", json: { kind: "lesson", lesson_id: lesson.id } });
        if (!cancelled) setSession(s);
      } catch (e) {
        if (!cancelled) setSessionError(e instanceof Error ? e.message : String(e));
      }
    })();
    return () => { cancelled = true; };
  }, [lesson?.id]);

  // Leaving the page pauses the session so it can be resumed later (from the portal or by an agent).
  useEffect(() => {
    if (!session) return;
    const pause = () => {
      fetch(`/api/sessions/${session.id}/transition`, {
        method: "POST", keepalive: true,
        headers: { "Content-Type": "application/json", "X-LOS-Token": document.querySelector<HTMLMetaElement>('meta[name="los-token"]')?.content ?? "" },
        body: JSON.stringify({ to: "paused" }),
      }).catch(() => {});
    };
    addEventListener("pagehide", pause);
    return () => { removeEventListener("pagehide", pause); pause(); };
  }, [session?.id]);

  if (loading && !lesson) return <Loading />;
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  const frames = lesson.artifacts.filter((a: any) => FRAME_TYPES.includes(a.type));
  const tabs = [
    ...frames.map((a: any, i: number) => ({ key: i === 0 ? "lesson" : `art-${i}`, label: a.title ?? (i === 0 ? "Lesson" : a.type.replace("_", " ")), art: a })),
    ...(lesson.notes.length ? [{ key: "notes", label: "Notes" }] : []),
    { key: "about", label: "Objectives and sources" },
  ];
  const active = tabs.find((t) => t.key === tab) ?? tabs[0];

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3 mb-2">
        <Breadcrumbs items={[{ label: "Lessons", href: "#/lessons" }, { label: lesson.title }]} />
        <button type="button" className="btn btn-sm btn-ghost" onClick={() => setFocusMode((f) => !f)} aria-pressed={focusMode}>
          <Icon name="focus" className="w-3.5 h-3.5" />
          <span>{focusMode ? "Show details" : "Reading focus"}</span>
        </button>
      </div>

      {!focusMode && (
        <PageHeader title={lesson.title} intro={lesson.description}>
          <div className="mt-4"><BloomLadder objectives={lesson.objectives} /></div>
        </PageHeader>
      )}
      {sessionError && <ErrorBox message={sessionError} />}
      {!focusMode && lesson.resumable_session && session && (
        <p className="text-xs text-muted mb-3">Resumed your session from {when(lesson.resumable_session.updated_at)}.</p>
      )}

      <div role="tablist" aria-label="Lesson views" className="flex gap-1 border-b border-line mb-6 overflow-x-auto">
        {tabs.map((t) => (
          <button key={t.key} role="tab" aria-selected={active.key === t.key} onClick={() => setTab(t.key)}
            className={`px-3 py-2 text-sm whitespace-nowrap border-b-2 -mb-px transition-colors ${
              active.key === t.key ? "border-accent text-ink font-semibold" : "border-transparent text-muted hover:text-ink"
            }`}>
            {t.label}
          </button>
        ))}
      </div>

      {"art" in active && active.art && (session
        ? <LessonFrame key={`${session.id}-${active.art.path}`} src={lesson.artifact_base + active.art.path} title={active.label}
            description={active.art.description} session={session} lesson={lesson} primary={active.key === "lesson"} />
        : !sessionError && <Loading />)}
      {frames.length === 0 && active.key === "lesson" && <Empty>This lesson has no interactive page. See the notes.</Empty>}
      {active.key === "notes" && lesson.notes.map((n: any) => <article key={n.path} className="max-w-[72ch]"><Markdown source={n.markdown} /></article>)}
      {active.key === "about" && <About lesson={lesson} />}

      {session && <SessionFooter session={session} lesson={lesson} onChange={setSession} />}
    </>
  );
}

function LessonFrame({ src, title, description, session, lesson, primary }:
  { src: string; title: string; description?: string; session: any; lesson: any; primary: boolean }) {
  const ref = useRef<HTMLIFrameElement>(null);
  const bridgeRef = useRef<LessonBridge | null>(null);
  const [warning, setWarning] = useState<string | null>(null);
  const [height, setHeight] = useState(760);

  useEffect(() => {
    const iframe = ref.current!;
    const bridge = new LessonBridge({
      iframe, sessionId: session.id, lessonId: lesson.id, lessonVersion: session.lesson_version ?? lesson.current_version,
      resumeState: primary ? session.resume_state ?? {} : {}, theme: currentTheme(), queue,
      saveState: async (sid, state) => { if (primary) await api(`/api/sessions/${sid}/resume-state`, { method: "PUT", json: state }); },
      onResize: (h) => setHeight(Math.max(520, h + 16)),
      onWarning: setWarning,
    });
    bridgeRef.current = bridge;
    bridge.start();
    iframe.src = src;
    const onTheme = (e: Event) => {
      const next = (e as CustomEvent<Theme>).detail;
      if (next) bridge.setTheme(next);
    };
    window.addEventListener("los:theme", onTheme);
    return () => {
      window.removeEventListener("los:theme", onTheme);
      bridge.dispose();
      bridgeRef.current = null;
    };
  }, [src, session.id]);

  return (
    <figure className="m-0">
      {warning && <ErrorBox message={warning} />}
      {/* allow-scripts only: an opaque origin with no access to the portal, its cookies or storage. */}
      <iframe ref={ref} title={title} sandbox="allow-scripts" referrerPolicy="no-referrer"
        className="w-full rounded-lg border border-line bg-bg" style={{ height }} />
      <figcaption className="mt-2.5 flex flex-wrap gap-3 justify-between items-center text-xs text-muted">
        <span>{description ?? "Interactive lesson. Runs isolated from the portal; it can only send learning records through the portal."}</span>
        <span className="flex items-center gap-3">
          <button type="button" className="hover:text-ink hover:underline" onClick={() => setHeight((h) => Math.max(420, h - 220))}>Shorter</button>
          <button type="button" className="hover:text-ink hover:underline" onClick={() => setHeight((h) => h + 220)}>Taller</button>
          <a className="inline-flex items-center gap-1 hover:text-ink hover:underline" href={src} target="_blank" rel="noreferrer">
            <span>Open alone (not recorded)</span>
            <Icon name="external" className="w-3 h-3" />
          </a>
        </span>
      </figcaption>
    </figure>
  );
}

function About({ lesson }: { lesson: any }) {
  return (
    <div className="max-w-[78ch]">
      <Section title="Learning objectives">
        <ul className="divide-y divide-line-subtle">
          {lesson.objectives.map((o: any) => (
            <li key={o.id} className="py-3 grid grid-cols-[1fr_auto] gap-3 items-baseline">
              <div>
                <p className="text-sm text-ink">{o.description}</p>
                <p className="text-xs text-muted capitalize mt-0.5">{o.bloom} · {o.rationale}</p>
              </div>
              <StatusBadge status={o.status} />
            </li>
          ))}
        </ul>
      </Section>
      {lesson.prerequisites.length > 0 && <Section title="Builds on"><p className="text-sm text-ink-secondary">{lesson.prerequisites.join(", ")}</p></Section>}
      <Section title="Assessments">
        {lesson.assessments.length === 0 ? <Empty>No assessments for this lesson.</Empty> : (
          <ul className="space-y-1.5 text-sm">{lesson.assessments.map((a: any) => (
            <li key={a.id}><a className="text-accent hover:underline font-medium" href={a.mode === "practice" ? `#/practice/${lesson.id}` : `#/assessments/${a.id}`}>{a.title}</a> <span className="text-muted text-xs">({a.mode})</span></li>
          ))}</ul>
        )}
      </Section>
      <Section title="Sources">
        {lesson.sources.length === 0 ? <Empty>No sources listed.</Empty> : (
          <ul className="space-y-2 text-sm">{lesson.sources.map((s: any, i: number) => (
            <li key={i}>{s.url ? <a className="text-accent hover:underline" href={s.url} target="_blank" rel="noreferrer">{s.title ?? s.url}</a> : s.title}
              {s.type && <span className="text-muted text-xs"> ({s.type.replace("_", " ")})</span>}{s.note && <span className="text-muted"> · {s.note}</span>}</li>
          ))}</ul>
        )}
        {lesson.limitations && <p className="text-xs text-muted mt-3">Limitations: {lesson.limitations}</p>}
      </Section>
    </div>
  );
}

function SessionFooter({ session, lesson, onChange }: { session: any; lesson: any; onChange: (s: any) => void }) {
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const finish = async () => {
    setBusy(true);
    try {
      await queue.retryNow();
      const s = await api(`/api/sessions/${session.id}/transition`, { method: "POST", json: { to: "completed" } });
      onChange(s);
      setMsg(s.state === "awaiting_assessment"
        ? `Session closed. ${s.pending_evaluations} written answer(s) wait for evaluation: ask your agent to check them.`
        : "Session completed. Your evidence is saved.");
    } catch (e) {
      setMsg(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  const open = session.state === "active" || session.state === "paused";
  const summative = lesson.assessments.find((a: any) => a.mode === "summative");
  return (
    <div className="mt-8 pt-4 border-t border-line flex flex-wrap items-center gap-3 text-sm">
      <span className="text-xs text-muted font-mono">Session {session.id} · {session.state.replace("_", " ")}</span>
      {open && <button className="btn" disabled={busy} onClick={finish}>Finish session</button>}
      {lesson.assessments.some((a: any) => a.mode === "practice") && <a className="btn" href={`#/practice/${lesson.id}`}>Practise</a>}
      {summative && <a className="btn btn-primary" href={`#/assessments/${summative.id}`}>Take the final check</a>}
      {msg && <p role="status" className="w-full text-sm text-ink-secondary">{msg}</p>}
    </div>
  );
}
