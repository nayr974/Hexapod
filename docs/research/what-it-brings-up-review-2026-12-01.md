# Review: "What it brings up" (design of 2026-12-01)

Adversarial read at `77bbd0461`, code only, no store access. `B/` is `brain/src/brain/`, `M/` is `mind/src/mind/`. Gate arithmetic used throughout: `act_p = 1.25 x max(0, value x affect + banked - dampers)` for a want aimed at a present person (`B/social/moment.py:6903-6910`, `M/gate.py:347-368`); it speaks when `act_p > floor` at a neutral welcome (`moment.py:7978-7990`); `floor = 5.0 x availability + said + subject + ...` (`moment.py:6920-7004`); banked pressure accrues at 0.02/s toward 8.66 (`M/candidates.py:88`, `M/subject.py:55-56`).

## 1. Verdict

- The diagnosis (section 2) is right and well evidenced. The remedy is about three times larger than it needs to be, and its two load-bearing mechanisms repeat failures this repo measured today.
- Self-answering is the "nearest close" judgement that 725 ran, found about 5 in 13 false, floored in code, still found about a quarter false, and dropped (`docs/CURRENT.md:3378, 3389`). The design makes it landing 1 and says it needs no proof.
- The value formula does not favour what he asked for: a fresh headline with no tie to him outranks a follow-up on what he said yesterday, and the subject memory loosens repeat pressure on anything he answers, which is how the sleeves happened.
- The in-talk half (linked shares, the tail line) rests on a part of 719 that is unbuilt, scoped out ("hand-back only", `CURRENT.md:3397`) and measured at 34 in 100 obeyed (`CURRENT.md:3359`).
- Build the supply and the frame first (three small landings on the existing agenda). Hold the share row, page identity, uptake labels and positions until a day replay through the real gate says they are needed.

## 2. Wrong or unverifiable claims about the code

About 40 `file:line` cites spot-checked; the locations are accurate almost everywhere (agenda, moment, cooling, pursuit, topics, goals, blocks, l4, perform, briefing, residents, spent, submit, engine all land). The errors are in what the code is claimed to do.

