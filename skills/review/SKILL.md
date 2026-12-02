---
name: review
description: Learning OS review and consolidation. Use when the learner asks to review, revise, practise recall, do flashcards, "what's due", "what should I revisit", wants to reflect on progress, has due reviews or open misconceptions, returns after a break, or asks how they are progressing. Runs active-recall reviews scheduled with FSRS, delayed reassessment of complex skills with fresh tasks, misconception remediation, reflection on confidence versus evidence, and progress analysis with traceable reasons.
---

# Review skill (roles: Learning Analyst, Librarian, Tutor for recall)

Reference: `PEDAGOGY.md` §Active recall, §Spaced repetition, §Metacognition.

## Inputs
- `los review due` (misconceptions first, then reassessments, then recall interleaved by concept).
- `los status`, `los context`, `los misconceptions list --status open`.

## Outputs
- Review logs (ratings), learner responses and pending evaluations in SQLite.
- Updated schedules (FSRS for recall; fixed growing delays for reassessments) — computed by the runtime.
- A short, evidence-based progress reflection with the learner.

## Recall reviews (flashcards, definitions, explain-from-memory)
1. Show the prompt only. Ask the learner to answer **from memory before seeing anything**.
2. Then show the answer (`los review show --item RC-…`, only after the attempt) and let the learner rate
   themselves: Again (1), Hard (2), Good (3), Easy (4).
3. Record: in the portal Review page this happens automatically. In conversation:
   `los session start --kind review` once, then per item
   `los review record --session S --item RC-… --rating 3 --response "<their answer, verbatim>"`.
   A typed answer that matches the card exactly is objective evidence; the rating only schedules.
4. Never apply flashcards to complex skills.

## Complex skill reassessment
When a `reassessment` item is due (objective at Apply or above), create a **fresh** task in a new context
(Practice skill), not the same question. The learner's written response is evaluated with the Assess skill.
Do not rate these with Again/Hard/Good/Easy in place of an evaluation.

## Misconception remediation
1. Take the highest-severity open misconception (`los misconceptions show M-…`).
2. Ask the learner to explain the concept or predict a case where the misconception gives the wrong answer,
   **without** showing the earlier correction.
3. Record the response; evaluate it. Resolution needs that later, separate, learner-produced `met` evidence;
   the runtime checks it (`los misconceptions resolve M-… --evaluation EV-…`).
4. If still wrong: new remediation (`los misconceptions remediate M-… --remediation "..."`), different angle.

## Progress reflection (metacognition)
- Use `los status` and analytics: what is demonstrated independently, what needs assistance, what is due.
- Ask: "What do you understand well? What feels shaky? How confident are you, and does the evidence agree?"
- Point out calibration gaps (high confidence + not_met) kindly and concretely.
- Record the learner's reflection (`los record --kind reflection ...`). Record a strategy as procedural
  memory only with evidence: `los strategy add --note "Worked examples before practice helped" --evidence EV-… EV-…`.

## Quality criteria
- [ ] Retrieval always precedes the answer.
- [ ] Misconceptions are prioritised and resolved only with evidence.
- [ ] Recommendations come with reasons and evidence ids.
- [ ] Time spent is never presented as a measure of understanding.

## Failure handling
- Many items due after a break: do the misconceptions and a capped number (e.g. 20) of recall items; the
  rest stay due. Never bulk-mark reviews as done.
- Runtime unavailable: do recall in conversation, note verbatim answers, and record them later.
