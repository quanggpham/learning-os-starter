import { useEffect, useState } from "react";
import { Icon, type IconName, SyncBanner } from "./ui";
import Overview from "./pages/Overview";
import Curriculum from "./pages/Curriculum";
import { LessonList, LessonView } from "./pages/Lessons";
import Practice from "./pages/Practice";
import Review from "./pages/Review";
import { AssessmentList, TakeAssessment } from "./pages/Assessments";
import Knowledge from "./pages/Knowledge";
import Analytics from "./pages/Analytics";
import Settings, { applyTheme, currentTheme, type Theme } from "./pages/Settings";

interface NavItem {
  path: string;
  label: string;
  icon: IconName;
  group: string;
}

export const NAV: NavItem[] = [
  { path: "", label: "Overview", icon: "overview", group: "Learn" },
  { path: "curriculum", label: "Curriculum", icon: "curriculum", group: "Learn" },
  { path: "lessons", label: "Lessons", icon: "lessons", group: "Learn" },
  { path: "practice", label: "Practice", icon: "practice", group: "Practice & Retain" },
  { path: "review", label: "Review", icon: "review", group: "Practice & Retain" },
  { path: "assessments", label: "Assessments", icon: "assessments", group: "Practice & Retain" },
  { path: "knowledge", label: "Knowledge", icon: "knowledge", group: "Reference" },
  { path: "analytics", label: "Analytics", icon: "analytics", group: "Reference" },
  { path: "settings", label: "Settings", icon: "settings", group: "Workspace" },
];

const GROUPS = ["Learn", "Practice & Retain", "Reference", "Workspace"];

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
      return <p className="text-sm text-muted">That page does not exist. <a className="text-accent underline" href="#/">Go to the overview</a>.</p>;
  }
}

export default function App() {
  const { page, arg } = useRoute();
  const [theme, setTheme] = useState<Theme>(() => currentTheme());

  useEffect(() => {
    applyTheme(theme);
  }, [theme]);

  useEffect(() => {
    const sync = (e: Event) => {
      const next = (e as CustomEvent<Theme>).detail;
      if (next) setTheme(next);
    };
    window.addEventListener("los:theme", sync);
    return () => window.removeEventListener("los:theme", sync);
  }, []);

  useEffect(() => {
    const label = NAV.find((n) => n.path === page)?.label ?? "Learning OS";
    document.title = `${label} · Learning OS`;
    document.getElementById("main")?.focus({ preventScroll: true });
    scrollTo(0, 0);
  }, [page, arg]);

  const chooseTheme = (t: Theme) => {
    localStorage.setItem("los.theme", t);
    applyTheme(t);
    setTheme(t);
    window.dispatchEvent(new CustomEvent("los:theme", { detail: t }));
  };

  return (
    <div className="min-h-screen md:grid md:grid-cols-[14.25rem_1fr] bg-bg text-ink">
      <a href="#main" onClick={(e) => { e.preventDefault(); document.getElementById("main")?.focus(); }}
        className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:m-2 focus:px-3 focus:py-2 focus:rounded-sm focus:bg-elevated focus:border focus:border-line">
        Skip to content
      </a>

      <nav aria-label="Main" className="md:sticky md:top-0 md:h-screen md:flex md:flex-col md:justify-between bg-bg-subtle border-b md:border-b-0 md:border-r border-line px-3 py-3 md:py-5">
        <div>
          <div className="flex items-center justify-between px-2 mb-3 md:mb-6">
            <a href="#/" className="inline-flex items-center gap-2 font-semibold tracking-tight text-sm text-ink">
              <Icon name="brand" className="w-4 h-4 text-accent" />
              <span>Learning OS</span>
            </a>
            <ThemeButtons theme={theme} onChange={chooseTheme} className="md:hidden" />
          </div>

          <div className="flex md:flex-col gap-3 md:gap-5 overflow-x-auto pb-1 md:pb-0">
            {GROUPS.map((group) => (
              <div key={group} className="flex md:flex-col gap-0.5 shrink-0">
                <p className="hidden md:block px-2 mb-1 text-[11px] font-semibold uppercase tracking-wider text-muted/80">{group}</p>
                <ul className="flex md:flex-col gap-0.5 text-[13.5px]">
                  {NAV.filter((n) => n.group === group).map((n) => {
                    const active = n.path === page;
                    return (
                      <li key={n.path}>
                        <a href={`#/${n.path}`} aria-current={active ? "page" : undefined}
                          className={`flex items-center gap-2 whitespace-nowrap rounded-sm px-2.5 py-1.5 transition-colors ${
                            active
                              ? "bg-accent-soft text-accent font-semibold"
                              : "text-muted hover:text-ink hover:bg-surface-hover"
                          }`}>
                          <Icon name={n.icon} className="w-4 h-4 shrink-0" />
                          <span>{n.label}</span>
                        </a>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </div>
        </div>

        <div className="hidden md:flex items-center justify-between px-2 pt-3 border-t border-line-subtle">
          <span className="text-[11px] text-muted">Theme</span>
          <ThemeButtons theme={theme} onChange={chooseTheme} />
        </div>
      </nav>

      <div className="min-w-0 flex flex-col">
        <SyncBanner />
        <main id="main" tabIndex={-1} className="w-full px-5 md:px-10 lg:px-12 py-7 md:py-10 max-w-[1080px] outline-none">
          <Page page={page} arg={arg} />
        </main>
      </div>
    </div>
  );
}

function ThemeButtons({ theme, onChange, className = "" }: { theme: Theme; onChange: (t: Theme) => void; className?: string }) {
  const opts: { id: Theme; label: string; icon: IconName }[] = [
    { id: "light", label: "Light theme", icon: "sun" },
    { id: "dark", label: "Dark theme", icon: "moon" },
    { id: "system", label: "System theme", icon: "monitor" },
  ];
  return (
    <div className={`inline-flex items-center gap-0.5 p-0.5 rounded-sm border border-line bg-surface ${className}`} role="group" aria-label="Theme">
      {opts.map((o) => (
        <button key={o.id} type="button" onClick={() => onChange(o.id)} title={o.label} aria-label={o.label}
          aria-pressed={theme === o.id}
          className={`p-1 rounded-xs transition-colors ${theme === o.id ? "bg-accent-soft text-accent" : "text-muted hover:text-ink"}`}>
          <Icon name={o.icon} className="w-3.5 h-3.5" />
        </button>
      ))}
    </div>
  );
}
