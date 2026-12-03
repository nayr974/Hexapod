# 761, the owed reads (read-only)

Read on gx10-1 against `file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro` and
`~/.local/state/hexapod/log/brain.log{,.1}`, box clock 2026-12-03T03:05:54Z to 03:12:08Z (each
output's first line). Every query is a script under `bench/761/q_*.py`, run as
`ssh ryan@192.168.88.1 python3 - < bench/761/q_X.py`; its output sits beside it. Ledger reads
are bounded by a min id found by bisection on `ts` (725 live 12-01T11:27:00Z is id 8062067; the
others in `late.txt`). His population: `turns.session_id='reachy' AND source IN ('voice','web')`;
no bench session was read. Nothing written on gx10-1; nothing restarted; no request to the robot.
Each landing is on origin/main (`git merge-base --is-ancestor`, after a fetch at d49fc9185).

BLIND windows (perception ingest-only): B1 20:52:27–21:41:14Z, B2 23:52:03–00:46:10Z, B3
00:46:10–01:06:46Z. A row inside one is marked [B1]/[B2]/[B3].

## The table

| landing (live) | status | first instance, quoted | how he took it |
|---|---|---|---|
| 718 (12-02 00:42:25Z) reply length | measured | median 21 words before (n 316, 11-29 00:42 to 12-02 00:42), 11 after (n 94) | n/a |
| 718 rest refusals | no instance yet | `rest` called 0 times since 718 (once since 11-29: 11-30 08:15, ok) | n/a |
| 718 remember_fact | live | ledger 8248658 14:57:07Z: "Ryan has never seen Michael Caine on stage, and only knows him from films." (stated, told) | it is his words: "Only on film..." / "Never saw him on stage." |
| 725/c/d closes by his answer | live, some wrong | ledger 8068617 12-01 16:04:32Z, turn 48036 "Yeah, I thought you were stuck there forever." closed `when-he-asks-me-three-times...` | 33 closed in 30 judgements; 6 plainly wrong (below) |
| 726 camera-only items, door | NOT RECORDED | the door is kept only on the in-memory item (`worth.door`); no row or log line carries it | see the camera lines below |
| 726b/726c | live | 18:05:39Z (turn 50235) "Hey, one small thing — you mentioned your window being partly open, but the office blinds are drawn shut, so I can't actually see it. Is it cracked?" | taken up: "Well the window's not cracked, but the window is open behind the blinds." |
| 727 re-requests | one check, a miss | ledger 8353218 12-03 00:06:20Z [B2]: `asked_again` outcome "miss", question "What can you use?" | n/a |
| 728 lines by form | live, heard | 02:57:11Z (turn 48811) "...I never found where you actually said leave a comment, not a review. Did I make that part up?" | brushed off: "None of that was for you, Robot." |
| 730 FOUND | no instance yet | `mind.found` entries [] ; 0 `agenda.created` origin found | n/a |
| 730 FEED | made, never spoken | ledger 8246870 14:49:06Z `agenda.created` origin feed, ref ed10f85f385c9a91; 24 feed entries, 0 told | no line |
| 730 FOLLOW-UPS | made, not yet spoken | ledger 8359351 12-03 01:16:52Z `agenda.created` origin followup (the calendar's ended "Work" event); nightly not yet run | no line |
| 733 (an unplaced ask; built on its line) | live | 20:07:09Z, his "I wasn't testing mics Friday" answered on its own line: "Then I had that wrong. What were you actually doing Friday?" | denied (the line) |
| 733b | live, unanswered | 12-03 01:14:07Z (turn 50875) "Hey Ryan, I've been thinking about how you've been playing Slay the Spire with Allison almost every night." | no reply (next voice turn 02:53:31Z) |
| 734 pages started | no instance yet | 0 `page.filed` since 19:35:57Z; the only new page is the repair's `jon-funk` (8312505, 19:35:53Z) | n/a |
| 738 replay first pass | live | 8343078 22:55:00Z `{"outcome": "new", "seen": 1, "felt": -0.8, "residue": -0.12, "cursor": 50639}` | n/a |
| 738 held / paused | live | 8355520 01:06:50Z held `{"outcome": "cancelled", "what": "mull", "lost": ["mind.goal_step"], "trigger": "act"}`; 8355522 01:06:50Z paused `aborted_for_voice` at `look` | n/a |
| 738 cites | live | 8356842 01:10:17Z `note_curiosity` "Which room is the 3D printer in, since it isn't the office?" cites run rc4c453b9e9b7 + 5 tool_call rows | n/a |
| 739 beliefs held | live | 8359325 12-03 01:16:48Z "in the evening, someone arrives" (6 held since, 0 broken) | n/a |
| 741 unfounded_premise | no instance yet | 0 rows with reason or unspeakable `unfounded_premise` since 00:46:09Z | n/a |
| 741 line on seen/heard/thought | no instance yet | one line since 741 (01:14:07Z above); its note rests on his told report of Nov 22 | no reply |
| 740 first-person inner line | live, not spoken | 8380542 02:56:24Z loom: "I realized that his declaration of being 'happy' and done with food stands in quiet contrast to the earlier, unresolved tension about my voice recognition test with Alec." | no line spoken since 740 |
| 740 machinery realisation kept | live | 8382275 03:04:45Z preoccupation, about "its machinery", why "a realisation about my machinery stays private": "I misheard or mis-transcribed Ryan's words about food preferences, creating a loop of clarification that he had already closed." | n/a |
| 740 cold ask's price | no instance yet | 0 rows naming `cold_ask` since 02:26:59Z (`q_740b.py`); the item's price terms are not written to any row | n/a |

## Every unprompted line spoken since 726 (12-01 23:47:04Z)

`q_spoken.py` (`spoken.txt`): `social.act` with an origin and outcome spoken; the line is the
spoken assistant turn within 90 s; his take is his next voice/web turn. 16 lines; none inside a
blind window.

| # | turn, UTC | origin | form | the line (abridged) | his next turn | took |
|---|---|---|---|---|---|---|
| 1 | 48463 12-02 01:24:20 | topic (notice) | ask | "When you came back a bit ago, was that stack of paper you opened the bank's mail...?" | 02:53:20, unrelated | no reply |
| 2 | 48811 02:57:11 | topic | ask | "...Did I make that part up?" | "None of that was for you, Robot." | brushed off |
| 3 | 48825 03:22:16 | curiosity | ask | "do you run the office warmer than the other rooms?" | "No, it's usually cooler in the other rooms 'cause I have my window partly open." | taken up |
| 4 | 48854 03:58:57 | connect | tell | "I've been thinking about that boss that got you..." | 14:43:04, unrelated | no reply |
| 5 | 48887 14:42:46 | intention | ask | "Morning. Your briefing came in at 6:20 — want me to read it?" | "Okay, robot." | taken up |
| 6 | 48904 14:47:15 | night | tell | "...the cucumber and blue cheese dressing is on the list now..." | "It was pretty tasty, ro robot." | taken up |
| 7 | 48923 14:56:31 | curiosity | ask | "Did you ever see Michael Caine on stage, or just on film?" | "Only on film. I don't even remember what films he was in." | taken up |
| 8 | 48941 15:03:28 | topic | tell | "Hey, I did finish that Jon Funk thing..." | "I don't know why you were looking. That's my coworker." | brushed off |
| 9 | 48955 15:11:14 | curiosity | ask | "...a print job labeled "designed for C"... Who's C?" | "I literally have no idea what you're talking about." | denied |
| 10 | 48964 15:18:38 | topic | tell | "...There's only ever been one Allison here..." | 18:02:03 "Robot." | no reply |
| 11 | 48972 15:42:27 | topic | ask | "...I think it was "oranges"... Does that ring a bell?" | 18:02:17 "Had your volume down. I didn't hear you..." | no reply (unheard) |
| 12 | 50235 18:05:39 | goal (camera) | ask | the blinds line, in the table | "Well the window's not cracked, but the window is open behind the blinds." | taken up |
| 13 | 50256 18:30:04 | topic | ask | "...names came through my ears all mangled... Were those real people on the call...?" | "Those were not real people, no." | taken up |
| 14 | 50273 18:42:23 | topic | tell | "...When you've called some of my observations trivial, that wasn't the same conversation..." | "Let me ask you a question. Is it interesting if I touch my nose?" | taken up |
| 15 | 50618 20:06:46 | curiosity (inner life) | ask | "You were testing mics Friday. Is the boom mic giving you trouble again, or was that just a cleaning?" | "I wasn't testing mics Friday" (web) | denied |
| 16 | 50875 12-03 01:14:07 | topic | tell | the Spire line, in the table | 02:53:31, unrelated | no reply |

728 (since 01:40:40Z, lines 2 to 16, 15 lines; form = a "?" in the spoken text): ASKED 9 (taken
up 5, brushed off 1, denied 2, no reply 1); TOLD 6 (taken up 2, brushed off 1, no reply 3).
Unprompted lines that reached words and were refused or dropped since 12-01 11:27Z are in
`acts.txt` / `l4.txt` (refusal reasons: `pressure` 43, `speaking` 5, `run_in_flight` 2,
`unsupported_recount` 2, `third_person` 1, `off_item` 1).

## Notes by landing

718. Reply length is his-turn-then-spoken-reply (`q_718.py`, Q4). The halving from 21 to 11 words
is wider than 718's bench (+3 at the median) and overlaps 728, 733 and 733b, so it is not 718's
alone. `remember_fact` a day (by `session_id`): reachy 12-01 4, 12-02 1, 12-03 0; reachy-iv 30,
21, 4 (12-03 to 03:11Z).

725/c/d. `q_725_734.py`: 180 `curiosity.answered` judgements since 12-01 11:27Z (175 judged, 3
failed, 2 unstated); 30 closed something, 33 rows closed (31 on his answer, 2 as "the same
question"), 1 settled; by day 12, 14, 4. The week before was not read. PLAINLY WRONG CLOSES (his
words do not answer the row):
- 14:43:57Z "Okay, robot." (yes to the briefing) closed `you-told-me-to-go-for-it-and-i-talked-y...`;
- 18:02:26Z "Had your volume down. I didn't hear you if you asked it what orange is." closed
  `about-orion-did-you-mean-oranges...`;
- 12-03 00:03:23Z [B2] "It's the same hand for Jackson County, just so you know, it's the same
  integration." (his work call) closed `new-run-or-something-else`;
- 00:04:05Z [B2] "I'm like, is it over a thousand arguments yet?" (the call) closed
  `you-sounded-like-you-were-having-fun...`;
- 00:07:39Z [B2] "No." (the call) closed `does-that-ring-a-bell`, the oranges line he never heard;
- 00:57:33Z [B3] "Well, Alec is one of my coworkers..." closed
  `and-i-m-still-stuck-on-that-guitar-thing...`.
Doubtful: 22:22:53Z "How would I know?" closed a reverie row; 18:43:34Z his own question about
his nose closed on his statement. Four of the six wrong ones are in a blind window, on fragments
of his work call stored as voice.

726. No row or log line names a door (`q_strings.py`: `"door"` appears once, unrelated;
`q_agenda_state.py`: no state row holds the agenda). Camera-grounded lines spoken after 726: #1
(a notice, before 726b's 04:14:44Z: no reply), #12 (camera tool result joined to his told words:
taken up), #15 (an inner-life question from seeing the mic off its arm, `note_curiosity` 8309731;
its spoken "You were testing mics Friday" is in no ground: denied).

727. One `asked_again` row since 23:47:04Z (`q_samples.py`). Not a re-ask, but read beside it: at
01:13:51Z a topic offered "Did you say 'slight spire' or 'Slay the Spire'?", a question the robot
itself answered at 03:58:42Z ("Slay the Spire, yeah.") and 725 closed at 03:58:47Z; it was refused
only because he was speaking (`l4.txt`, reason `speaking`).

730. FOUND: six URL-bearing rows since 08:39:04Z, all DETAILs from `quiet_pressure`, `briefing`
or `scene_change` passes, none a RESOLVE or an after-talk detail, so none qualifies
(`r730b.txt`). FEED: 162 `feed_item` and 24 `feed_story` rows; one item made, never raised,
expired or spoken; every entry's `value` 2.4. FOLLOW-UPS: one item from the calendar, due
00:30:00Z, made 01:16:52Z, `told_at` null; `nights` {} (the first nightly call has not run).

733/733b. 733 (A): no refusal row exists for an unplaced phrase, so no instance can be read. 733
(B): the 20:07:09Z reply in the table. 733b: one own line since (#16), unanswered.

734. Since 19:35:57Z: 11 `curiosity.finding`, 9 `interests.fed`, 111 `page.unfiled`, 0
`page.filed` (last 8312514, 19:35:53Z, the repair).

738. 10 replay passes since 22:49:11Z (2 of them [B2]), each `outcome` "new", `seen` 1, no words
on the row. 4 held (3 `held`, 1 `cancelled`), 4 paused, all `aborted_for_voice`. The first held
and paused rows are 4 s after the 01:06:46Z restore. Mull rows carry no cite field (24 since); the
cites stamp is on `note_curiosity` (2 rows, both from inner-life passes, `reachy-iv`).
`social.own_line.*`: none since 738 (no line answered since); its repair 8341983 flagged 8
denied, 23 unanswered, 1 told.

739. Live from 23:52:03Z, perception blind until 01:06:46Z; the first held came 10 min after the
restore. Six held, all evening: arrives, desk, leaves (two framings each).

741. Live inside B3. The one line since (#16) was spoken 54 s after three overheard turns of his
about Slay the Spire 2 (turns 50861 to 50868, 01:12:28 to 01:13:19Z); its note held one told
report (Nov 22), and "almost every night" is in no ground. It was not refused.

740. Since 02:26:59Z: 11 reflective passes. Loom 8380542 is about him, armed, its words to him
"Does the happiness mean you're actually satisfied with just sausages?", not spoken. Reverie
8380685 is about itself ("I am learning to trust the silence of his stomach..."), not kept: "the
line to him is over its word limit". No unprompted line has been spoken since 740.

## Not read

735's first-night pairs and the nightly end (09:30Z, not yet); 702f; the week-before baseline for
725; the doors (not recorded anywhere).
