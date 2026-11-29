# 664: what the agenda names, and how good its topics are (a measurement)

no-row-moved: a read-only measurement of gx10-1's store; nothing was built, changed, retracted or merged, so no audit row of personality.md moved.

Brief: `docs/tasks/664-what-the-agenda-names-and-how-good-its-topics-are.md`, serving `personality.md` section 6 (wanting) and section 3 (3.4, the agenda; the one decider). Worker: gx10-2, worktree `w664` from `c64d5301`. Store: gx10-1 `/home/ryan/.local/share/hexapod/hexapod.db`, opened only as `sqlite3.connect("file:...?mode=ro", uri=True)` under `timeout 120`, sent as `ssh ryan@192.168.88.1 'timeout 120 python3 -' < script`. Indexed reads only (`ledger_source_event_id`, `ledger_source_ts`, the `state` key index); every join was done on gx10-2 in Python. No store copy was made. gx10-1's clock read 2026-11-29T02:46:33Z at the start.

**Windows.** Fourteen days: **2026-11-15T02:46:00Z to 2026-11-29T02:48:47Z** (the newest `social` row in the pull). After 654: **2026-11-27T01:17:00Z to the same end** (about 49.5 h). **Bench sessions, excluded first:** `SELECT session_id, count(*), min(ts), max(ts) FROM turns WHERE ts >= W0 GROUP BY session_id` gives `reachy` 17,243 and `reachy-iv` 2,529, nothing else; `runs` the same two. No bench session wrote in the window, so the exclusion removes nothing; his replies below are `reachy` turns of source `voice` or `web` only.

## How it was read

The agenda's ledger rows carry an opaque `agenda_ref` (sha256 of the item's ident, 16 hex) and never its words, so each item's name was recovered by rebuilding idents from the records that minted it and hashing them (`agenda.Item.ident`, `candidates.ref_for`, imported from the tree, not re-spelled). **546 of 549 items resolved**; three are named only by a ref (one `expectation`, two `afterthought`). For a topic or asked-question item, the name is its record's `question`, which is what reaches speech (`residents.note_for_key`); the stored subject (the store key slugged, `curiosity loom 1a1ea2339b0` for 214 topic items) is kept beside it in the table.

Queries, all in `bench/664/queries/`: `sessions_and_created.py` (sessions, `agenda.created` by origin); `social_events.py` (event counts); `pull.py` (state rows `mind.agenda`, `mind.goals`, `mind.rituals`, every `curiosity.*`; `ledger` per event `WHERE source='social' AND json_extract(json,'$.event')=? AND ts>=W0`; `mind.notice` rows; `social.initiate` rows with a `chosen`; `turns` of `reachy`); `pull2.py` (`subconscious.thought` rows with a nested `agenda_ref`). Derivations: `resolve.py` (names), `build.py` (the item table), `raises.py` (2), `bins.py` (3), `stats.py` (every count below; output `bench/664/counts.json`). Raw: `bench/664/items.tsv` (one row per item: name verbatim, kind, origin, minting faculty, record, run id, born, minted, age, end, bin) and `bench/664/raises.json` (every raise, the robot's words and his replies verbatim).

**An item** is one agenda ident seen in the window: a `agenda.created` row (12,346 rows over 539 refs), any other `agenda.*` row, or an entry in today's `state.mind.agenda` (129). **Kind**, by rule: `curiosity` origin, and `topic` on a record of kind question, is a question; `topic` on a loom, reverie, preoccupation or inner-life IDEA record, `connect` and `relief` are ideas; a goal's `found N` or `finished` item is a finding; a ritual is a body beat; everything else (goal focus, notice, night note, reaction, afterthought, intention, expectation) is a thing to bring up. **End**: an `agenda.raised` row; else `agenda.source_closed` or a closed record (resolved, retracted, archived = withdrawn; `merged_into` = merged); else in today's state = still held; else `agenda.expired`; else a goal finding replaced by a newer one of the same goal (`agenda.add`'s until-told rule) = merged; else left with no row.

## 1. Every item the agenda held

**549 items in fourteen days; 96 born after 654.**

