import { useEffect, useState } from "react";
import { SyncBanner } from "./ui";
import Overview from "./pages/Overview";
import Curriculum from "./pages/Curriculum";
import { LessonList, LessonView } from "./pages/Lessons";
import Practice from "./pages/Practice";
import Review from "./pages/Review";
import { AssessmentList, TakeAssessment } from "./pages/Assessments";
import Knowledge from "./pages/Knowledge";
import Analytics from "./pages/Analytics";
import Settings, { applyTheme } from "./pages/Settings";

export const NAV = [
  { path: "", label: "Overview" },
  { path: "curriculum", label: "Curriculum" },
  { path: "lessons", label: "Lessons" },
  { path: "practice", label: "Practice" },
  { path: "review", label: "Review" },
  { path: "assessments", label: "Assessments" },
  { path: "knowledge", label: "Knowledge" },
  { path: "analytics", label: "Analytics" },
  { path: "settings", label: "Settings" },
];

function parse(hash: string) {
  const parts = hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  return { page: parts[0] ?? "", arg: parts[1] };
}

export function useRoute() {
  const [route, setRoute] = useState(parse(location.hash));
  useEffect(() => {
    const on = () => setRoute(parse(location.hash));
    addEventListener("hashchange", on);
    return () => removeEventListener("hashchange", on);
  }, []);
  return route;
}

export function go(path: string) {
  location.hash = `#/${path}`;
}

function Page({ page, arg }: { page: string; arg?: string }) {
  switch (page) {
    case "": return <Overview />;
    case "curriculum": return <Curriculum />;
    case "lessons": return arg ? <LessonView id={arg} /> : <LessonList />;
    case "practice": return <Practice focus={arg} />;
    case "review": return <Review />;
    case "assessments": return arg ? <TakeAssessment id={arg} /> : <AssessmentList />;
    case "knowledge": return <Knowledge />;
    case "analytics": return <Analytics />;
    case "settings": return <Settings />;
    default:
      return <p>That page does not exist. <a className="text-accent underline" href="#/">Go to the overview</a>.</p>;
  }
}

export default function App() {
  const { page, arg } = useRoute();
  useEffect(() => applyTheme(), []);
  useEffect(() => {
    const label = NAV.find((n) => n.path === page)?.label ?? "Learning OS";
    document.title = `${label} · Learning OS`;
    document.getElementById("main")?.focus({ preventScroll: true });
    scrollTo(0, 0);
  }, [page, arg]);

  return (
    <div className="min-h-screen md:grid md:grid-cols-[13rem_1fr]">
      <a href="#main" onClick={(e) => { e.preventDefault(); document.getElementById("main")?.focus(); }}
        className="sr-only focus:not-sr-only focus:absolute focus:m-2 focus:px-3 focus:py-2 focus:bg-elevated">Skip to content</a>
      <nav aria-label="Main" className="md:sticky md:top-0 md:h-screen border-b md:border-b-0 md:border-r border-line px-4 py-5 md:py-8">
        <a href="#/" className="block font-semibold tracking-tight text-[length:var(--los-text-lg)] mb-4 md:mb-8">Learning OS</a>
        <ul className="flex md:flex-col gap-1 overflow-x-auto text-sm">
          {NAV.map((n) => {
            const active = n.path === page;
            return (
              <li key={n.path}>
                <a href={`#/${n.path}`} aria-current={active ? "page" : undefined}
                  className={`block whitespace-nowrap rounded-md px-3 py-1.5 ${active ? "bg-accent-soft text-accent font-semibold" : "text-muted hover:text-ink hover:bg-surface"}`}>
                  {n.label}
                </a>
              </li>
            );
          })}
        </ul>
      </nav>
      <div className="min-w-0">
        <SyncBanner />
        <main id="main" tabIndex={-1} className="px-5 md:px-12 py-8 md:py-12 max-w-[1040px] outline-none">
          <Page page={page} arg={arg} />
        </main>
      </div>
    </div>
  );
}
