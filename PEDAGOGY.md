# Pedagogy

Learning OS aims at **accurate knowledge, durable understanding, practical competence, independent reasoning and
transfer**. It does not optimise time spent, lessons generated or quizzes completed. This document explains the methods,
where each one is built into the system, when to use it, and its limits. References are at the end; where evidence is
indirect or contested, the text says so.

## 1. Three core pillars

### 1.1 Bloom's taxonomy (revised): what "knowing" means

Every learning objective has one cognitive level from the revised taxonomy (Anderson & Krathwohl, 2001; Krathwohl, 2002):

| Level | Learner can… | Typical evidence |
|---|---|---|
| Remember | recall facts and terms | recall prompt, exact short answer, flashcard |
| Understand | explain, classify, compare, predict | explanation in own words, prediction with reason |
| Apply | carry out a procedure in a given situation | worked task, configuration, calculation |
| Analyze | break down, find causes, distinguish relevant from irrelevant | diagnosis, comparison, debugging |
| Evaluate | judge against criteria, critique | critique with criteria, calibrated judgement |
| Create | design or produce something new | design, plan, original artifact |

**In the system:** objectives in `manifest.yaml` must use an observable verb and a `bloom` level. The portal shows a
Bloom ladder per lesson. The runtime counts **recognition** evidence (choosing among options) only for `remember`
objectives; anything higher needs **produced** evidence (an answer, explanation or solution). A quiz score cannot make an
"analyze" objective demonstrated.

**Limits:** the levels are not a strict hierarchy, and one task can involve several. Levels are a design and evidence
tool, not a claim about how the mind is organised.

### 1.2 Socratic questioning: the learner does the thinking

The tutor asks before it tells: clarifying questions, probing assumptions and evidence, exploring consequences and
alternative views (Paul & Elder, 2007). Lessons contain "Before you…" Socratic prompts and **predict-first** activities
that commit the learner to an answer before the explanation.

**In the system:** `skills/teach` makes questioning the default; predictions are recorded as evidence; hints are
questions before they are answers (§5).

**Use when** the learner has enough prior knowledge to reason. **Do not** use it to withhold basic information from a
novice: unguided discovery overloads novices (Kirschner, Sweller & Clark, 2006). Switch to a worked example and come
back to questions.

**Evidence:** support is indirect. Interactive tutoring that makes learners construct answers outperforms passive
explanation (Chi et al., 2001), but "Socratic method" names a family of practices rather than one tested intervention.

### 1.3 The Feynman technique: explain it simply, find the gaps

The learner explains a concept in plain words to an imagined novice, finds where the explanation breaks, studies that
gap, and explains again.

**In the system:** `feynman` and `teach_back` items, Feynman forms in lessons, `los record --kind feynman` for spoken
explanations. These are always evaluated against a rubric by the Examiner; they are never auto-graded, and the tutor's
own explanation is never counted as the learner's.

**Evidence:** there are no controlled studies of the "Feynman technique" under that name. It is justified by
**self-explanation** effects (Chi et al., 1994) and **learning by teaching / explaining** effects (Fiorella & Mayer,
2013). Explanations can sound fluent and still be wrong, which is why a rubric, not fluency, decides.

## 2. Supporting methods

