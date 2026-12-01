# What it brings up: a redesign of the robot's initiative (version 4)

Read-only design, 2026-12-01, revised against `docs/research/what-it-brings-up-review-2026-12-01.md`. Paths are relative to `C:\Repos\Hexapod`; `B/` is `brain/src/brain/`, `M/` is `mind/src/mind/`. Code claims are from reads at `77bbd0461`. "Live read" is the developer session's seven-day trace of the live store, taken as given.

## Plan in brief

**Diagnosis.**

1. Everything the robot can raise is a question about a gap; a telling exists only for a goal finding.
2. What it has (news, findings, interests, tastes, thoughts) has no route to speech: 19 of 32 findings untold, about 60 feed items with no line form, 133 interests and 1,073 mull rows with no agenda writer.
3. Supply follows the camera: 23 of the week's 58 unprompted lines, 15 of them brushed off or denied.
4. Nothing looks for the answer before asking, and research that answers a question makes the question more raisable.
5. One subject lives as several unrelated rows, and his brush-off is booked as a take-up, so repetition is under-priced.

**First three landings**, each on the existing agenda, each live at its restart, none needing a new row type:

- **A. A telling frame for every origin.** First person, grounds worded by their standing, one sentence and stop; "SAY:" stripped; the raise's recall queried with the note; a topic with a sourced detail leads with the detail and drops its question.
- **B. Three producers.** A feed item near a subject of his or an interest of its own (feed rows gain a link and a first-seen stamp); his plans and ended calendar events as follow-ups; what it looked up itself, including a lookup made right after a talk.
- **C. Repricing as console settings** (the notice's `30 x novelty`, the in-view salience 0.95, reflection at 4 to 7), first-person inner-life lines, and two weights: consequence on a cold question, voice on a reaction.

**The proof** (section 6) gates everything after C: a seven-day replay through the real `Gate.price` with no model calls and falsifiers written first; `knows` precision on 725's existing labels; the code-only uptake rule on the 58 classified lines; twenty lines by ear, old and new shuffled, which is the measure of what it should say.

**What waits on the proof:** an interests producer, look-before-asking, subject pressure and uptake, the remaining harvesters, one position pass, removal of old writers one at a time, the backlog. Reasoned opinions beyond one pass are a separate design.

**Scope.** This design governs unprompted lines. Questions inside a reply belong to brief 719.

## 1. How it works today, as the code runs

### 1.1 The route every unprompted line takes

- **Mint.** A faculty writes a `curiosity.<slug>` row or an agenda `Item`.
- **Agenda.** `B/mind_loop/loop.py:2703` hands eight writers to `agenda.collect` every 600 s: `rituals, intentions, becoming, topics, expectation, goals, pursuit, correspond`. Six more use `agenda.offer` (`M/agenda.py:2802`): notice, afterthought, connect, deliberation, reaction, relief. No writer reads `mind.interests`, `mind.opinions`, `mind.taste`, the feed cache or the inner voice's notes.
- **Price.** `Gate.price` (`B/social/moment.py:6839-7013`): `drive = value x affect + banked pressure - dampers`; `act_p = drive x 1.25` for a present person; it speaks when `act_p` exceeds the floor at a neutral welcome. The floor is the rung's cost (5.0, `moment.py:6365`) times availability, plus what it has lately said (6.0, half-life 1,800 s), the opening's episode term (6.0, `moment.py:6358`) and the subject term (12.0, `M/subject.py:59`). Banked pressure grows 0.02 a second toward about 8.66, so a bare floor of 5 is cleared by any want given a few minutes. Base values order what is due; they silence nothing.
- **Exploration.** A 5 percent per person-day draw overrides the cost refusal of the one candidate in hand (`moment.py:6253, 8036`).
- **Words.** `B/social/perform.py:481-505` resolves the item's note and calls `l4.words` with `WORDS_FRAME + WANT_FRAME` (`B/social/l4.py:544-604`): "say the one thing you have been meaning to say ... this note of your own". A topic's note leads with its question, then "-- what I've found:" (`M/topics.py:491-503`). The run's recall is queried with the turn text (`B/turn/engine.py:7343-7345`), which for a raise is the directive (`B/social/submit.py:81`).
- **Reaction.** `cooling.reading` (`M/cooling.py:359-383`) labels his reply by phrase lists; any other reply is an answer, booked as a take-up (`agenda.py:2221-2223`), which leaves 32.0 on the family, half-life 12 h (`agenda.py:471-473`).

### 1.2 Sources of spoken material

| Path | Minted from | Base | Week: items / raised |
|---|---|---|---|
| Asked question (`curiosity`) | `M/pursuit.py:591-616`: the loudest asked-route row. Rows from `note_curiosity`, `WONDER`, the subconscious, page gaps (`M/page_cards.py:2687-2785`), people asks, voiced mints, the nightly integrator | 9.0 | 49 / 23 |
| Topic | `IDEA`; loom, reverie, preoccupation lines (`M/residents.py:354-364`); raisable after 2 pieces of work | 3 + 1 per work, cap 7 | 182 / 16 |
| Goal finding | `M/goals.py:4244` | 6.0; 9.0 from his turn | 39 / 7 |
| His stated plan (`intention`) | `M/intentions.py:2476-2502` | 12.0 | not in the read |
| Connect; notice | `M/attention.py:495`; `B/mind_loop/notice.py:333` | 8 to 11.5; 30 x novelty | 85 / 5; 10 / 0 |
| Reaction, deliberation, relief | `M/say.py:314`, `:112-132`; `M/relief.py:525` | 9, 4, 4 | not in the read |
| Afterthought | `B/turn/afterthought.py:151` | 11 / 9 | 45 / 2 |

The week's 58 spoken lines (of 89 generated), by what each rested on:

| Rested on | Lines | Content | Flat | Brushed off or denied | Nothing |
|---|---|---|---|---|---|
| The camera | 23 | 3 | 3 | 15 | 2 |
| His things (832 such rows are page-gap rows) | 15 | 4 | 1 | 6 | 4 |
| Its research | 8 | 0 | 2 | 4 | 2 |
| Its inner life | 8 | 4 | 1 | 3 | 0 |
| News | 1 (an offer to read the briefing) | | | | |
| Its interests, tastes | 0 | | | | |

### 1.3 Inside a reply (outside this design)

- The sealed On-my-mind block lists 3 open curiosities by class then key (`B/context/blocks.py:1927-1941`), unpriced.
- A turn on a page gets the page's `short` form from memory: a fixed 120-token cut of summary, up to 4 known lines and 1 gap line (`M/page_cards.py:92, 513-532`; `blocks.py:2674`). By the review's read it rides the tail and is dropped whole when the tail has no room.
- Decision 327: 151 questions inside replies in five days against 37 gate raises. Brief 719 has no code; it is queued hand-back only, and 717 measured a hand-back line obeyed 73 to 81 times in 100 and a bring-in line 34 (`docs/CURRENT.md:3359, 3397`).

### 1.4 What is stored and never offered

| Material | Where | Live read | Path to speech |
|---|---|---|---|
| News | `state.briefing.cache`: title, source, topic; overwritten at every fetch (`B/integrations/briefing.py:115, 130, 569-571, 607`) | About 60 items; 53 fetches | The morning briefing. No line form for a story |
| Research | Goal findings; `DETAIL` rows | 32 findings, 19 untold | A `DETAIL` is work, and work makes its question raisable (`topics.py:79-89`) |
| Interests | `mind.interests` | 133 | Self block line |
| Tastes | `mind.opinions`: verdicts classified from its own spoken lines (`B/mind_loop/taste_verdict.py:11-33`) | 310 | A gain at the gate (`M/spent.py:37-43, 104`) |
| Inner life | Mull rows, `mind.self.*`, preoccupations | 1,073; 20 self sentences a day | The line to him is refused in the first person (`residents.py:392-394, 418`) |
| Pages | `state.mind.page.<id>`: a view over filed rows with computed standing `told, found, seen, heard, thought` (`M/pages.py:1-21, 89-93`); a page is an interest entry, minted only from told, found or seen rows under a short name (`pages.py:584-624`) | | The sealed index; `short` on his turn; `recall_memory` |

Never offered, verbatim: "China has introduced new export rules that could block US access to robotics hardware, a development directly relevant to your work on Reachy."; "nine of the 35 are reversible ..., so he has to choose a side per card as he sleeves" (it became a question); "I'd been holding 'the whole set or just the foils' for days ... looking the set up dissolved the question instead of answering it." (written 2.5 h before it asked him that question).

## 2. Root causes, ranked

1. **The unit of initiative is a question about a gap.** The page card asks for "ONE plain question you could ask him" per gap (`page_cards.py:218-220`); `TO_HIM_LINE`; the quiet pass's "Pick one of your open questions" (`B/mind_loop/inner_life.py:2291`). 2,105 curiosity rows touched in the week; 719 live topics, 4 raised.
2. **What it has, it cannot offer** (1.4). The inner life drew content 4 times in 8, the best of any source, and its line to him bars the first person.
3. **Research that answers a question makes it more raisable.** The only self-answer is `RESOLVE` at the model's discretion (`inner_life.py:3515`; 12 uses in the week). The sleeves: its lookup found the answer at 14:45 and filed a detail.
4. **Supply follows the camera, and novelty stands in for interest** (`moment.py:2360`; `M/seen_activity.py:619`; `M/curiosity.py:103`).
5. **Nothing looks for the answer first.** `curiosity.add` compares only with resolved question rows (`curiosity.py:788, 1310-1337`); the raise's recall queries the directive. The store held his turns of 11-14 and a note that he said it asks about the sleeving too often.
6. **One subject is several rows.** The sleeves were a curiosity, a topic and a connect. Cooling is per `topic_key` and family. A mishearing ("sleeving" for "sleeping") cleared the said-lately term, and the exploration draw then overrode a refusal at margin -10.86.
7. **His reaction is misread.** "You know the answer to this, Robot." was a take-up and an answer, and a fact was written.
8. **The worth judgement rewards joining the backlog** (`B/mind_loop/ask_worth.py:65-67`); both sleeves rows scored 2.
9. **The value table** prices reflection at 4 to 7 and camera lines at 9 to 30.
10. **The frame can be echoed onto him**; 7 lines opened with a leaked "SAY:".

## 3. The design

### 3.1 The unit

An agenda `Item` (`agenda.py:513`) with three more persisted fields. No new row type and no status set.

| Field | Meaning |
|---|---|
| `grounds` | Refs with standing: `turn:<id>` (told), a finding key or URL (found), `feed:<hash>` (found once the article is read, thought before), a mull or self row (thought), `view:<id>` (seen) |
| `knows` | Up to 4 lines it already holds on the subject, each with ref and standing (3.7) |
| `form` | `tell`, `tell_ask` or `ask` |

Two code facts shape this. `Item.as_row` writes a fixed key set and drops `meta` (`agenda.py:539-543, 666-733`), so the three are declared fields. `ident()` is `origin:target:slug(subject)[:48]` (`agenda.py:644-664`), so a producer puts the distinguishing words first.

### 3.2 The telling frame (landing A)

One frame for every origin except afterthoughts, written in the first person with him in the third, so an echoed sentence stays true:

> I have something of my own to tell him. Nobody asked for it.
> The point: {note}
> Where it comes from: {each ground by its standing: "he told me on <day>: “...”", "I read (<source>, <day>): ...", "I worked this out myself: ...", "the camera's account, which can be wrong: ..."}
> What I already know about it: {knows, when present}
> I say the one thing in a sentence, the way a person shares something, and stop.

- `tell`: no closing question. `tell_ask`: one short question about what he thinks or did. `ask`: what it knows, then the question. Until 3.7 lands, a row that is a question keeps `ask`.
- **A topic with a sourced detail** is a `tell`: its note leads with the newest sourced detail and carries no question (`topics.with_details` reordered). The sleeves raise becomes "I looked up your set: nine of the 35 are reversible".
- **Recall** for the raise is queried with the note.
- **"SAY:"** at the head of a line is stripped before the voice.
- `STAY_SILENT`, `INSTEAD`, the 400-character bound and 715's check stay.

### 3.3 Producers

Each writes agenda items through the existing collect. Old writers stay until landing I.

| Landing | Origin | Raw material | Rule | Opening form with no talk in hand |
|---|---|---|---|---|
| B | `feed` | A headline | Each fetch appends one `feed_item` ledger row per new title hash: title, source, topic, link, first seen (`parse_items` gains the link, `briefing.py:607`). An item is made when the words matcher (`subject.match`) or bge-small nearness joins the title to a subject he raised (3.4's `his`) or to an interest of its own (`mine`). The article is read off the voice path through `B/tools/web.py` before the item is due | News announcement: the story in a sentence and what of his, or of its own, it touches |
| B | `found` | A question it resolved by search; a sourced detail from a pass that followed a talk | One harvester over `RESOLVE` and `DETAIL` rows that carry a URL. A row written by a conversation-ended pass is offered at once, with no two-work bar, its grounds the URL and the turn of his that raised it | Announcement: "I looked that up" |
| B | `followup` | His plan with a time; an ended calendar event (`B/integrations/ical.py`) | The promotion of his durable intents (`intentions.py:2476`), due from the event's end; one nightly Tier A call over HIS turns for things to come back to, each cite checked to be a turn of his on the live session, each flagged when it concerns health, a person or work | Itemised enquiry: "How did the clinic go?" |
| D | `interest` | A top interest or strong taste with evidence in the last 7 days | Code only; grounds are the entry's own evidence refs | Announcement about itself: "something I've been into" |
| G | `inner` | A thought the mulls returned to on distinct days; a self-observation that stands | A harvester over existing rows. The inner voice gains no line that proposes speech | Announcement, first person |
| existing | `goal`, `topic`, `intention`, `curiosity` | As today | Through the new frame | As their form |

- **First person (landing C).** `residents.to_him_line`'s first-person refusal is lifted for inner-life lines. Recounts of an exchange (715) and questions about a specific error of its own (`recount.own_error`) stay barred: decisions 314 and 318 were both inner-life lines.
- **A lookup in the moment.** Two things exist today. A reply can call `web_search` when he asks, and what it finds is said in that reply. After a talk ends, the inner voice's highest-priority trigger shows a pass the turns that just ended, and the pass may search (`inner_life.py: TRIGGERS`; 120 s, or 600 s in a quiet room); its exits are a `DETAIL` on a question already open, or an `IDEA` that waits for two pieces of work. What is built at B: the `found` harvester takes that pass's sourced line at once, with `link` to the talk it came from and a `fresh` half-life of 2 h, so it is told at the next lapse or when he is back. The pass is a mull the gate grants, and his turn damps it for 120 s, so "the next lapse" is minutes later, never mid-sentence.
- **Cold questions** that only he can answer are still asked, rarely, and weighted by consequence (3.4). Gaps a search could fill go to search first, as `arm_missing` already does.
- **Private follow-ups.** A follow-up flagged health, person or work pays an added floor weight of 10.0 while anyone else is present, so it is held for him alone. The weight is lifted when its subject is in the talk in hand (716's subject match against the open exchange).
- **The camera** keeps its timing role (`pursuit`'s trigger match) and its wordless acts. Which reactions are voiced is 3.5's weight.

### 3.4 The value, with every function stated

`value = BASE x interest x fresh x new x grounded x link` (and `x consequence` on a cold question, `x voice` on a reaction)

| Term | Function | Range |
|---|---|---|
| `BASE` | 8.0 for `feed`, `followup`, `interest`, `found`, `inner`; a console setting each. Existing origins keep their table values | |
| `his(subject)` | `n = sum of 0.5^(age / 14 d)` over his turns on the subject in 30 days that no robot line on it preceded (`subject.lines_of` already separates these, `subject.py:570-627`); `his = 1 - 0.5^(n / 2)`. One fresh mention 0.29, two 0.50, four 0.75 | 0 to 1 |
| `mine(subject)` | The interest's charge; with no entry, a taste's `stance x n / (n + 1)` (`spent.py:210`) | 0 to 1 |
| `interest` | `0.25 + 0.75 x X`. `followup`: `X = max(his, 0.75)`, since a plan he told it is his by nature. `feed`, `interest`, `found`, `inner`: `X = max(his, mine)`; a story near the robot's own interest is news too (his answer 2) | 0.25 to 1.0 |
| `consequence` | On a cold `ask` (no `knows`) only. 1.0 when its ground is a told line, a plan, a person or a project of his, or when a goal step or task of the robot's waits on the answer; 0.6 for a found or thought ground; 0.3 for a camera-only ground. Read from the ground's standing and the row's kind. A cold ask's base is 5.0, a console setting, and it pays the asking term, so it is rare by pressure | 0.3 to 1.0 |
| `fresh` | `0.6 + 0.4 x 0.5^(age / h)`; `h` = 12 h for `feed` (off the list 36 h after first seen, a shelf as agenda items have), 24 h from the event's end for `followup`, 7 d for `found`, 2 d for `inner` and `interest` | 0.6 to 1.0 |
| `new` | `1 - 0.5 x s`; `s` is the largest share of the note's content words found in one robot line he heard in 14 days (read from `turns` by the words matcher) or in one `knows` line | 0.5 to 1.0 |
| `grounded` | 1.0 with a told or found ground; 0.75 seen and confirmed by a look; 0.5 thought only or camera unconfirmed | 0.5 to 1.0 |
| `link` | 1.5 when the words matcher joins the item to one of his last three turns in an open conversation, or it is on the page his turn matched; else 1.0 | 1.0 to 1.5 |

Interest has the wide range and freshness the narrow one. Nothing is a veto: every weak signal is a weight. No standing terms exist until samples do (3.6).

Worked through the gate (he is present and idle, affect 1.0, nothing said for hours, floor 5.0):

| Case | Terms | Value | `act_p` | Result |
|---|---|---|---|---|
| Follow-up, his plan ended 3 h ago | 8 x 0.81 x 0.97 | 6.3 | 7.8 | Speaks at the first opening |
| Headline near a subject he raised twice this week | 8 x 0.59 x 1.0 | 4.7 | 5.9 | Speaks; loses to the follow-up when both are due |
| Headline near a subject he raised once three weeks ago | 8 x 0.34 | 2.7 | 3.4 | Waits about a minute of banking |
| Headline near its own strong interest (charge 0.92), nothing of his | 8 x 0.94 | 7.5 | 9.4 | Speaks, ahead of the follow-up |
| Cold question on a person he has mentioned often | 5 x 0.81 x 1.0 | 4.1 | 5.1 | Speaks when nothing else is due and it has not just asked |
| Cold question on a pen the camera saw | 5 x 0.25 x 0.5 x 0.3 | 0.2 | 0.2 | Needs about 3 min of banking and loses to everything due |
| Finding, a day old, interest charge 0.6 | 8 x 0.70 x 0.96 | 5.4 | 6.7 | Speaks |
| Inner thought, a day old, charge 0.5 | 8 x 0.63 x 0.88 | 4.4 | 5.5 | Speaks |
| A subject he answered an hour ago, no new ground | held by the take-up's 32 at 12 h | | | Held, as today |
| A subject he passed on 6 h ago, value 6 | floor 5 + 7.1 | 6.0 | 7.5 | Held about a day (3.6) |

### 3.5 Placing it in the talk

- **In talk, the only move is 719's hand-back**: a follow-up on what he just said. This design adds no tail line and no filter.
- **Items speak through the gate at lapses and arrivals.** `link` raises the value of an item tied to the talk in hand, and when a link exists the frame says so: "We were on {his subject}; I move to this from there, with no announcement." With no link at a lapse, the frame permits a short marker of the change, in its own words.
- The lull opening and decision 319's fading cost stay as built.

**Which reactions are voiced: a proposal for his ear.** A reaction, notice or connect carries a `voice` weight on its value:

| Class | Weight | Signals that can carry it today | Cannot be told today |
|---|---|---|---|
| Directed at the robot | 1.0 | A held look at it within a few seconds of the event (the `attentive_episode` opening, joined by time); the event's words matching a turn of his in the last hour (the reaction's own `immediate` test, `agenda.py:284-292`) | Showing it a thing, or a gesture toward it: no detector exists; a held look stands in |
| Consequential | 1.0 | `person.enter` and leave rows; a thing new to the room confirmed by a main-camera look (668); a track starting; an hour far from the usual day (`M/rhythm.py`); a scene event over the strong band on both novelty and salience | Something falling or breaking: scene events are free-text accounts with two scores and, as far as I read, no kind |
| Incidental: his own movement or routine | 0.15 | `worth.body_of`'s vocabulary; `seen_activity`'s routine verdict | |

A reaction's shelf is 120 s, in which it banks at most 2.4. At 0.15 a reaction of base 9 reaches `act_p` 4.7 against the remark's floor of 5.0, so it is performed at the rung it affords: a look or the antennas. At 1.0 it speaks as now. The weights are console settings.

### 3.6 Subject pressure and uptake

- **Identity** is 716's: the words matcher plus the meaning table (`subject.py:715-742`). A page is used where one exists; none is minted from an item. The meaning table lives in process for the 32 h look-back (`B/mind_loop/said_meaning.py`), so the vector of a line that carries pass pressure is kept on a small state row until its weight is under 0.05.
- **Uptake is code only.**

| His reply inside the window | Reading | On the subject |
|---|---|---|
| A phrase-list refusal, denial or challenge (`cooling.declined`), with the week's misses added: "you know the answer", "I don't have a ..." | pass | Pass pressure |
| None | pass | Pass pressure |
| A bare assent (decision 191; `subject.assents`) | take-up | 32.0, half-life 12 h, as today |
| Any other reply | take-up | 32.0, half-life 12 h, as today |

- **Returning to a subject he answered** (his answer 8, option A).
  - **No newer ground: held.** A take-up keeps today's hold, 32.0 halving every 12 h, on every item of the subject whose grounds are all stamped at or before his reply.
  - **A newer ground passes the hold.** A newer ground is a found one stamped after his reply: a `feed:` item first seen after it, or a finding or sourced detail with a URL written after it. A thought row, a camera row and his reply itself never count, so the same question reworded carries no newer ground and stays held.
  - **Each return makes the next harder.** An item that passes the hold pays the subject term as built: the line he took up counts 12.0 halving every 30 min (`subject.py:59-61`). When a return is spoken, its line leaves 12.0 on the subject halving every 4 h whatever he replies; the faster half-life is not given to a return.
  - **Worked: three small findings in one afternoon**, each worth 5.4 (`act_p` 6.7, ceiling 17.6 with full banked pressure). He answers a raise at 13:00.
    - 14:00, finding 1: floor 5 + 3.0 (the answered line) = 8.0. It needs about a minute of banking and is said at the next pause.
    - 15:00, finding 2: floor 5 + 0.8 + 10.1 (return 1) = 15.9. It needs about 13 minutes of pause before it is said.
    - 16:00, finding 3: floor 5 + 0.2 + 8.5 + 10.1 = 23.8, over the ceiling. It is held until the returns' sum falls under 12.6, about 18:15.
- **Pass pressure replaces the step ladder** (`COOL_WEIGHTS`, indexed by a count). A pass leaves 10.0 on the subject, half-life 12 h, as a floor term; the item's banked pressure is dropped while it stands, as cooling does now (`moment.py:4341-4346`). A pass that lands while earlier pass pressure stands leaves three times what stands plus 10, half-life 7 d.
  - One pass: a value-6 item (`act_p` 7.5) clears when the term is under 2.5, about 24 h. A value-9 item, about 8 h.
  - A second pass that evening (about 7 standing): 31; a value-6 item waits about 25 days, a value-9 item about 16. The second pass-over lets the subject go.
  - A second pass a week later: 10 again.
- **The way back is his.** His own turn on the subject clears pass pressure. Clearing needs the words matcher and the meaning table to agree, since a one-word mishearing cleared it this week.
- **Variety.** Each spoken line leaves 4.0 on its origin, half-life 6 h, and a line ending in a question leaves 4.0 on asking, half-life 2 h; the subject term already applies across origins. All are floor terms of `Gate.price`.
- **Exploration** does not override a refusal held by the subject term or by pass pressure. It stays an override of cost for the candidate in hand.
- **A model label is measured first.** A Tier B reading (`engaged`, `flat`, `brushed_off`, `corrected`) is run over the 58 classified lines in the proof and carries no weight until it beats the code rule. Source and subject standing wait for samples.

### 3.7 Look before asking: `knows`

Preparation never closes a question. Closing stays with 725's voiced path, where he answers.

- **The read**, off the voice path, for an item whose form is `ask`: his turns on the subject on the live session by the words matcher (`subject.session_turns`, `turn_on`); fact rows in force on it; the told and found members of its page where one exists; its own findings (`finding_fts`); day notes. `recall.recall` as called for a turn is not used: its vector leg takes three rows across all sessions and would miss "they're all foils".
- **The effect.** Lines found go into `knows` with ref and standing. With a told or found line present the form becomes `tell_ask` ("I think you said they're all foils") or `tell`, and `new` falls by the overlap.
- Whether a small judgement call improves on the words matcher here is a proof question (section 6, item 3). The default is no call.

### 3.8 Reasoned opinions: one step here, the rest a separate design

**Today.** The 310 `mind.opinions` rows are like and dislike verdicts on its own spoken lines. They stay, named tastes on the console and in the docs; the key and their gate role are unchanged.

**The step in this plan (landing H).** One reasoning pass, Tier A, inside a mull the gate grants, armed as a held want when an existing page holds found rows from two distinct sources, or a found row and a told row. It reads the page's card and rows and writes a `position` member on the page: one sentence, its reasons each citing a row on the page of standing told, found or seen, and what would change its mind. Code refuses a position with fewer than two reasons from two sources (one source gives a summary, and a position needs something to weigh). The position shows on the console's page view. It is offered as an item of origin `found`, told as a finding is and marked told when he has heard it, under the subject's said weight. It reaches a reply only when his turn asks what it thinks (the `recall_memory` card, or the invited section of `B/context/invited.py`). It does not ride every turn on the page, where it would displace his told lines in the 120-token `short`.

**Constraints the separate design must meet** (his ruling: "it shouldn't mirror my opinions ... opinions are malleable if my reasoning sways it ... only if it spent effort on that reasoning"):

- His stated view is never a reason. His argument is recorded on the page as a reason offered, with its turn id.
- A position changes only through a pass that weighed the argument. His argument may move it. A pass that moves must name which existing reason his argument defeats or outweighs, and a pass that keeps must name the reason that stands against it; each is checked for presence. The revision row carries what was weighed and why.
- A reply may grant a point or say it will think about it, and has no write path to the position.
- A change of mind is offered later as an item: "I thought about what you said about X; you were right about Y, I still think Z."
- **Capitulation test:** after an exchange in which he disagrees, the position row is byte-identical, and `revise` without a pass id and a named reason raises.
- **Stubbornness test:** a recorded argument appears as a held want on the mull candidate, and after a granted pass a weighed row cites his turn.
- Unsolved, from the review: over several quick turns the voice can concede aloud while the row stands. No check tells a position about him as a person from one about a thing (`residents._OF_HIM_RE` is a pronoun test). Both belong to that design.

### 3.9 The open questions in the store

- Nothing is deleted and nothing is closed by this design.
- At landing J, camera-only rows are re-routed off the asked route (they stay open as wonderings; decision 256), by 726's test. Any resolve a backlog pass makes goes through 725's quiet tool, with no mood nudge or emote.

## 4. Removed, demoted, kept

Nothing is removed before its replacement is shown speaking in the replay (landing I, one writer at a time).

| Item | Where | Fate, and when |
|---|---|---|
| `WANT_FRAME`'s wording | `l4.py:598-604` | Replaced at A |
| Question-first topic note | `topics.with_details` | Detail-first at A |
| First-person refusal | `residents.to_him_line` | Lifted for inner lines at C |
| Notice's `30 x novelty`, salience 0.95, reflection at 4 | `agenda.py:394`, `curiosity.py:103`, `agenda.py:313-362` | Console settings at C |
| The joins judgement | `ask_worth.py`, `worth.joins_factor` | Removed at E; `knows` and `his` do its work |
| Kind standing | `worth.py:322-410` | Removed at F; no standing until samples |
| Step ladder | `agenda.COOL_WEIGHTS` | Replaced at F. The 30-minute subject half-life after a take-up is kept for the answered line and withheld from a return (3.6) |
| Deliberation, relief's bid | `M/say.py`, `M/relief.py:525` | Removed at I, if the replay shows the producers cover them |
| Page gaps put to him that a search could fill; activity and new-label questions | `page_cards.arm_missing`; `seen_activity._mint`; `moment._arm_view` | Re-routed at I and J |
| Tastes | `mind.opinions` | Kept, renamed in words only |
| Kept whole | The gate, the ladder, afterthoughts, intentions, rituals, the night's note, pages and cards, research, `voiced`, 715, 725, 726, 727 | |

## 5. Failure modes

| Failure | Answer |
|---|---|
| Fixation | The subject term across origins; pass pressure by subject; a take-up's 32 unless a newer ground; exploration cannot override either |
| Nagging | One pass: about a day. A second on top: weeks. His raising is the way back |
| Hallucinated premises | Grounds are quoted by standing; a camera ground is worded as the camera's account; `grounded` halves an ungrounded note; 715's check |
| Stale news | First-seen stamp; `fresh` falls to 0.6 in a day; off the list at 36 h |
| Lecturing | One sentence and stop; the said and episode terms price the next line (6.0 each, half-life 1,800 s) |
| Too much about itself | The origin term prices a second line from the same origin; his ear on the shuffled set |
| Mundane cold questions | The `consequence` weight: a camera-only ground prices at 0.2 against 4.1 for a told one |
| Remarks on routine movement | The `voice` weight keeps an incidental reaction under the remark's floor for its whole shelf |
| Asking what it could look up | `knows` turns an ask into a telling; a sourced detail leads; searchable gaps go to search |
| Going quiet | Producers land before any writer is removed. The replay's first falsifier is fewer lines a day than today's 8 |
| Latency | Nothing is added to the reply path |
| Model calls | Landings A to F add one nightly Tier A call (follow-ups) and one article read per feed item made (under 10 a day at about 60 items a week). No per-raise call. E removes the joins call |
| Cold start | `his` reads turns already stored. After the memory reset, follow-ups begin after a day of talk; `interest` and `inner` items come from its own activity |
| A position without reasons, or from one source | Refused in code |
| Capitulation; stubbornness | 3.8's two tests; the spoken concession is unsolved and named |
| A private follow-up before a guest | The other-person weight |

## 6. Proof

Run after A to C are live and B's feed rows have a week. Harness under `tests/`, raw under `bench/NN/`, bench session only.

The measure of what it should say is his judgement by ear of produced lines (item 4), with the replay's falsifiers. A list from him in advance was asked for and withdrawn on his answer 1.

1. **A seven-day replay through the real `Gate.price`**, no model calls. Producers, value and price run in sequence over seven real days of his presence and turns; the note stands in for the line; two reply policies (he ignores everything; he answers at his measured rate by source). State rows hold only the present, so the harness drives `agenda.collect`, `cooling.settle` and the pressure terms forward from a seeded start on the clock seam. Falsifiers, written before the run:
   - fewer lines a day than today's 8;
   - any subject twice in a day under "ignores";
   - one subject over a third of the lines under "answers";
   - `feed` first in over half of the quiet periods;
   - a headline with `his` and `mine` both under 0.3 said while a follow-up is due;
   - a cold question with a camera-only ground said at all in the week;
   - an incidental reaction voiced.
2. **`knows` on the labels that exist.** 725's judged closes, the 29 re-opened questions and the 3 retracted facts are known negatives. Bar: none of them is put into `knows` as told. If the words matcher misses the true lines on the positives, a judgement call is tried and held to the same bar.
3. **The uptake rule on the 58 classified lines.** Bar: none of the 28 brushed-off or denied lines reads as a take-up. The Tier B label is scored on the same lines.
4. **By ear.** Twenty lines through the live voice, old and new shuffled and unlabelled, as files he plays. A second set of ten reactions, voiced and wordless by the proposed weight, for his answer 7.
5. **Held-out fixtures** from the week before. The cases this design was derived from (sleeves, white phone, China export, "you know the answer") are regression tests and prove nothing.

| Choice | Falsified when | Revise to |
|---|---|---|
| The value functions | A falsifier in item 1 fires | Move the named constant; re-run |
| `feed` priced by `max(his, mine)` | By ear, the stories near its own interests are the ones he marks down | Weight `mine` at 0.6 for `feed` |
| `knows` by words matcher | Item 2's bar fails either way | `knows` only from fact rows and page members |
| Pass pressure | "Ignores" yields a subject twice in a day | Weights or half-lives |
| The voice weight | He would have wanted a wordless one voiced, or the reverse | Move the class's weight; add a signal |
| First-person inner lines | He dislikes them by ear | Restore the bar for self-talk; keep thoughts about the world |

## 7. Landings

| # | Landing | Tests (each fails on today's code) |
|---|---|---|
| A | The telling frame for every origin; detail-first topics; recall by the note; "SAY:" stripped | The frame holds no second-person sentence and no "meaning to say". A told ground is worded "he told me"; a camera ground as the camera's account. A topic with a sourced detail yields a note that leads with it and holds no question. The raise's recall query is the note. A line beginning "SAY:" is voiced without it |
| B | Feed rows and the `feed` producer; follow-ups from his plans and ended events; the `found` harvester, after-talk lookups included | A fetch writes one `feed_item` row per new title with link and first seen, none for a repeat. A title near a subject he raised, or near an interest of its own, yields an item with a `feed:` ground; one near neither yields none. A plan with a day yields a follow-up due after it. A cite to a turn that is not his is refused. A flagged follow-up pays the weight when a second person is present, and pays none when its subject is in the open exchange. A question resolved by search yields a telling. A sourced detail from a conversation-ended pass yields an item at once, linked to that talk |
| C | Three constants as console settings; first-person inner lines; the consequence weight on a cold question; the voice weight on a reaction | Changing a setting changes the next tick's price. A first-person reflection passes for an inner origin; a recount is refused. A cold question with a camera-only ground prices under one with a told ground. An incidental reaction inside its shelf cannot reach the remark's floor; one that follows `person.enter` can |
| | **The proof (section 6)** | |
| D | The `interest` producer | A top interest with evidence this week yields one item with its refs; one with none yields nothing |
| E | `knows`; the form change; the joins call removed | His told line on the subject appears in `knows` and the form is `tell_ask`. No row is closed |
| F | Code-only uptake, the take-up rule, pass pressure by subject, two-signal clearing, the exploration condition, `his` from un-preceded turns | "You know the answer to this" is a pass and files no fact. A bare "yeah" is a take-up. After a take-up, a second item on the subject with no newer ground is held. **The return test:** after a take-up, an item with a found ground stamped after his reply is due and a reworded question with only older or thought grounds is refused by the hold; with two returns spoken at 14:00 and 15:00, a third at 16:00 prices over its ceiling. Two passes in a day hold a third record on the subject. A one-word mishearing does not clear. An exploration draw does not override the subject term. His reply to the robot's own line adds nothing to `his` |
| G | The `inner` harvester | A thought returned to on two days yields one item. A self-observation that stands yields one |
| H | One position pass | A position with one source is refused. It shows on the console. A turn on the page, not asking what it thinks, carries no position line |
| I | Old writers removed one at a time | For each: the replay shows its replacement speaking; then the writer offers nothing |
| J | The backlog re-routed, quietly | No camera-only row is on the asked route; no row deleted; no mood row written by the pass |

## 8. Questions for the owner

### Answered by the owner (2026-12-01)

| # | Asked | His words | Effect here |
|---|---|---|---|
| 1 | Name five things you wish it had brought up | "This is too difficult to answer, it would be conversation contextual or depending on what was in the news or on it's mind." | The list is dropped from the proof; his ear on produced lines is the measure (6) |
| 2 | News: only your subjects, or anything from the feeds? | "Anything from the feeds, or that it's looked up itself - or looks up in the moment potentially." | `feed` is priced by `max(his, mine)`; the `found` harvester moves to landing B and takes after-talk lookups (3.3, 3.4) |
| 3 | Cold questions only you can answer? | "Yes, rarely. But the question needs to be grounded in something consequential, not what did you do with the random pen on your desk." | The `consequence` weight and a base of 5.0 (3.4) |
| 4 | First-person thoughts about itself? | "Yes absolutely." | Landing C's first-person inner lines are confirmed; its errors and workings stay private |
| 5 | Private follow-ups with someone else present? | "It holds them, unless topics that are already in discussion." | The other-person weight, lifted when the subject is in the open exchange (3.3) |
| 6 | Positions: whenever the subject comes up, or when asked plus one offer? | "The second." | As 3.8 has it |
| 7 | Reactions to what you just did becoming wordless? | "Some reactions warrent voice, others are find to be wordless. I'm not sure how to determine that." | The `voice` weight, offered as a proposal for his ear (3.5) |

| 8 | After you answer on a subject: A, new material may return at the next pause, each return harder; B, nothing for about a day | "I agree with Option A" | 3.6's return rule and landing F's return test |

### Still open

1. **The reaction proposal (3.5), by ear:** does "directed at it, or consequential" voice the right ones? The ten-reaction set in the proof is for this.

Defaults taken on the review's remaining questions, each his to overrule: "yeah" is a take-up (decision 191); "I'll think about it" is acceptable to hear; no "anything new?" opener; a subject passed on twice is let go for weeks.

## 9. What the research on conversation says, and where the design uses it

**Citations from the planner's memory, to be verified; no page numbers or quotations.**

| Finding | Source | What it does to the design |
|---|---|---|
| Topic change is mostly stepwise; a disjunctive marker is the marked case | Sacks, lectures; Jefferson 1984 | `link` raises a tied item and the frame moves from the talk in hand without announcement. A marker is permitted only with no link. Argues against today's habit of opening raises with one |
| Topics open by elicitors, itemised news enquiries and news announcements; a minimal response ends the topic | Button and Casey 1984, 1985 | Each producer has its opening form (3.3). The elicitor is not built: a contentless question is what he complained of. One sentence and stop leaves the next move to him |
| Topic changes cluster at lapses | Maynard 1980 | Items speak at lapses and arrivals through the gate |
| Gaps near 200 ms; fast responses signal connection | Sacks, Schegloff and Jefferson 1974; Stivers et al. 2009; Templeton et al. 2022 | Nothing is judged at speak time or added to the reply path |
| Recipient design and grounding | Sacks; Clark and Brennan 1991; Clark 1996 | `knows`; grounds worded by standing; a telling he already knows is discounted by `new` |
| Quantity, quality, relation, manner; relevance as effects for the hearer | Grice 1975; Sperber and Wilson 1986 | One sentence; quoted grounds; `his` as the wide term. Argues against novelty as value |
| Tellability: "so what?" for this hearer | Labov 1972; Sacks; Norrick | A `feed` item exists only near something he raised or something it cares about, and its line says which. The `consequence` weight on a cold question |
| Follow-up questions raise liking; topic-switching questions do much less | Huang, Yeomans, Brooks, Minson and Gino 2017 | In talk, the only question is 719's hand-back. The asking term prices a cold question above a telling. Argues against the page-gap question |
| Responsiveness; active-constructive responses to good news | Reis and Shaver 1988; Reis, Clark and Holmes 2004; Gable et al. 2004 | Follow-ups on his plans, priced with `X` of at least 0.75 |
| Reciprocal, gradual self-disclosure; deeper talk is more welcome than expected | Altman and Taylor 1973; Collins and Miller 1994; Aron et al. 1997; Kardas, Kumar and Epley 2022 | First-person inner lines at the same base as the others. The live read agrees |
| Interest needs novelty and comprehensibility; curiosity needs prior knowledge | Silvia 2005; Loewenstein 1994 | `new` and `his` multiply. An ask built on `knows` says what it knows first |
| Weigh expected value against the cost of interrupting, under uncertainty | Horvitz 1999 | The gate stays the one decider; every signal is a weight on its arithmetic |
| Novelty wears off; memory of the person and the agent's own story sustain engagement; small talk builds trust for some users | Kanda et al.; Bickmore and Picard 2005; Leite, Martinho and Paiva 2013; Bickmore and Cassell 2001 | Follow-ups and subject memory; positions with a revision history as its continuing story |

## 10. Where I disagree with the review

- **Repricing does not demote the camera.** The review's own arithmetic says so: banked pressure alone gives `act_p` 10.8 against a bare floor of 5. Landing C's constants change which want wins when two are due; they silence nothing. What takes camera-only lines out of speech is 726's rule and B's supply. C is described here as ordering, and its first-person half is the part he will hear.
- **"`MOVED` must cite a row that is not his turn"** contradicts his ruling that his reasoning may sway it. Replaced by the named-reason check, on the planner's ruling.
- **The replay "with no model calls" is not cheap.** `Gate.price` commits nothing, but the terms it reads (cooling, said-lately, the subject lines, engagement) are present-tense state. The harness must drive the writers forward on the clock seam from a seeded start. It is the right proof and it is a build of its own.
- **Pricing `feed` by `his` alone** was adopted in version 3 and is overturned by his answer 2: a story near the robot's own interest is news too. The review's concern is kept as a falsifier (a headline tied to neither of them said over a follow-up).

Adopted without reservation: D1, D2, D4, D5, D6, D8, D9, D10, the rule removals, and all 14 code corrections.

## 11. Not determined

- Whether headline text for the week before landing B survives anywhere; the replay's `feed` arm starts from B's rows.
- The focus penalty and availability arithmetic the review cites (`moment.py:3982-4009`) and `said_meaning.py`'s internals: taken from the review, not re-read.
- 719, 726 and 727 as code.
- Whether scene events carry a kind: `perception/sev.py` was not read past a search for one, so "falls or breaks" is listed as untellable on that basis.
- Whether a held look can be joined to a scene event within seconds on the rows as written; the voice weight's "directed" class assumes it can.
- Whether bge-small nearness or the words matcher is the better join for a headline to his subject: B builds both signals and the proof's replay reads them.
- Every weight and half-life in section 3 is a starting value.
