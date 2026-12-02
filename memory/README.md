# memory/

Learner memory. `learning.db` (SQLite) is the source of truth for everything about *you*: sessions, answers,
evaluations, misconceptions, reviews. The Markdown files here (`PROFILE.md`, `PROGRESS.md`, `CONTEXT.md`) are
generated views of it for people and agents; regenerate them with `los context`. Do not edit them by hand.

This folder is excluded from version control by default (see `.gitignore`), except this README.
Back up with `los backup` (never copy `learning.db` while the runtime is running).
