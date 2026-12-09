# Projects: long, multi-step work the robot carries to a finished thing

Design proposal, 2026-12-09. Planning session, for Ryan's reaction. Nothing here is briefed or built.
Serves `docs/architecture/personality.md` section 6.1 (goals). No audit row changes: this is a proposal.

Asked by him (2026-12-09): "how are the robot's goals acted on right now?", "is the a place for long-tail
multi-step goals or 'projects'?", and "Yes" to a written proposal.

## 1. What exists (read from the code, 2026-12-09)

| Piece | Where | State |
|---|---|---|
| A goal row | `state.mind.goals`, `mind/goals.py:mint` | `id`, `title`, `kind` (project, practice, relational), `horizon` (near, ongoing, long), `motivation`, ONE `next_step`, `progress`, `progress_note`, `log` |
| Step pacing | 590, 621, decision 219 | one pressure over ALL goals, halving hourly: about 24 steps a day; the goal just stepped is passed over at the next mull |
| A step | the mull's goal step | one act the robot can take itself (search, read, recall, watch), then a question for him; a hands-on step is refused (482) |
| Project close | `goals.names_artefact` (324) | a `project` is done only when its `progress_note` NAMES a thing made (a file, a row, a thing said); judged on the note's wording |
| Enrichment goal | 370, decisions 143, 144 | choosing to make or research mints a goal "with a short plan"; the finished thing lingers in context with its satisfaction |
| Focus goal | `goals.pick_focus` | one goal rides the self block of a turn on its subject |
| Live load | 2026-12-09 | 53 goals on the agenda citing 131 grounds |

What is missing for a project:

| Gap | Consequence |
|---|---|
| No plan structure: one `next_step`, re-chosen from the note each time | a ten-step piece of work has no map of itself and no stage it is in |
| No work product: `goals.py` records "this stack has no workspace directory" | findings are filed under the subject, but nothing accumulates into a draft he could read |
| No sustained attention: one shared step an hour, the last-stepped goal skipped | with 53 goals a project moves about once in two days, never twice in a row |
| "Made something" is a test of wording | nothing checks the thing exists |

## 2. The unit: a project

A project is a goal of kind `project` that carries two things a goal does not.

| Field | What it is |
|---|---|
| `plan` | 3 to 7 ordered stages, each `{what, done_when, state}`; `done_when` is a checkable sentence ("three candidates compared on price, noise and bed size") |
| the work | a document that grows with each step: sources gathered, notes per stage, then the draft and the final piece |

- The plan is written by one Tier A call when the project is started, from the goal's motivation and what the
  robot already holds on the subject. A stage that needs hands is refused there, as a step is today (482).
- The plan is revisable. A step may return "replan" with its reason (a stage turned out wrong, a new stage is
  needed); the old plan is kept in the goal's log. No stage is silently dropped.
- The work lives on the subject's PAGE, as its own field apart from the card (the shape positions already use:
  `page.position`, 762). Each step writes one `page.work` row: the stage, what was added, its sources. Nothing
  is deleted; a revision supersedes. The page's card, digest, vectors and console view are reused unchanged.
- Everything else a goal has stays: his turns as grounds first, the refusal of a goal about its own workings,
  findings filed with sources, his answer written onto the goal (441, 444, 500).

## 3. Working on it

| Moment | What happens |
|---|---|
| A step | works the CURRENT stage: one act (search, read, recall, watch, or write a section), the result written to the work, then one judgement against the stage's `done_when`: done, not yet, or replan |
| A stage done | the next stage becomes current; the plan's progress is the count of stages done, not a number the model sets |
| A dead end | a step that found nothing rests the project by its own pressure, and keeps its dead searches (608, 611, 621) |
| A question for him | becomes one agenda item tied to the stage; the stage waits on his answer and burns no steps meanwhile |
| His voice turn | cancels the step in flight; it resumes after (decision 216) |

**Focus, by pressure and not by a count.** Today the goal just stepped is passed over. For the ONE focus
project that rule is inverted: a step that moved the work forward raises that project's own want, so the next
mull is likelier to take it again, and a step that yielded nothing lowers it. A productive run therefore becomes
several steps in a row and ends by itself when it stops yielding, when he speaks, or when another want (an ask
of his, a question he is waiting on) outweighs it. No "N steps a session", no timer.

**Cost.** A project step is one inner-life pass on Tier A, as a goal step is now (about 23 tok/s decode, 5 to
45 s a call). The shared step pressure of decision 219 still bounds the day; focus changes WHICH goal gets the
steps, not how many there are. Asks of his, positions and the mull keep their own wants.

## 4. Finishing