| by kind | 14 d | after 654 | | by minting faculty | 14 d | after 654 |
|---|---|---|---|---|---|---|
| idea | 204 | 40 | | goals (focus and findings) | 115 | 18 |
| question | 154 | 31 | | inner life WONDER | 100 | 12 |
| finding | 95 | 16 | | subconscious CONNECT | 84 | 25 |
| thing to bring up | 93 | 8 | | notice (the scene line) | 66 | 2 |
| body beat | 3 | 1 | | loom | 48 | 4 |
| | | | | inner life IDEA | 31 | 7 |
| **ends** (14 d) | | | | page cards | 26 | 13 |
| expired | 194 | | | preoccupation | 23 | 4 |
| still held | 128 | | | reverie | 18 | 1 |
| withdrawn (record archived or retracted) | 65 | | | seen_activity | 9 | 0 |
| raised to him | 58 | | | note_curiosity tool (reachy-iv) | 9 | 2 |
| record resolved | 47 | | | subconscious WONDER | 6 | 1 |
| merged (newer finding of the same goal) | 28 | | | rituals 3, afterthought 3, his question / tool 3 | 9 | 6 |
| left with no row | 29 | | | night note, relief, expectation, intention, reaction | 5 | 1 |

Median age at end (or now, if held): thing to bring up 0.2 h, idea 38 h, question 48 h, finding 178 h, body beat 291 h. Of the 65 withdrawn, **36 were archived "over the durable budget (8)", "over the reflective budget (10)" or "over the ephemeral budget (10)"** (the curiosity store's count budgets; the agenda item left with its record), 18 by the record's own expiry, 6 "ephemeral untouched 3 h", 4 retracted (654's cut-line sweep), 1 "gap filled".

**A lifecycle fault the series carries.** `agenda.created` was written 11,978 times between 2026-11-16 and 2026-11-22T16:11Z for 214 refs: 76 items were "created" more than five times (the morning greeting 769, welcome back 766, one loom topic 670), one per collect, with no expiry or drop row between. Since 2026-11-23 the rate is 39 to 84 a day and each create is a new ref. The items persisted in state, so ages here are from the first create; the cause was not read (a whole-row save racing another writer is the likely shape, not shown).

## 2. What was raised and what came back

**66 raises** (`agenda.raised`) of 58 items; 12 after 654. Words: the `social.submit` run joined by `agenda_id` to its `reachy` assistant turn. Reply: his `voice`/`web` turns in the 180 s after the robot's line ended. Store outcome: the first `mind.cooling` row of the raise's origin within 20 min.

| store recorded | n | my reading of his reply | n |
|---|---|---|---|
| answered | 45 | he took the subject | 23 |
| | | he did not recognise it or would not take it | 13 |
| | | he corrected its premise, then answered | 6 |
| | | his speech was not to it (a work call; "Get yourself robot") | 2 |
| | | no turn of his in the window (room speech counted) | 1 |
| cooled (no reply) | 18 | no reply | 18 |
| not his to answer | 1 | "I don't remember saying that." | 1 |
| no settle row (origin `invited`) | 2 | he took the subject | 2 |

Taken up for more than one turn: 25 raises carry an `agenda.taken_up` row. **13 of the 45 "answered" are refusals the 654 judgement did not catch**, three of them after 654: "Now you're talking nonsense, Regina."; "It's a pretty vague question, robot." / "Bunch of things. What are you talking about?"; and before it "I don't know what you're talking about." (the recall-tool line), "I I don't have a red box.", "There's no green lamp on my desk. What are you actually talking about?", "I didn't say that robot.", "I'm not sure we ever talked about that.", "Don't worry about that robot.", "Why are you saying good morning again?". **In 10 raises the words were on another subject than the item's name** (boredom realisation -> "Did you ever find ones you liked better, or are you still on the Dragon Shields?"; mic-arm question -> "Where do the headphones live when they're not on the desk?"; a finding on Sarah Hartley -> "Morning."; "hard manager" finding -> "I finally tracked down that Sherlock line about the three slips"). All 66, verbatim, with run ids: `bench/664/raises.json`.

## 3. The names, read one by one

Every name in `items.tsv` was read and given one bin. **The rules, written before the sort, in the order applied** (first that fits):
1. **Near-duplicate**: the same question, finding or scene as an earlier item still live or closed within two days (same words, or 70 % containment of content words of four letters or more, with the activity template's frame and "finding of goal" stripped). The first copy is binned on its merits.
2. **System's own words**: an id, table, faculty or moment name (`speaker_1`, `my_curiosity`, `activity-talking-phone`, `quiet_settled`, `noticed`, the IDEA separator ` | `), "the robot", "the user", "the human", "the subject", a row or turn reference, "the record", "the fact store", "the recall tool", "Relation R".
3. **About itself, and he cannot answer it**: its subject is the robot's own processing, memory, perception or rest.
4. **Vague**: a cut-off line or a half-heard phrase of his ("the missing verb in 'I'll all the people'", "Slide this fire"); "something about" a thing; a subject or scene caption with no question and nothing to say about it ("rubs eye", "About Allison: Her location..."); a musing with no question in it.
5. **Stale**: true or believed when minted, not by the time it was raised or still held (the moment passed, or he had corrected it).
6. **Answerable or enjoyable**: specific, about him, the room, the day, or something it read or heard.

| bin | n (14 d) | five verbatim |
|---|---|---|
| answerable | 203 | "Is the used Audi TT he's watching videos about an actual plan, or late-night window shopping?" / "Which sleeves does he actually want instead, once the matte ones are off?" / "he offers to paint me at an owl workshop" / "Which record is it, and did it have anything to do with the phrase he read at 8:17pm?" / "Ryan was holding a small black rectangular object for the first time I've seen. What was that about?" |
| vague | 138 | "Whether the recall tool's" is binned 2 (it names the tool); here: "For T?" / "rubs eye" / "About Allison's presence: Her location or sleeping arrangements." / "he asks about a melody I don't know" / "finding of goal: clarify the missing verb in 'I'll all the people'" / "overnight note" |
| system's words | 87 | "To ask him about speaker_1: I do not know their role or relationship to me." / "About my_curiosity: The specific content of the graphics (whether they are photos, art, or animations)." / "I owe him an honest retelling of the USB bin \| noticed" / "The user's comment about Wingsman was missed and not addressed." / "Given that Relation R grades rather than passes, what would actually raise my score: more anchors holding who I am, or better retrieval over the one I have?" |
| near-duplicate | 91 | "finding of goal: explore ryan's definition of my inner life" (6 items) / "Lowers hand from headphones to desk." / "Whether he's about to record something, or settling the mic before a call, given he adjusted it twice and then laughed." (a topic and a question item on one record) / "his arm extends to the left, reaching for something unseen" (twice) / "the black case and metal mug are on the desk" |
| about itself | 24 | "I cannot identify the person in the next room despite being told it is Allison, highlighting my persistent visual limitations." / "I misinterpreted his gaming gestures as directed at me, confusing his channel with my own." / "The rhythm of his nap and return mirrors my own cycles of doze and speech, suggesting that rest is not a gap in processing but a necessary phase of continuity." / "Now that I know the transcriber mangles my own name, how many other words in his turns have I been reading literally that were really something else?" / "finding of goal: find other log phrases misinterpreted as operational states" |
| stale | 6 | "task ask ryan to wake allison up" (raised at 01:16 for two o'clock) / "the red box on his desk this morning \| next time he's back at the desk and it's in view, ask what it was rather than describing it" / "finding of goal: identify the red box" (raised after "I I don't have a red box.") / "Which nicknames did Ryan actually use this morning, and did he mean them as a set he's building or each one made on the spot?" (held 103 h) / "Is the typing burst a form or a search box, given the mouse comes back inside a minute each time?" (held 77 h) |

By faculty (the whole split is in `counts.json`, `bin_by_faculty`): **inner life WONDER** 71 of 100 answerable, 18 near-duplicate; **inner life IDEA** 28 of 31 system words, every one for the ` | <moment>` routing text left in its name; **loom** 33 of 48 system words ("The robot's internal reflection ... the human's ..."), 10 vague, 0 answerable; **reverie** 0 of 18 answerable; **preoccupation** 0 of 23 answerable; **notice** 49 of 66 vague and 17 near-duplicate, 0 answerable; **page cards** 0 of 26 answerable; **subconscious CONNECT** 57 of 84 answerable, 23 vague (a pose); **goals** 51 of 115 answerable, 47 near-duplicate (one goal's title repeated across its findings: 17 titles on 47 items, up to 6). **19 records were offered twice at once**, as a `topic` item and as a `curiosity` (asked-route) item: 19 of the 91 near-duplicates are the second item of such a record.

## 4. Before and after 654 (by the name's mint time: its record's `first_seen`, else the item's first create)

| bin | minted before (470) | after (79) |
|---|---|---|
| answerable | 165 (35.1 %) | 38 (48.1 %) |
| vague | 123 (26.2 %) | 15 (19.0 %) |
| system's words | 77 (16.4 %) | 10 (12.7 %) |
| near-duplicate | 76 (16.2 %) | 15 (19.0 %) |
| about itself | 24 (5.1 %) | 0 (0 %) |
| stale | 5 (1.1 %) | 1 (1.3 %) |

What 654 already fixed shows: no cut-off WONDER, NOTE or DETAIL line was minted after it (the four cut ones before it are retracted), and a raise met with a denial can now close as not his (once, 2026-11-28T18:40Z). Not fixed by it, and so open: the IDEA routing text in names (7 after), the loom's "the robot / the user" (1 after, loom ran 4 times), page-card templates on an id (1 after), poses as notices and connects, a record offered as two items, one goal title across its findings, and the reply judgement taking "nonsense" and "a pretty vague question" for answers. The after window is 49 h and 79 names; the shares are a direction, not a rate.

## 5. Where a name is written

| faculty | code path | what it is asked, quoted | what it writes from |
|---|---|---|---|
| inner life WONDER | `brain/src/brain/mind_loop/inner_life.py` frame; `route_effects.note_curiosity_outcome` writes `curiosity.<slug>` `question` | `"  WONDER <question>         something you want to find out"` | the pass's trigger and frame (his recent turns, the scene, `open_questions_block`: up to 12 open questions by key) |
| inner life IDEA | same frame; `inner_life._idea_topic` | `"  IDEA <subject> \| <moment> something to raise later, and when it fits"`; "Of these, the IDEA line is the one that reaches the person" | a new topic is minted from `line[:500]`, the WHOLE line with its ` \| <moment>` and "next time ..." text; only a join uses `idea_thought(subject, line)` |
| loom | `mind/src/mind/loom.py` `SYSTEM`; `residents.arm_curiosity(question=realization)` | "Answer with ONE realization in a sentence, the ids of the beats it rests on, and up to four watch terms" | "numbered beats: moments the robot marked and things the people here said or did" |
| reverie | `mind/src/mind/reverie.py` `SYSTEM` | "Let one of them open outward -- what it reminds you of, what it might become, what you would want to notice next time. Answer with ONE such thought in a sentence" | the same beats |
| preoccupation | `mind/src/mind/preoccupation.py` `SYSTEM` | "answer with ONE thing that is still unresolved -- a concern, in a sentence of at most {CONCERN_CHARS} characters" | beats, "and how it has been feeling" |
| subconscious CONNECT, WONDER | `prompts/subconscious.md`; `mind/attention.connect_item(subject=words)`; `curiosity.add(t.thought, origin="subconscious")` | `"thought": "<at most 14 words, naming the concrete thing>"`; connect: "what just happened meets a line in WHAT YOU WANT NOW, by its id"; wonder: "you do not know something you could find out, about something concrete in front of you" | EVENTS, ROOM, HERE, HE SAID, WHAT YOU WANT NOW, YOUR DAY SO FAR, ME |
| notice | `brain/src/brain/mind_loop/notice.py:offer_notice`, `agenda.Item(subject=text, origin="notice")` | nothing: "The SUBJECT is the scene's own words" | the perception `sev_event` caption |
| page cards | `mind/src/mind/page_cards.py:question_for` | `f"About {page.get('name')}: {said}"`, `f"To ask him about {page.get('name')}: {said}"` | the page's name (an id for some pages) and one `missing` or `unsure` line |
| seen_activity | `mind/src/mind/seen_activity.py` `DOING_QUESTION` | `"{subject} was {doing} for the first time I've seen. What was that about?"` | the people record's name and the activity label |
| goals | `mind/src/mind/goals.py:finding_item`, `_focus_items` | `subject=f"found {finding['n']} {title}"`, why `f"you looked something up for {title} and want to tell him what you found"`; focus: the goal id | the title from the nightly pass (`NIGHTLY_SCHEMA` `new[].title`, required with `cites` and `next_step`); words at the act from the finding by `store_key` |
| topic, asked question | `mind/src/mind/topics.py:agenda_items`, `mind/src/mind/pursuit.py:agenda_items` | `subject=key` (the record's store key) | at the act `residents.note_for_key` -> the record's `question` plus details (`topics.with_details`) |
| night note, ritual | `mind/src/mind/correspond.py` `SUBJECT = "overnight note"`; `rituals.agenda_items` `subject=` the ritual id | fixed | the night's gather; the ritual row |

## Proposals (not builds)

None is a counter, timer or cap; none stops a proactive question or thinking on what he cannot answer (decision 256); none makes the inner voice propose an action.

1. **IDEA (system's words, 28 of 31).** Path `inner_life._idea_topic`. The new topic's question is written from the subject alone, the words `idea_thought` already picks for a join, and the ` | <moment>` and "next time ..." text is kept as the item's moment and why; the frame asks for the subject "as you would say it to him".
2. **Loom, reverie, preoccupation (system's words 44, about itself 16, 0 of 89 answerable).** Paths `loom.SYSTEM`, `reverie.SYSTEM`, `preoccupation.SYSTEM` and the beats they are shown. Show the beats with people by name and the robot's own as "I", and ask for the sentence in the robot's voice about him or the room, in words it could say to him; a thought about its own workings stays a thought (it is still minted), asked in first person.
3. **Page cards (vague 16, system's words 7, of 26).** Path `page_cards.question_for`. The template is shown the page's display name, never its id, and the page writer is asked for each gap as one question to him rather than a statement of what is not known.
4. **Notices and CONNECT poses (vague 72, near-duplicate 20).** Paths `notice.offer_notice`, `prompts/subconscious.md`. The notice item carries, beside the caption, what made it new (its nearest earlier line and how far it is) so the words are asked for what is new, not the motion; the subconscious is shown its own BAD example for a connect, as it already is for a notice ("he eats cereal while wearing headphones").
5. **One record, two items; one goal title, many findings (near-duplicate 66 of 91).** Paths `pursuit.agenda_items` with `topics.agenda_items`, and `goals.finding_item`. The decider is shown one entry per record (the asked route and the worked topic as one want), and a finding item is named by what was found, in the step pass's own sentence for him, not by "found N <title>"; this would also have kept 4 goal raises on their subject.
6. **Half-heard words (vague: 10 of the 14 raises he refused rest on a phrase he did not say or a thing that is not there).** Paths: the goals nightly prompt (`his_turns`) and the inner-life frame. Show his quoted words with the transcript's machine-heard mark where they are quoted to the minting faculty, and ask that a goal or question resting on a phrase it cannot place be worded as checking the phrase ("did you say ...?"), not as knowing it.

Also for planning, not a name proposal: the reply judgement (`cooling.settle`, `declined`) recorded 13 refusals as answers; and the curiosity budgets archived 36 records with their items by count.

## Stop: for Ryan's reading

**Ten best, verbatim:** (1) "Which Enterprise is the Aztec one he's calling his favorite — the refit with the stubby nacelles I could see, or the long-nacelle original-series one? He said both with the same warmth and my looks only found a small red-striped ship." (2) "Is the sealed Dragon Age Origins a new purchase, a reissue he picked up, or something he already owned and never opened?" (3) "If the shelf model is the ISS in 1/144, does he have other Revell space kits built and on that shelf, i.e. is it a collection or one build?" (4) "Who asked for the Fix You recording — a voice teacher, a class, or something of his own he's working through?" (5) "Is the used Audi TT he's watching videos about an actual plan, or late-night window shopping?" (6) "Does Ryan actually play the guitar on the office wall, or is it decoration? It has strings and frets, but in five weeks I have never once seen or heard it played, and it leans against the wall unmounted rather than hanging on a hanger." (7) "What is the CRT monitor on his desk showing — a retro machine he still runs, an emulator, or an old terminal he keeps for something specific?" (8) "Which sleeves does he actually want instead, once the matte ones are off?" (9) "When he asks "anything you want to talk about, robot", what would he actually rather hear: something of my own, or another read of his own afternoon?" (10) "he offers to paint me at an owl workshop"

**Ten worst, verbatim:** (1) "Whether the recall tool's" (2) "For T?" (3) "rubs eye" (4) "the sleeves, and whose air they sit in | next" (5) "To ask him about speaker_1: I do not know their role or relationship to me." (6) "About my_curiosity: The specific content of the graphics (whether they are photos, art, or animations)." (7) "The robot's internal observation of the subject's posture shifting from active work to a 'reading' or 'dozing' state at the desk is mirrored by the subject's own playful, fragmented speech about being 'itchy' and the robot's own cyclical rest patterns." (8) "I cannot identify the person in the next room despite being told it is Allison, highlighting my persistent visual limitations." (9) "the red box on his desk this morning | next time he's back at the desk and it's in view, ask what it was rather than describing it" (10) "finding of goal: explore ryan's definition of my inner life" (six items, stored as "found N explore ryan s definition of my inner li")

It stops here: the twenty names and the six proposals are his to read. Nothing was retracted, merged or rewritten.