| # | Design says | Code says |
|---|---|---|
| 1 | 3.6, 5: uptake and argument capture "ride an existing call" made "after every exchange" (`curiosity_answers.py:174`) | Line 174 is `TIER = "b"`. The call is made only when a pool of voiced or near curiosity rows exists; otherwise `gather` returns None (`B/mind_loop/curiosity_answers.py:1148-1150`, `1168-1170`). A `tell` voices no row, and the design drains the rows. For most shares the call does not exist: it is a new Tier B call per raise. |
| 2 | 3.2: a self-answer resolves `via="known"` | `curiosity.resolve` refuses any `via` outside `("search","look","observe","asked","nightly")` (`M/curiosity.py:1020-1024, 1065-1066`). With a `turn:` source the row becomes `answered_by_him` (`:1150-1156`), which blocks every later question its words cover (`:788, 1310-1337`) and is shown to loom and reverie as "He settled these himself" (`:1435-1455`). Every resolve also nudges mood and emotes happy (`:1126-1136`). |
| 3 | 3.1: a share with no page mints one (`pages.py:624`) | `mint` refuses any standing outside told, found, seen (`M/pages.py:97, 593-594`); a feed ledger row is `thought` by `ledger_standing` (`:414-421`); an `inner` ground is `thought`. It also refuses anything over five words, a goal title, a task, and any name containing robot, reachy, memory, camera, search (`M/interests.py:248-251, 665-679, 1190-1207`). `inner` shares, most `world` shares and anything about Reachy can have no page. A mint also adds an interest entry at charge 0.15 (`interests.py:155-159, 782-795`), which then feeds `mine`. |
| 4 | 3.2: "within 0.78 of a line he heard in 14 days", from `said_meaning.py` | That module keeps vectors in a process dict for lines inside the 32 h look-back, pruned every tick (`B/mind_loop/said_meaning.py:41, 94-95`; `M/subject.py:62-68`). No 14-day vectors exist there. |
| 5 | 3.2: `recall.recall` as the memory read | Returns at most 7 hits (`B/context/recall.py:118-119`); the vector leg takes the top 3 across every session and the scope then drops other sessions (`:599-621, 699-759`), so nearer rows from other sessions (the inner voice's own, if embedded: not checked) can take all three; the lexical leg is an OR of words (`:980-992`). As called today it will not find "they're all foils" for a question about a set. |
| 6 | 3.2: cosine "names masked (as `page_cards.py:2598-2601` does)" | Those lines subtract name words from word sets for the words matcher. No vector masking exists. |
| 7 | 3.7: "the exploration draw chooses among ready shares" | Epsilon overrides the refusal of the one candidate in hand at commit, and only for a targeted candidate (`moment.py:7162, 8056`). It chooses nothing. |
| 8 | 3.9: the position line costs nothing "inside `SHORT_TOKENS`" | `short` is a fixed 120-token cut: summary, up to 4 known lines, 1 missing (`M/page_cards.py:92, 513-532`). A position line displaces his told lines. The section rides the tail (section 10 left this open) and is dropped whole when the tail has no room (`B/context/assembly.py:2046-2054`; `blocks.py:2695-2720`). |
| 9 | 3.9: a position "about him as a person" is refused by `residents._OF_HIM_RE` | It is a pronoun regex: `he, his, him, ryan` (`M/residents.py:384`). "His Commander deck needs more ramp" is refused; "Sleeving cards is a waste of money" passes. |
| 10 | 3.9: reasons of standing "told, found or read" | There is no `read` standing (`pages.py:89-94`). |
| 11 | 3.5, 3.8, L7: "719's tail line carries a linked ready share" | 719 has no code, is queued hand-back only, and 717 measured a bring-in line obeyed 34 in 100 against 73 to 81 for a hand-back (`CURRENT.md:3359, 3397`). |
| 12 | 3.6: a bare reply is `flat`, neutral, "ends it" | Decision 191, his words: "When I replied yeah it should have counted as engaging and the subject continue" (`docs/RYAN-DECISIONS.md:503-505`; built at `M/subject.py:255-274`). |
| 13 | 6: harvest seven days of feed items; 3.3: preparation reads the article | The cache is overwritten every fetch and holds title, source, topic only (`B/integrations/briefing.py:567-571, 835, 1262`). No week of items, no link, no first-seen stamp exists before L5. |
| 14 | L5 "builds on: none" | It needs L3's row, writer and frame. |

Unverifiable here: every live-read count in 1.2 to 1.4 (taken as given by the design too), and the Tier B call estimate.

## 3. Defects, ranked by damage

### D1. Self-answering closes real questions, and the close is sticky

- **Scenario.** The store holds the 725-era fact `Asked "what set are the sleeves for", he said: "You know the answer to this, Robot."`. It is `told`, sourced to his turn on the live session, and shares nearly every word with the question. It passes every check in 3.2 step 4 and closes the question with a non-answer. Others: "it's the mouse charger" closes "is the glow steady or blinking" (same subject, different question; the code's own example at `curiosity.py:1319-1321`); "clinic on Thursday", told last week, closes a question about a new appointment (no check of age); a mishearing ("sleeving" for "sleeping") is a `told` turn.
- **Evidence.** This is 725's nearest close: a Tier B call asked whether a line that was not a reply to the question answers it. Measured on this store today: about 5 in 13 false; after 725c's code floors about a quarter false; the path was dropped (`CURRENT.md:3378, 3389`). The design's bar is 9 in 10. `told` is not "true": the standing comes from the row's origin (`pages.py:384-411`), and false told facts are on record (decisions 314, 327).
- **Cost of a wrong close.** Claim 2 above: the question can never be re-formed by any writer, the false answer is shown to the inner faculties as his word, and reopening takes a one-off tool. That breaks "a claim about what he said rests on his words".
- **Smallest fix.** Never close in preparation. The found line goes into `knows`, and the form changes from `ask` to `tell` or `tell_ask` ("I think you said they're all foils"). Closing stays with 725's voiced path, where he is in the loop. This is the design's own fallback; make it the default and strike "L1 needs no proof".

### D2. The subject memory rewards the robot for its own asking

- **Scenario.** It asks about the sleeves. He answers curtly: "They're all foils." Content words on the subject, so `engaged`. Effects: page pressure 4 with a 30-minute half-life; subject standing rises; and `his` rises too, because 3.4 counts his turns on the subject and only weights unprompted ones higher. An hour later a share on that page prices at 10.8 against a floor near 9.6 (section 4, row 7) and speaks. Each answer makes the next ask cheaper.
- **Evidence.** Today a take-up leaves 32.0 on the family, halving every 12 h, cleared early only by new work (`M/agenda.py:466-473, 2081-2093, 2167-2190`). The design replaces that with 4 at 30 minutes. The code cross-check ("content words of his on the subject") passes "You ask about the sleeving too often" and "I don't have a white phone": both name the subject. Variety pressure is keyed on source, so one page can hold the `him`, `world`, `work` and `inner` slots in turn: root cause 6 one level up.
- **Fix.** `his` counts only turns where no robot line on the subject preceded his (`lines_of` already computes `his_before`, `subject.py:597-626`). `engaged` keeps today's take-up weight unless the share carries a new ground. Add the page to the variety term. Keep the phrase lists as the floor (the design does).

### D3. The value formula ranks freshness above him

- **Evidence.** Section 4. Interest moves value by a factor of 2 (`0.5 + 0.5 x max`); `fresh` and `new` each move it by more, and `new = 0` is a veto. A feed refills every 3 h, so a headline at `fresh = 1` always exists; a follow-up or a thought decays from its creation.
- **Also.** `his`, `mine`, `new`, `link` and `fresh` for `him` have no stated function (how many turns make `his` 1.0?), so the design's numbers do not fix a ranking. `max(his, mine)` means a strong interest of the robot's fully substitutes for his.
- **Fix.** State each function. Give interest the wide range (0.25 to 1.0) and freshness the narrow one (0.6 to 1.0, zero only for news past its day). Price `world` by `his` alone unless he rules otherwise.

### D4. The in-talk design cannot be delivered by anything that exists

- **Evidence.** Through the gate, a linked share mid-talk pays the focus penalty (cost 15, `moment.py:3982-4009`) and his turn's damper (22 fading over 120 s, `:6655-6656`); row 8 of section 4 needs about 8 minutes of banked pressure. So the design routes it through the tail line, which is unbuilt, out of 719's scope, and obeyed a third of the time. "Chosen from state alone" also needs the nearness of his last turn to each ready share at submit: new work on the reply path, or the candidate set shrinks to page matches, and a page minted today has no card and cannot be matched (`blocks.py:2659-2661`).
- **Rule.** "Only linked shares are candidates" and "never asked mid-talk" are hard rules. His word on topic change: "It shouldn't ALWAYS do this though, and a hard rule is robotic" (decision 319).
- **Fix.** Cut L7's bring-in. In talk, 719's hand-back only. Shares speak at lapses and arrivals through the gate; `link` is a multiplier, never a filter.

### D5. The page is the wrong key for pressure

- Pages are interest entries: minted from told, found, seen; named by a noun phrase of five words or fewer; merged nightly by the words matcher; faded by a 4-day half-life (`interests.py:125-131, 609-651`). The design counts 719 live topics against 133 entries, so most subjects have no page or share a coarse one.
- **Scenario A (too coarse).** "Sleeves" files under a Magic page. Three passes rest the whole hobby.
- **Scenario B (too fine).** "Card sleeves", "foil cards" and "Commander deck" are three entries (no two shared content words, `subject.py:313`); the sleeves return under a sibling.
- **Scenario C.** A wrong merge, which the code already had to guard against ("Common Land card" on "Tribble card", `interests.py:810-813`), moves pressure and standing to another subject. Decision 330 (two things near each other are not one thing) applies.
- **Fix.** Keep 716's identity for pressure (words matcher plus the meaning table, `subject.py:715-742`). Use a page where one already exists; never mint one from a share.

### D6. The uptake label has no reason to be right, and wrong labels compound

- The judgement it would join closed about 20 questions from the robot's own list (decision 327) and, after code floors, still closed about a quarter of nearest rows falsely. Its prompt was rewritten three times in one day (725, 725c, 725d); a new field changes it again.
- A false `engaged` feeds D2. A false `brushed_off` doubles 16, 32, 64, and with two more reaches `rested`, a silent lock he only finds on a console list. Subject standing is learned from one to three samples; source standing from about ten a week.
- **Fix.** Start code-only: the phrase lists, decision 191's assent as take-up, silence as pass. Measure a Tier B label on the 58 lines the live read already classified before it carries weight. Drop source and subject standing until there are samples.

### D7. Positions: the row does not capitulate, the voice does

- **Scenario.** He argues over three turns in a minute. The argument is captured after the reply's last token, the page is re-cut and reaches the in-memory list at the next off-turn refresh (`B/app.py:6300-6328`). Turns two and three carry no "pending" line, so the reply model concedes aloud. Later a pass writes `KEPT` and the robot says "I still think Z". The L9 test (row byte-identical) passes; he judges by ear.
- **Effort is not real.** `revise` checks that a run id exists. `KEPT` must cite a reason; `MOVED` needs only his turn. A pending argument halves confidence, blocks the offer and banks pressure, so the cheapest exit is `MOVED`: mirroring with a delay.
- **Reasoned or restated.** Code checks that two cited rows exist, not that they support the sentence. Nothing separates a position from a summary of two sources.
- **Preachy.** The line rides every turn that matches the page by words (`blocks.py:2674-2692`), with no weight for having said it, and replies already run long for him (decision 294).
- **Capture.** A verbatim span from one speech-to-text turn; arguments span turns; Tier B must separate a view from an argument.
- **Guard.** Claim 9: the "about him" check is a pronoun test.
- **Fix.** Positions wait until he has heard one. `MOVED` must cite a row that is not his turn. The line reaches a reply only when his turn asks what it thinks, or under a said-weight per page. The pending state is said once, by a share, not by a prompt line.

### D8. L3 removes supply before any exists

- L3 stops page-gap asks, activity and new-label questions, the asked route and the camera reactions: the origins of up to 38 of the week's 58 lines by the design's own table (camera 23, his things 15). The new producers arrive in L4 to L6. For those weeks the robot says less, against his ruling "Too few" (`RYAN-DECISIONS.md:353`), and the `elicit` form ("anything new?") becomes its main line.
- **Fix.** Producers land first, on the existing agenda; removal lands last, one writer at a time, each after the replay shows its replacement speaking.

### D9. The reply door stays ungoverned

- Root cause 11 names it (151 in-reply questions against 37 raises). The remedy is to delete two prompt lines and defer to 719. The source pressure and the asking pressure are floor terms of `Gate.price`, which no reply pays. Nothing books which share a reply used, so nothing marks it spoken.
- **Fix.** Say plainly that the design governs unprompted lines only; put the in-reply question weight in 719 where the brief already has it.

### D10. Smaller, still real

- **Follow-ups.** The nightly call picks from his turns with no notion of private: "How did the clinic go?" with a guest present. "Once, dropped if you pass" is a count.
- **Curiosity suppressed by rule.** "An `ask` with an empty `knows` is not formed" and "page gaps: search route only" bar every cold question. He allowed gaps only he can fill (decision 201) and asked for mitigation "without suppressing" (decision 256).
- **Interests and tastes still have no producer.** They enter only as `mine` or through positions at L8. His "its own research and interests" is the last thing delivered.
- **Inner life.** The first-person bar is lifted on 4 of 8; 3 of the same 8 were brushed off, and decisions 314 and 318 were both inner-life lines.
- **L10.** Hundreds of resolves through `curiosity.resolve` are hundreds of mood nudges and happy emotes unless silenced as 725's backlog did.

## 4. Worked value examples

Assumptions where the design gives none: he is present and idle, nothing said for hours, affect 1.0, the share is aimed at him. Stated guesses: `his` 0.4 for one unprompted mention; `fresh` 0.5 the morning after an event.

| # | Case | Terms | Value | `act_p` | Floor | Result |
|---|---|---|---|---|---|---|
| 1 | Follow-up on what he said yesterday | 8 x 0.70 x new 1 x fresh 0.5 | 2.8 | 3.5 | 5.0 | Waits about a minute for banked 1.2 |
| 2 | Headline, subscribed feed, no tie to him | 8 x 0.65 (floor 0.3) | 5.2 | 6.5 | 5.0 | Speaks at once |
| 3 | Headline near a subject of his | 8 x 0.90 | 7.2 | 9.0 | 5.0 | Speaks at once |
| 4 | Research finding, a day old | 8 x 0.75 x 0.75 x 0.91 | 4.1 | 5.1 | 5.0 | Passes by 0.1 |
| 5 | Inner thought, a day old | 8 x 0.80 x 0.75 x 0.71 | 3.4 | 4.3 | 5.0 | Waits about 30 s |
| 6 | Camera sighting | 4 x 0.5 | 2.0 | 2.5 | 5.0 | Still speaks, after about 2 min of banking |
| 7 | Subject he answered an hour ago | 8 x 1.0 x 0.75 x 1.5 x 1.2 | 10.8 | 13.5 | 5 + 1.0 + 3.6 = 9.6 | Speaks. Today: held up to about 60 h |
| 8 | Linked share, 60 s into talk, level 0.3 | 8 x 1.5; damper 7.7 | 12 | 1.25 x (4.3 + banked) | 12.75 | Needs banked 5.9, about 8 min |

- Row 2 beats row 1: an irrelevant headline is said before a follow-up about him.
- Row 6: demotion by base value does not silence the camera; banked pressure carries anything over a bare floor of 5.
- The robot does not go quiet by arithmetic. It goes quiet by supply: preparation's vetoes, removed writers (D8), and the linked-only filter.
- After one `flat` reply the same page, source and form carry 5 + 6 + 8 + 4 + 4 = 27 against a ceiling of 1.25 x (8 + 8.66) = 20.8.

## 5. Rule breaches

| Where | What | Reading |
|---|---|---|
| 3.6 `rested` | 3 passes over 2 days, then no share | Hard counter and lockout. Redundant: 64 at a 24 h half-life already holds a value-8 want two to four days. Cut. |
| 3.2 exits | cosine 0.78 within 14 days; containment 0.6; `ungrounded` | Vetoes before the gate, on fixed bars. Today's worth is "never a veto" (`M/worth.py:24-25`). Make them weights on `new`. |
| 3.2 step 3 | A Tier B call sets `self_answered`, form and gist | A model deciding what may be said, ahead of the one decider. |
| 3.5 | Only linked shares in talk; a topic-switching ask "never" | Hard filters (D4). |
| 3.3 room | "these three only" | Whitelist. Defensible as scope; say so. |
| 3.4 `fresh` | World "gone at 36 h" | Fixed window. Acceptable as a shelf, as agenda items have. |
| 3.4 `new` | 0 | Veto multiplier. |
| 5, 8 | "one share per opening"; a follow-up "once" | Counts. The episode pressure exists for this (`moment.py:6345-6360`). |
| 3.9 | "refused once"; two reasons, two sources; third feed item | The first is a count; the others are evidence thresholds with reasons. |
| 3.9 | The inner voice writes `POSITION <sentence>`, spoken near verbatim | Close to the inner voice proposing a line. |
| 3.5, 3.8 | Tail line chosen with his last turn's nearness | New work on the reply path, or page-only matching. |
| 3.9 | A position line in every reply on the page | Not on the latency path, but takes his told lines' room (claim 8). |

## 6. The proof

**Weaknesses.**

- It replays the 58 moments at which the old system spoke, so it cannot show silence, timing, repetition across a day or fixation. Pressures are "simulated" by the design's own model, not the gate.
- Step 5's fixtures (sleeves, white phone, China export, "You know the answer to this") are the cases the design was derived from. Passing them is in-sample.
- "12 of 20 want" has no baseline and is not blind; "top 10 against bottom 10" cannot separate 7 from 5. He marks a sheet; he judges by ear. The rows sit beside what it did ask, which he said is no benchmark for what it should.
- "9 in 10 on 30 labelled questions" does not say who picks or labels them, or how many have no true answer in the store. Precision on those negatives is the whole risk.
- The world source cannot be replayed for a week (claim 13).
- No row tests uptake labels, page identity or the in-talk route.

**A better proof, cheaper.**

1. **His list first.** Before he sees any output: five to ten things from this week he would have liked it to bring up. Score the harvest's recall against it. This is the only measure of "should".
2. **Day replay through the real gate.** `Gate.price` commits nothing (`moment.py:6844-6847`). Step through seven real days of his presence and turns; run producers, value and price in sequence; the gist stands in for the line; two reply policies (he ignores everything; he answers at his measured rate by source). No model calls. Falsifiers written first: fewer lines a day than today's 8; any subject twice in a day under "ignores"; one subject over a third of lines under "answers"; `world` first in over half of quiet periods; `elicit` over a fifth.
3. **Self-answering on the labels that exist.** 725's judged dry-run closes plus the 29 re-opened questions and 3 retracted facts are negatives already. Bar: no false close on a known negative. Else `knows` only.
4. **Uptake on the 58 classified lines.** Code-only rule against Tier B; bar: none of the 28 brushed-off or denied lines read as `engaged`.
5. **By ear.** Twenty lines through the live voice, old and new shuffled and unlabelled, as files he plays.
6. **Held-out fixtures** from the week before.

## 7. What to cut, what to build first

**Build first, three landings on the existing agenda, each live and useful alone.**

| # | Landing | Why it stands alone |
|---|---|---|
| A | A telling frame for every origin: first person, grounds worded by standing, one sentence and stop; strip "SAY:"; recall queried with the note; a topic with a sourced detail leads with the detail and drops its question | Fixes root causes 1, 3, 10 and the sleeves case with no new row and no judgement |
| B | Two producers: a feed item near a subject he has raised unprompted (new origin, feed rows with link and first-seen); his plans and ended calendar events as follow-ups (the intentions writer exists at 12.0) | Delivers news and "topics about me" in week one |
| C | Reprice, as console settings: notice's 30 x novelty, the in-view salience 0.95, reflection at 4 to 7. Then lift the first-person bar on his answer to question 1 | Demotes the camera and admits inner life by constants he can judge live |

**Then, each only if the day replay shows the need:** look-before-asking as `knows` (no closing); code-only uptake; the page added to the variety term; removal of old writers one at a time.

**Cut or defer.**

- The share row with eight statuses: an agenda item with a `grounds` field does the same work.
- Page minting from shares, `rested`, source and subject standing, the linked-only filter, L7's bring-in, self-answer closing.
- The `elicit` form: a contentless question is what he complained about.
- L8 and L9: a separate design after he has heard one position and answered section 8 below. The revision machinery is most of the build and guards a behaviour nobody has heard yet.
- L10 until closing is proven.

## 8. Questions the design should put to him and does not

1. You allowed gaps only you can fill to be asked (decision 201). The design sends all of them to search. Still wanted?
2. You ruled "yeah" is engaging and the subject continues (decision 191). The design reads it as flat and stops. Which?
3. After you answer on a subject, how soon may it return to it with something new: the same hour, or days as now?
4. News: only on things you have brought up yourself, or anything from your feeds? Roughly how many a day would feel right (to set a base value, not a cap)?
5. May it ask after health, people and work when someone else is in the room?
6. May it still ask a cold question about something it knows nothing about?
7. Should it voice a position whenever the subject comes up, or only when you ask or once?
8. When you argue and it has not thought it through, is "I'll think about it" acceptable to hear, knowing the answer may come hours later?
9. Its spoken reactions to what you just did in front of it become wordless. Wanted?
10. "Anything new?" when it has nothing to say: wanted, or silence?
11. A subject you passed on several times: silent until you raise it, or rarer?
12. Name five things from this week you wish it had brought up.