- A project closes when every stage is done AND the work holds a final piece: checked in code against the
  page's `work` rows (a non-empty final section written by a step of the last stage), not against a note's
  wording. `names_artefact` stays for practice and relational goals.
- The finished thing is told once through the agenda in the telling frame ("I finished the comparison of ...;
  want to hear it?"), and lingers in context with its satisfaction as decisions 143 and 144 have it.
- The work is readable on the console's page view (plan with stages ticked, the document under it), and
  `recall_memory(about=)` returns it, so a turn on the subject can draw on it.
- A project nobody is moving follows the existing ladder (paused at 14 untouched days and abandoned at 45; three times as long for an `ongoing` one);
  its work stays on the page either way.

## 5. What a project can be (no hands)

| Kind | Example | The finished thing |
|---|---|---|
| Research write-up | which printer upgrade is worth it; what changed in a game he is waiting on | a comparison with sources and a recommendation |
| A plan for him | a weekend trip, a purchase, a listening order for a label's reissues | a dated or ordered plan he can act on |
| Creative | a poem sequence, a short story, a shortlist of names with its reasons | the piece itself |
| Learning | teach itself a subject he cares about and be able to explain it | a summary in its own words, and a view it holds (5.3) |
| Watching over time | a release, a price, a team's season | a running log and a line when something changes |

## 6. Risks

| Risk | Answer |
|---|---|
| Sprawl (53 goals already) | starting a project costs want and one project holds the focus at a time; the rest wait as goals do |
| A plan as ritual | `done_when` is judged against what the step actually wrote; a stage cannot be ticked by a note |
| Burning Tier A on a stuck stage | momentum falls with each dry step; a stage waiting on him takes no steps |
| The work becoming a dump | each step writes one bounded section; the page's digest (871) bounds what rides a prompt |
| Projects about him or its own workings | the existing refusals of 6.1 apply at the start |
| A project he never asked for raised at a bad moment | told through the agenda and its gates like any other item (887, 898) |

## 7. Landings

| # | Landing | Proof |
|---|---|---|
| P1 | the plan and the work on the page; the console view; a step works the current stage | a seeded project advances stage by stage and its document reads as written; a hands-on stage is refused; a replan keeps the old plan |
| P2 | focus by pressure | a productive project takes consecutive steps and stops on a dry one; his turn cancels and it resumes; other wants still get passes |
| P3 | finishing: the code check, the telling, recall, satisfaction | a project with an unfinished stage cannot close; a finished one is told once and its text is in the turn when he says yes |
| P4 | starting one on his word ("take this on as a project") | his request mints a project grounded in his turn, with its plan told back in one line |

## 8. Questions for him

1. May it start projects by itself, or only ones he gives or approves?
2. One focus project at a time (proposed), or more?
3. Which kinds does he want most: research for his decisions, plans for him, creative pieces, its own learning?
4. A finished piece: told once and on the console (proposed), or also offered to be read aloud?
5. How much of its idle thinking may a focused project take before the mull, its opinions and his asks are
   crowded (proposed: no fixed share; its want competes with theirs)?

## 9. Answered by him (2026-12-09; decision 385)

| # | Question | His answer | Effect |
|---|---|---|---|
| 1 | May it start projects by itself? | "Yes, absolutely." | It starts its own; no approval step |
| 2 | One focus project at a time? | "Yes.", then changed (decision 386): "Not one at a time, but there should be a increasing friction the more projects it has so effectively it only ever carries 1-5" | No single focus and no cap. STARTING a project is harder the more it already carries: the want a new one must clear rises with each project held, steeply enough that it settles at one to five; a finished or abandoned project lowers it again. Among the projects it carries, the one whose last step moved its work keeps its momentum (section 3), so attention still runs in stretches |
| 3 | Which kinds? | "Self-fulfillment. Creative pieces, learning, researching something it's personally interested in." | A project grows from ITS interests, tastes and open questions first, not from his errands; section 5's "a plan for him" and "research for his decisions" are not what a self-started project is for (he may still hand it one, P4) |
| 4 | How is a finished piece shared? | "No rule, but finishing a project should be something it is excited or proud to share. Projects should be accomplishments that have taken time and effort." | No sharing rule. Finishing moves its mood (pride, excitement) in proportion to the effort the work took (stages worked, steps, days), and that feeling is what weights the telling; a project is sized at its start to be real work (a plan of several stages each with a checkable end), never a one-step errand |
| 5 | Compete with its other thinking, or a limit? | "Compete with other thinking I think, what's the trade?" | It competes. The trade, told to him: the day's thinking is fixed (about 24 steps, decision 219), so a run on the focus project is taken from the other goals, its reveries and the re-weighing of its views; his asks and his turns still come first; nothing is slower for him |