| Method | What it is | Where it lives | Use / limits |
|---|---|---|---|
| **Active recall** | Retrieve from memory before seeing the answer; testing improves retention more than re-reading (Roediger & Karpicke, 2006; Dunlosky et al., 2013). | Review page: type the answer, then reveal, then rate. Recall flashcards per lesson. | Strongest for facts and definitions; combine with explanation for understanding. |
| **Spaced repetition** | Reviews spread over growing intervals beat massed study (Cepeda et al., 2006). | FSRS scheduler (py-fsrs, desired retention 0.9; Ye, Su & Cao, 2022) for recall items. | Self-ratings drive scheduling only. They are never evidence of mastery. |
| **Complex-skill reassessment** | Skills are retested with *fresh tasks* after delays, not flashcards. | Apply-level and higher objectives demonstrated with produced evidence get reassessment items at 3, 10, 30, 90 days. An overdue reassessment turns the objective into "review needed". | Interval values are a design choice, not an empirically optimised schedule. |
| **Deliberate practice** | Focused practice on specific weaknesses with feedback (Ericsson et al., 1993). | Practice sets target developing objectives; recommendations point to them. | Effects vary widely by domain (Macnamara et al., 2014); practice quality matters more than amount. |
| **Scaffolding and fading** | Support the learner can't yet do without, withdrawn as competence grows (Wood, Bruner & Ross, 1976; Kalyuga et al., 2003). | Five hint levels; assistance recorded; "independent" status requires success without hints. | Over-scaffolding experienced learners hurts (expertise reversal). |
| **Mastery learning** | Move on when objectives are demonstrated, with corrective work when they are not (Bloom, 1968; Kulik et al., 1990). | Prerequisite checks in recommendations; "developing" objectives come before new lessons. | Advisory, not a lock: the learner may still open any lesson. |
| **Problem-based learning** | Learning organised around realistic problems (Hmelo-Silver, 2004). | Lessons open with a concrete problem; labs (e.g. the broken compose file). | Needs guidance for novices (Kirschner et al., 2006). |
| **Experiential learning** | Cycles of concrete experience, reflection, conceptualisation and experimentation (Kolb, 1984). | Simulations → explanation → reflection prompts. | Kolb's cycle is a useful design frame; its learning-styles extensions are not supported (Pashler et al., 2008). |
| **Interleaving** | Mixing related problem types improves discrimination (Rohrer & Taylor, 2007). | The review queue interleaves recall items round-robin across concepts. | Benefits are largest for similar, confusable categories (Brunmair & Richter, 2019); not used for first exposure. |
| **Metacognition** | Monitoring one's own understanding (Flavell, 1979). | Confidence ratings on answers, calibration in Analytics, reflection prompts. | Self-assessment is noisy; it informs, never decides status. |
| **Cognitive load** | Working memory is limited; extraneous load harms learning (Sweller, 1988). | Lesson structure: one idea per section, worked examples, no decorative motion. | Design guidance, not a measurement. |
| **Feedback** | Feedback is effective when it is about the task and how to improve (Hattie & Timperley, 2007). | Targeted per-choice feedback, rubric-based feedback text from the Examiner. | Explanations are withheld until an attempt, or until the summative attempt is submitted. |

Learning OS does **not** adapt to "learning styles". Preferences (e.g. diagrams, pace) are respected as preferences.

## 3. Lesson design requirements

Every interactive lesson (see `skills/design`) has, in order:

1. Objectives with Bloom levels, and stated prerequisites.
2. An opening **problem or puzzle** that the lesson resolves.
3. Instruction in small steps, each followed by a check (retrieval or prediction).
4. At least one **predict → explore → explain** sequence where the domain allows an interaction (simulation, timeline,
   keyboard, diagram).
5. A **misconception** callout addressing a known wrong idea, and a **key insight** callout.
6. A Socratic prompt and a **Feynman** or explanation activity.
7. A summary, a reflection with confidence, and "I have finished this lesson" (which records study, not mastery).
8. Sources and limitations.

Interactive elements must serve an objective. Accessibility is required: text alternatives for diagrams, keyboard
operation, no information in colour alone, reduced-motion support.

## 4. Assessment principles

- **Objective-level:** every item targets one objective; status is per objective, not per lesson or per quiz.
- **Evidence-based statuses** (computed by the runtime from evaluated evidence, with a written reason):
  - *Not assessed*: no evidence. This is not the same as not knowing.
  - *Needs evidence*: only pending evaluations, or only recognition evidence for an objective above `remember`.
  - *Developing*: the latest valid evidence is partial or not met, and it was never demonstrated.
  - *Demonstrated*: latest valid evidence met, with assistance.
  - *Independent*: latest valid evidence met without hints or prompting.
  - *Review needed*: demonstrated before, but the latest evidence is weaker, a recall review lapsed, or a reassessment is overdue.
