# Learning OS Starter

A local, private learning workspace that turns a coding agent (Claude Code, OpenAI Codex, OpenCode, …) into a tutor
that plans, teaches, builds interactive lessons, assesses what you can actually do, and remembers it across sessions.

Most "AI tutors" produce content and count activity. Learning OS is built around evidence: every claim that you can do
something rests on an evaluated answer, an explanation in your own words, or independent practice, never on having
read a page. It schedules reviews so knowledge lasts, tracks misconceptions until later evidence shows they are gone,
and withdraws help as you improve so you end up able to do it without the AI.

## What you get

- **Conversational learning with your agent.** Say "I want to learn Kubernetes networking" or "test me on what we did
  yesterday". No commands to memorise: the agent routes your intent to the right workflow (see `AGENTS.md`).
- **Interactive lessons** generated into `learning/`: predictions, simulations, diagrams, Feynman explanations, graded
  hints. They run isolated in your browser and record what you do.
- **Learning Portal** at `http://127.0.0.1:8765`: overview with your next step and why, curriculum with Bloom levels and
  a concept map, lessons, practice, spaced review (FSRS), assessments with rubrics, knowledge base, analytics, settings.
- **Persistent memory** in one SQLite file: sessions, answers, evaluations, objective status, misconceptions, review
  history, so any agent can pick up exactly where the last one stopped.
- **Honest assessment.** Choice questions are graded by the runtime; written answers wait for your agent to evaluate
  them against a published rubric, recording any help you had.
- **Your data stays yours**: local only, excluded from git, with backup, restore, export and delete.

## Requirements

- Python 3.11+ and Node.js 20+ (Node is used to build the portal once).
- A coding agent that can read `AGENTS.md` and run shell commands. No paid API or cloud account is needed by Learning OS itself.
- Tested on Windows 11 with Python 3.13 and Node 24. macOS and Linux use the same commands but were not tested for this release.

## Quick start

```bash
# 1. Create your own repository from this template (GitHub: "Use this template"), then clone it.
git clone https://github.com/<you>/<your-learning-repo>.git && cd <your-learning-repo>

# 2. Install and build (creates .venv and node_modules locally)
python bootstrap.py

# 3. Start the portal (keep it running in its own terminal)
.venv/Scripts/los serve --open      # Windows
.venv/bin/los serve --open          # macOS / Linux
```

Then open your coding agent in the same folder and talk to it:

> I'd like to learn how containers talk to each other. I know basic Linux and have run docker a few times. About 3 hours a week.

The agent first asks a few questions about what you want to be able to do, why, how deep, what is out of scope and
how much time you have, gives you a few short diagnostic questions, and shows you a summary to correct. It records
this as your learning requirements (`los requirements show`), then initialises the workspace (`los init`), proposes a
curriculum in which every module says which of your goals it serves, builds the first lesson in `learning/`, and
the portal shows it immediately. When your goals change, just say so: the agent saves a new version of the
requirements and adapts the plan. Open it from the overview and work through it.

### Try an example first

```bash
.venv/Scripts/los demo devops ../los-demo    # also: history, music
.venv/Scripts/los --workspace ../los-demo serve --open
```

## Using it day to day

| You want to… | Do this |
|---|---|
| Start or continue learning | Ask your agent ("let's continue", "what's next?") or open the portal overview. |
| Take a lesson | Portal → Lessons. Your place is saved; closing the tab pauses the session. |
| Get written answers evaluated | Tell your agent "check my pending answers". The portal shows how many are waiting. |
| Review | Portal → Review, or ask the agent to quiz you. Recall first, then rate yourself honestly. |
| See why something is recommended | Every recommendation shows its reason and the evidence ids behind it. |

### Processing pending assessments

The portal cannot call your agent (it never uses your subscription or API keys). Explanations, practice work and
written answers are stored as **pending**. When you next talk to your agent, it runs `los pending`, evaluates each
answer against its rubric (`los evaluate …`), and the results appear in the portal. Evaluated feedback appears next to
your answer under Practice and Assessments.

## Workspace initialisation

`los init` (run by the agent, or by you) writes `learning.yaml`, creates `memory/`, and records your profile and goals:

