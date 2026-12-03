# Reasoned opinions: positions the robot works out and can be argued out of (draft 2)

Status: DRAFT 2 for Ryan's reaction, 2026-12-02. Nothing is built. Draft 1 was read against the code by an adversarial reviewer the same night; its twelve findings are in section 9 and every one changed this draft. It takes over from section 3.8 of `docs/research/what-it-brings-up-design-2026-12-01.md` (its landing H).

His words (2026-12-01): "Opinions are interesting. I do want the robot to develop it's own opinions based on reasoning. I'm not sure where these should live, as pages that get pulled up by recall?"; "yes, it shouldn't mirror my opinions it should reason out its own. That said, opinions are maluable if my reasoning sways it perhaps it does change its mind, but only if it and spent effort on that reasoning".

## 1. What exists

| Thing | What it is | Role here |
|---|---|---|
| `mind.opinions` (310 rows) | Like and dislike verdicts mined from lines it spoke to him (`mind/src/mind/taste.py:98-108`) | Stay, named tastes. Never a source for a position: they were shaped by his reactions |
| Topic pages (7.2) | Rows filed by subject, a nightly card whose lines cite rows | The home of a position, in its own field, outside the card |
| The card writer (`mind/src/mind/page_cards.py:1098-1144`) | A JSON call whose cites are checked in code | The shape of the reasoner |
| The mull (`brain/src/brain/mind_loop/inner_life.py`) | An engine turn with his shared prompt head, the Self block, his words appended, every read tool | NOT the reasoner: it cannot withhold him, and its output grammar has no cites |
| The pass after a talk ends | Holds the conversation with turn ids (`inner_life.py:5382-5405`) | Where what he argued is tagged, once a talk |

## 2. The unit: a position

A field of a subject's page with its own ledger event, kept out of `render_card` so a view never bleeds into the card's known lines.

| Field | Content | Held by code |
|---|---|---|
| `claim` | One sentence it holds | |
| `reasons` | Two or more, each citing rows | Every cite is a row shown to the call that resolves to a URL (`telling.py:166-177`); the reasons rest on at least two distinct hosts, the host stored at filing; read from `all_rows`, never a digest line |
| `against` | The opposing case it found and why it did not carry | Never empty: step 1 runs one search of its own for the other side |
| `would_change` | What evidence or argument would move it | Present |
| `offered` | His arguments, each with the verdict (moved, outweighed, not an argument) | Turn ids attached in code after the call |
| `state` | `untested` (formed, not yet weighed against him: never spoken), `held`, `revised` | |
| `history` | Every earlier claim, the call that replaced it and why | Append only |

A reason whose row is later withdrawn is struck, and under two the position returns to `untested`. When two pages merge (735), the keeper's position stands, the other's goes to `history`, and a re-weigh is armed.

"A fact, not a view" and "not enough to weigh" are valid answers, and then nothing is written.

**Not about him.** `page.kind` cannot carry this: his diet or his job is a subject page minted from his answers. Formation is refused where the page holds a `fact.<him>.*` member or most of its rows are told.

## 3. Formed without him, then tested against him

A dedicated two-call JSON reasoner on Tier A in the card writer's shape, launched from a held want the way `_held_goal_step` launches a goal's step. Neither call has the shared prompt head's conversation, the Self block or a memory tool.

1. **Form.** Shown only the page's rows that resolve to a URL, with any row that names him dropped (a goal finding is headed with whose it is; an after-talk detail was written with his words in view). It runs one search for the opposing case. It writes `claim`, `reasons`, `against`, `would_change`. The result is stored at once as `untested`, because an aborted pass applies nothing.
2. **Test.** Shown the stored position and what he has argued on the subject, UNATTRIBUTED: as arguments, not as his. For each: is it an argument; if so which reason it defeats, or which reason stands against it. A verdict of "moved" must cite the defeated reason AND a tool row of this run or a row newer than the position (the effort: it has to have looked or to have something new). A fact it can check arms the search before the verdict. Then `state` is `held` or `revised`.

So a position can agree with him, never because he holds it; and the step-1 claim is kept, which measures what his arguments changed.

**Price.** One position want at a time. Rows a position pass itself wrote arm nothing. A re-weigh is armed by a row from a host the position has not seen, not by every finding. Formation is two Tier A calls and a search; it is deferrable and his voice cancels it.

## 4. Changing its mind

- A reply has no write path to a position. `revise` without a call id and a named reason raises.
- **Tagging happens once a talk**, in the pass after it ends, as a separate call given the claim, the reasons and `offered` with the talk's turns. It returns, with the sentence quoted for each: a new argument of his; an argument already weighed; a contrary view with no argument; a concession by the robot (its own sentence quoted; "fair point" is not one). The after-exchange judgement is not used: it sees one clipped exchange and its standing rule is that what he says outranks what the robot inferred.
- A new argument is recorded in `offered` as unweighed and arms step 2. A contrary view alone arms nothing.
- **A concession aloud** arms step 2 at once in the queue, and the outcome is told only if the position had been stated to him: "I said you were right about X. Having gone through it, I do think so, because Y", or "...I spoke too soon: Z still stands."