- **Completion is not mastery.** Finishing a lesson changes no objective status.
- **Rubrics** state expected evidence, criteria, acceptable alternatives, common misconceptions, what partial
  achievement looks like, independence requirements and limitations. They are shown to the learner before answering.
- **Provenance:** every evaluation records who judged (deterministic grader, agent with model name, or human), when, with
  which rubric version, and why. Re-evaluation supersedes; it never overwrites.
- **Formative vs summative:** checkpoints and practice give immediate feedback and allow retries; the final check gives
  no hints and shows feedback only after submission.
- **Transfer:** final checks include items in a new context (`transfer: true`).

## 5. Hint strategy

Hints come one level at a time and are recorded:

| Level | Purpose |
|---|---|
| 1 | Orient: a question pointing at the relevant idea. |
| 2 | Narrow: which part of the problem to look at. |
| 3 | Strategy: the method or rule to apply, not the result. |
| 4 | Partial step: one concrete step worked. |
| 5 | Full explanation: only after an attempt or an explicit, confirmed request; never during a summative check. |

Any hint used on an item makes a correct answer *assisted*. This is normal while learning; the goal is to need fewer.

## 6. Independence

An objective is **demonstrated independently** only when the latest valid evidence was met without hints, prompting
or worked steps. Agents must record conversational assistance (`--assistance 0-5`). Recommendations move from guided
practice to independent practice and then to new contexts (transfer). Reviews and reassessments check that independence lasts.

## 7. Misconceptions

A misconception is recorded with the learner's words, a correction and a severity. It is **resolved** only by a final
`met` evaluation of *produced* evidence about the same concept, given **after** the last observation and in a
**different session**. A misconception review item is scheduled one day later. Seeing the correction is never enough;
a reappearance reopens it.

## 8. Adaptive recommendations

The next step is chosen by fixed, explainable rules, in this order, and always shows its reason and evidence ids:

1. Pending evaluations (process with the agent) · 2. resume an interrupted session · 3. due misconception reviews ·
4. due reviews · 5. reassess objectives needing review · 6. targeted practice on developing objectives ·
7. assessment for studied but unassessed lessons · 8. the next lesson whose prerequisites are demonstrated ·
9. independent practice / extension / curriculum planning.

## 9. Quality review checklist (Critic)

Before a lesson or assessment is presented, check and fix:

- [ ] Each objective is observable (verb + condition) and has the right Bloom level.
- [ ] Every activity serves a listed objective; every objective is assessed by at least one item.
- [ ] Items are unambiguous; there is exactly one defensible key for deterministic items.
- [ ] Reference answers and explanations are correct and sourced where non-trivial.
- [ ] Hints do not reveal the answer before level 4–5.
- [ ] Feynman / explanation items require the learner's own explanation and have a rubric.
- [ ] Socratic prompts ask for reasoning, not recall of the next sentence.
- [ ] Interactive elements have an educational purpose and a text alternative.
- [ ] Higher-order objectives have produced-evidence items; recognition items only for `remember`.
- [ ] A transfer item exists in the final check.
- [ ] Sources are listed with access dates; limitations are stated; fictional material is labelled fictional.

`runtime/tests/server/test_pedagogy.py` checks the mechanically checkable parts of this list on the example domains
(objective coverage, rubric presence, recognition-only higher-order objectives, hints not containing the answer key,
transfer items, sources and limitations). Correctness, clarity and educational value need human or Critic review.
**No automated test can establish that this framework improves learning.**

## References