```bash
los init --domain "Container networking" --name "Sam" --goal "Debug container networking on my own" --weekly-minutes 180
```

A new repository made from the template contains no learner history: `memory/` is git-ignored and created on first use.

## Agents

| Runtime | How it finds Learning OS | Status |
|---|---|---|
| Claude Code | `CLAUDE.md` imports `AGENTS.md`; skills in `.claude/skills/` | Used throughout development |
| OpenAI Codex | `AGENTS.md`; skills in `.agents/skills/` | Not tested for this release |
| OpenCode | `AGENTS.md`; skills in `.agents/skills/` | Not tested for this release |
| Anything else | Point it at `AGENTS.md`; it uses the `los` CLI | Works if the agent can run shell commands |

`skills/` is the single source of the workflows; the adapter folders contain only short pointers (`los adapters sync`
regenerates them, `los adapters check` verifies them).

## Backup, restore, export, delete

```bash
los backup                       # consistent snapshot in memory/backups/
los backups                      # list them
los restore <file> --yes         # verifies the file, makes a safety backup first, then restores
los export --out my-learning.zip # JSON, JSONL, CSV and Markdown
los delete-data --confirm "DELETE MY LEARNING DATA" [--include-backups]
```

The same actions are in the portal under Settings.

## Upgrading

A repository created from a GitHub template does not receive later fixes automatically. To upgrade:

```bash
git clone https://github.com/<upstream>/learning-os-starter.git ../los-upstream
los upgrade ../los-upstream --dry-run    # shows exactly which framework paths would change
los upgrade ../los-upstream              # copies them; keeps replaced files in memory/backups/upgrade-<time>/
python bootstrap.py                      # reinstall and rebuild
```

`learning/`, `memory/` and `learning.yaml` are never touched. Database migrations run automatically on start.
Stop `los serve` before upgrading.

## Testing

```bash
.venv/Scripts/python -m pytest runtime/tests     # runtime, API security, domains
npm test                                         # SDK and portal (vitest)
npx playwright install chromium && npm run test:e2e   # end-to-end scenarios against a real runtime
npm run typecheck
```

## Limitations

- Open-ended answers are only evaluated when you ask your agent; there is no background evaluation.
- Evaluation quality depends on the agent and model you use; rubrics, rationales and evidence are stored so you can
  check and challenge any judgement.
- The portal is for one learner on one computer. It listens on 127.0.0.1 only and is not designed to be exposed on a network.
- Generated lessons are only as accurate as their sources: check the sources listed in each lesson.
- No automated test can show that this framework improves learning; the pedagogy rests on the research cited in `PEDAGOGY.md`.
- Lessons cannot load anything from the internet (no CDNs, web fonts or embeds) by design.

## Troubleshooting

| Problem | Fix |
|---|---|
| Portal says the runtime is not reachable | Start `los serve`. Answers given meanwhile are kept in the browser and sent when it returns. |
| "Portal not built" page | Run `npm ci && npm run build` (or `python bootstrap.py`). |
| A lesson does not appear | `los validate` lists content errors; Settings → Rescan learning content. |
| Port 8765 in use | `los serve --port 8777`, or set `runtime.port` in `learning.yaml`. |
| Windows: install fails with "file is being used by another process" | Stop `los serve` first; it holds `los.exe` open. |
| Records refused by the runtime | Settings → Sync lists them with the reason; retry or discard. |
| Something looks wrong | `los doctor` checks the database, content, build, adapters and `.gitignore`. |

## Documentation

- `AGENTS.md`: the operating contract for agents (start here if you are an agent).
- `PEDAGOGY.md`: the learning science behind every rule, with references and limits.
- `DESIGN.md`: the visual and interaction design system for the portal and lessons.
- `ARCHITECTURE.md`: components, data, contracts, security model, decisions.
- `skills/*/SKILL.md`: the seven workflows (curriculum, research, teach, design, practice, assess, review).

## Contributing

Keep domain content out of the framework (`runtime/`, `skills/`), keep learner data out of git, and run the three test
suites before proposing a change. Pedagogical changes should cite their evidence in `PEDAGOGY.md`.