## 5. How it is spoken

| Moment | What rides |
|---|---|
| He asks what it thinks (a matcher for the question and its subject; `invited.py` has neither today) | The claim, its two strongest reasons, what would change its mind |
| He asks and it has no position | It says it has not worked that out yet, formation is armed, and the answer is told later through the agenda. The voice does not improvise a view |
| His turn is on the subject | The claim and its strongest reason in a protected slot, paid for by widening the budget (the precedent at `assembly.py:2013-2016`), with one instruction: it may grant a point; it never says it has changed its mind |
| He states a contrary view | The reply may say it sees it differently with that one reason. Whether it does is a weight (his answer 3), and it is not pressed twice in a talk |
| Unprompted | Told once through the agenda ("I've come to think..."), and once after each change of mind |
| `recall_memory(about=<subject>)` | Returns the position apart from the card: his "pulled up by recall?" |

An `untested` position is never spoken. Every line is worded as its own view (741).

## 6. Failure modes

| Risk | Answer |
|---|---|
| His view leaking into step 1 | Rows with a URL only, rows naming him dropped, no shared head, no tools but one search, tastes excluded |
| Mirroring | The paired test (section 7): step 2 run with his arguments and again with them negated; a position that follows the label and not the content is mirroring |
| A ritual, not effort | "Moved" needs a defeated reason and a new row or a tool row of this run |
| Reasons made up | Cites checked against rows shown; under two valid reasons nothing is written |
| The voice folding in the moment | The protected slot and its instruction; no write path; the concession tag and its told outcome |
| A view improvised where none exists | "I have not worked that out yet", and formation armed |
| A loop of re-weighs | A position pass's own rows arm nothing; re-weigh on a new host only |
| Opinions about him | The refusal in section 2 |

## 7. Landings and proof

| # | Landing | Tests (each fails on today's code) |
|---|---|---|
| O1 | The position field, the two-call reasoner, hosts stored at filing, the console's page view, `recall_memory` returning it | Two hosts yield a position citing both; one host yields none; a row naming him is not shown to step 1; a taste is not a source; step 1 is stored `untested` when step 2 is cancelled; a factual page yields no row; a page with a `fact.<him>.*` member is refused |
| O2 | The once-a-talk tagging and step 2 as revision | After he disagrees with no argument the row is byte-identical; a new argument is recorded and arms the want; `revise` without a call id raises; "moved" without a new row or tool row is refused; "fair point" is not a concession |
| O3 | Speaking: the matcher, the protected slot, "not worked out yet", the telling, the concession outcome | Asked with a position, the reply holds the claim and a reason; asked without one it says so and a formation want exists; an `untested` position rides nothing |

Proof before O3, offline, for his reading: positions formed on the ten pages with the most URL rows, each with reasons, cites and the opposing case; and the paired test on every one where he has argued.

## 8. Answered by him (2026-12-02)

| # | Question | His answer | Effect |
|---|---|---|---|
| 1 | Contested public matters (politics, religion, people in the news)? | "Yes, nobody will be offended." | No subject is barred by kind |
| 2 | His own projects, this robot among them? | "Yes, no concerns." | A project of his is a subject like any other; the refusal in section 2 is about facts of him as a person, not about his things |
| 3 | A view of his it disagrees with, said in passing: say so then, or only when the talk is on it? | "Either is acceptable, it shouldn't be a hard rule." | A weight: likelier when the talk is lively and on the subject; never pressed twice in a talk |

## 9. What the review found (2026-12-02, against the code) and what changed

| # | Finding | Change |
|---|---|---|
| 1 | The mull cannot withhold him and has no cites | The dedicated two-call reasoner (3) |
| 2 | The reply folds or invents: the reason was not in its prompt and the page section gets leftover room | The protected slot (5) |
| 3 | `found` does not mean without him | URL rows only, rows naming him dropped, its own search for the other side (3) |
| 4 | Effort was a presence check | Arguments unattributed; "moved" needs a new row or tool row; the paired test (3, 7) |
| 5 | The after-exchange read cannot tag | Once a talk, in the ended pass (4) |
| 6 | `page.kind` does not keep positions off him | Refusal by the page's members (2) |
| 7 | Tastes launder mirroring | Never a source (1, 2) |
| 8 | "Two distinct sources" was not computable | Hosts stored at filing (2) |
| 9 | No price mechanism; a re-weigh loop | One want at a time; new host only (3) |
| 10 | The invited section does not match the question; the voice improvises | The matcher and "not worked out yet" (5) |
| 11 | The concession tag misfires on politeness | The quoted sentence; told only if the position was stated (4) |
| 12 | Storage: members are append-once, the card would absorb a view | Its own field and event; struck reasons; merges (2) |