- Anderson, L. W., & Krathwohl, D. R. (Eds.). (2001). *A taxonomy for learning, teaching, and assessing: A revision of Bloom's taxonomy of educational objectives*. Longman.
- Bloom, B. S. (1968). Learning for mastery. *Evaluation Comment, 1*(2), 1–12.
- Brunmair, M., & Richter, T. (2019). Similarity matters: A meta-analysis of interleaved learning and its moderators. *Psychological Bulletin, 145*(11), 1029–1052.
- Cepeda, N. J., Pashler, H., Vul, E., Wixted, J. T., & Rohrer, D. (2006). Distributed practice in verbal recall tasks: A review and quantitative synthesis. *Psychological Bulletin, 132*(3), 354–380.
- Chi, M. T. H., de Leeuw, N., Chiu, M.-H., & LaVancher, C. (1994). Eliciting self-explanations improves understanding. *Cognitive Science, 18*(3), 439–477.
- Chi, M. T. H., Siler, S. A., Jeong, H., Yamauchi, T., & Hausmann, R. G. (2001). Learning from human tutoring. *Cognitive Science, 25*(4), 471–533.
- Dunlosky, J., Rawson, K. A., Marsh, E. J., Nathan, M. J., & Willingham, D. T. (2013). Improving students' learning with effective learning techniques. *Psychological Science in the Public Interest, 14*(1), 4–58.
- Ericsson, K. A., Krampe, R. T., & Tesch-Römer, C. (1993). The role of deliberate practice in the acquisition of expert performance. *Psychological Review, 100*(3), 363–406.
- Fiorella, L., & Mayer, R. E. (2013). The relative benefits of learning by teaching and teaching expectancy. *Contemporary Educational Psychology, 38*(4), 281–288.
- Flavell, J. H. (1979). Metacognition and cognitive monitoring. *American Psychologist, 34*(10), 906–911.
- Hattie, J., & Timperley, H. (2007). The power of feedback. *Review of Educational Research, 77*(1), 81–112.
- Hmelo-Silver, C. E. (2004). Problem-based learning: What and how do students learn? *Educational Psychology Review, 16*(3), 235–266.
- Kalyuga, S., Ayres, P., Chandler, P., & Sweller, J. (2003). The expertise reversal effect. *Educational Psychologist, 38*(1), 23–31.
- Kirschner, P. A., Sweller, J., & Clark, R. E. (2006). Why minimal guidance during instruction does not work. *Educational Psychologist, 41*(2), 75–86.
- Kolb, D. A. (1984). *Experiential learning: Experience as the source of learning and development*. Prentice Hall.
- Krathwohl, D. R. (2002). A revision of Bloom's taxonomy: An overview. *Theory Into Practice, 41*(4), 212–218.
- Kulik, C.-L. C., Kulik, J. A., & Bangert-Drowns, R. L. (1990). Effectiveness of mastery learning programs: A meta-analysis. *Review of Educational Research, 60*(2), 265–299.
- Macnamara, B. N., Hambrick, D. Z., & Oswald, F. L. (2014). Deliberate practice and performance in music, games, sports, education, and professions: A meta-analysis. *Psychological Science, 25*(8), 1608–1618.
- Pashler, H., McDaniel, M., Rohrer, D., & Bjork, R. (2008). Learning styles: Concepts and evidence. *Psychological Science in the Public Interest, 9*(3), 105–119.
- Paul, R., & Elder, L. (2007). *The thinker's guide to the art of Socratic questioning*. Foundation for Critical Thinking.
- Roediger, H. L., & Karpicke, J. D. (2006). Test-enhanced learning: Taking memory tests improves long-term retention. *Psychological Science, 17*(3), 249–255.
- Rohrer, D., & Taylor, K. (2007). The shuffling of mathematics problems improves learning. *Instructional Science, 35*(6), 481–498.
- Sweller, J. (1988). Cognitive load during problem solving: Effects on learning. *Cognitive Science, 12*(2), 257–285.
- Wood, D., Bruner, J. S., & Ross, G. (1976). The role of tutoring in problem solving. *Journal of Child Psychology and Psychiatry, 17*(2), 89–100.
- Ye, J., Su, J., & Cao, Y. (2022). A stochastic shortest path algorithm for optimizing spaced repetition scheduling. In *Proceedings of the 28th ACM SIGKDD Conference on Knowledge Discovery and Data Mining* (pp. 4381–4390).
