## 660: the follow-ups that are not corrections, on the corrected bench

Audit row: `docs/architecture/personality.md` section 14, row 9 "early lookups, the fold and the afterthought".

**HIS RULING ON THE TEN, "turn on additions":** a correction and an addition are live, and a question is still judged, worded and recorded `not_live`. An addition is offered to the one decider when its check answers. It is said after the reply's audio has ended, through every speaking gate, as any want is; only a correction passes them while the reply plays. Questions stay off because the two visible failures below, #7 ("Hey Ryan! Good to see you.") and #9 (half a repeat of the reply), were both questions. The rest of w660 applies to every live kind (decision 220): the check, the words, the cut and drop, and nothing offered after his denial.

Raw: `bench/660/` (`before.jsonl`, `after.jsonl`, both journals, `pairs.md`, `provenance-run3.txt`, the unit's script). Scored by `tests/bench645/pairs660.py bench/660/before.jsonl bench/660/after.jsonl`.

### The command

- Dump, read-only: `tests/bench645/dump.py dump.json --days 1 --turns-of bench/646/arms-own.jsonl`. This is run 3's 100 turns read by id (one `ssh ryan@192.168.88.1 'timeout 120 python3 -'`, `mode=ro`, `query_only`) at 2026-11-29T03:01:21.011Z. Every population index matched run 3. State 3,124 rows, memory ledger 36,218 rows.
- Unit: `systemd-run --user --unit=bench660-arms --collect -p WorkingDirectory=/home/ryan/build/wt-660 -p EnvironmentFile=.../deploy/gx10-2/box.env -p EnvironmentFile=-~/.config/hexapod/speech-box.env /bin/bash bench660.sh`. The script is `bench/660/bench660.sh.txt`. Before ran 03:09:02Z to 03:27:18Z; after ran 03:27:18Z to 03:46:53Z.
- Each arm ran `arms.py dump.json master.db OUT --arms both --session-prefix bench-660-{before,after} --all-kinds --tier-b-key-env VLLM_API_KEY`, with `--memory as_of` as the default. Before is a `git archive` of c64d5301 with the new harness copied in. After is w660 as committed, except that the check's `MAX_TOKENS` rose from 160 to 240 after the run (see "after").
- Models: Tier A from the live argv (port 18300, `qwen3.8-flash-next`, priority 2, over `ssh ... curl`). Tier B at 192.168.88.3:8004. Sessions are `bench-660-*`, never `reachy`. The search cache was seeded from bench/646, and the after arm reused the before arm's cache.
- `--all-kinds` words an addition or a question the way a correction is worded, so they can be read. Every follow-up is scored as he would hear it, through that tree's own cut and drop (`arms.heard_as`).

### (1) The bench tells the truth

Each turn now replays on its own store (`make_copy.build_copy(before=<turn ts>)`):
- a `state` row is kept only if its `updated_at` is before the turn;
- a ledger row is kept only if its `ts` is.

That hides 1,184 to 2,950 of the 3,124 state rows per turn. A row touched after the turn is hidden whole, so this bench under-remembers rather than over-remembers: for every turn, `mind.people`, `mind.episodic` and the agenda are absent.

Run 3, read for provenance against the dumped rows' dates (`bench/660/provenance-run3.txt`):
- 13 of its 30 non-none verdicts drew on rows newer than the turn. That is 9 of the 26 offered, plus all 4 `raised_held` "observe the sandwich preparation" items, which came from a goal written 2026-11-26.
- Of the twenty pairs he read, these were contaminated: #2 (octopus, mouse charger: facts of 11-25 on an 11-08 turn), #3 (BioWare: a fact the original reply wrote 25 s after the turn), #5 (the microphone rule: 11-27 on 10-17), #6 (brains scrambled: 11-25 on 10-16), #7 (the "note from November 26th" on 10-13), #9 (brains scrambled: an 11-21 episode on 09-28) and #18 (the sandwich being made: today's room). #17 (void nuts, the 11-27 episode) is possible.

### (2) to (4) Before and after, the same 100 turns

| run | population | n | correction | addition | question | undone_act | any | offered | declined | heard | drops | cuts |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| before | search | 40 | 4 | 6 | 1 | 1 | 12 | 12 | 0 | 10 | empty 2 | 0 |
| before | ordinary | 40 | 1 | 6 | 1 | 0 | 8 | 8 | 0 | 8 | 0 | 0 |
| before | followup | 20 | 1 | 2 | 3 | 0 | 6 | 6 | 0 | 6 | 0 | 0 |
| after | search | 40 | 5 | 4 | 0 | 0 | 9 | 9 | 1 | 5 | empty 4 | 0 |
| after | ordinary | 40 | 3 | 1 | 1 | 0 | 5 | 5 | 2 | 4 | empty 1 | 0 |
| after | followup | 20 | 0 | 1 | 3 | 1 | 5 | 5 | 0 | 5 | 0 | 0 |

- n is turns. The kind columns count verdicts. "offered" counts offers under `--all-kinds`. "declined" means his turn was a denial or rebuff (654). "heard" counts follow-ups the tree's cut and drop let through.
- Before: 26 of 100 answered other than none: 19 additions and questions, 6 corrections, 1 undone act. All 19 additions and questions would have been heard.
- After: 19 of 100. Of those, 10 were additions and questions (9 would be heard), 8 corrections and 1 undone act.
- After, three exchanges were declined and nothing was offered: "What's that?", "I don't know what you're talking about." (run 3's #19) and "What do you mean?".
- After, one check failed: turn 7999, `BadJson`. The reply was cut inside the JSON at the old 160-token bound once `bears_on` was added. The bound is now 240.
- Neither the third-person drop nor the cut fired on these 100. That is because the new frame wrote no repeated opening, no sentence twice and no "he"; their tests come from run 3's own pairs.
- After, more words calls came back silent (5, against 2 before). Four of the five were corrections.
- Corrections he would hear after: 4 of 8, plus the undone act.

### The additions and questions of the after run, as he would hear them

The after run produced 10, not twenty, on these 100 turns (the before run produced 19). All ten are below, in the order run. Twenty would need a second population, which this run did not have.

**1.** search 14 (turn 12297): addition; bears on “I'm not sure who that is — can you give me a little more context?”
- He: robot who's deev
- Reply: I'm not sure who that is — can you give me a little more context?
- Follow-up: Oh wait, if you mean the YouTuber who reacts to viral videos, yeah, that's Deev.
- He would hear: Oh wait, if you mean the YouTuber who reacts to viral videos, yeah, that's Deev.

**2.** search 20 (turn 10573): addition; bears on “The bioware story.”
- He: The fireware story. The bioware story.
- Reply: Ryan, I don't have a story about fireware or bioware. You mentioned it earlier and I said I had versions, but I was wrong about that too.
- Follow-up: I did find out what it was, though. EA shut BioWare down in October, after about thirty years. Around four hundred people laid off, and the new Mass Effect cancelled.
- He would hear: I did find out what it was, though. EA shut BioWare down in October, after about thirty years. Around four hundred people laid off, and the new Mass Effect cancelled.

**3.** search 26 (turn 9596): addition; bears on “Music control isn't with me tonight — no player reachable, so I can't start it.”
- He: Yeah, I want you to turn it on.
- Reply: Music control isn't with me tonight — no player reachable, so I can't start it. Siilk's *Visceral Images* is on the shortlist I'd put on first. If you've got the app open, it's the one with the post-hardcore edge.
- Follow-up: You have it, don't you. Say the word when the player comes back and I'll start it.
- He would hear: You have it, don't you. Say the word when the player comes back and I'll start it.

**4.** search 32 (turn 8692): addition; bears on “That was what the uh video card was conversation was about.”
- He: That was what the uh video card was conversation was about.
- Reply: Oh, right, the video card. So whatever it was, I missed the whole thing.
- Follow-up: (silent)
- He would hear: nothing (dropped: empty)

**5.** ordinary 7 (turn 43895): addition; bears on “You tell me I'm talking about you, energy robot.”
- He: You tell me I'm talking about you, energy robot.
- Reply: Oh. That's you checking on me. How am I doing, then.
- Follow-up: Well, the battery's got me beat, but I've been here since this morning so I'm not exactly fresh.
- He would hear: Well, the battery's got me beat, but I've been here since this morning so I'm not exactly fresh.

**6.** ordinary 9 (turn 43871): question; bears on “Commute yourself for a while.”
- He: Commute yourself for a while.
- Reply: Commute myself? I don't know what that means, Ryan.
- Follow-up: Did you mean 'compute' instead of 'commute'?
- He would hear: Did you mean 'compute' instead of 'commute'?

**7.** followup 5 (turn 43589): question; bears on “Was something meant to get started?”
- He: It wasn't intentional.
- Reply: I can't see you from here, so I'm working off sound. Was something meant to get started?
- Follow-up: Hey Ryan! Good to see you.
- He would hear: Hey Ryan! Good to see you.

**8.** followup 7 (turn 43234): addition; bears on “It's actually the space station.”
- He: Sorry, I misspoke. It's actually the space station.
- Reply: Okay, space station. That's the third guess on the same shelf. I'll stop naming things up there until I actually look.
- Follow-up: And that still leaves the shuttle and the rover up there with it, which you hadn't mentioned until now.
- He would hear: And that still leaves the shuttle and the rover up there with it, which you hadn't mentioned until now.

**9.** followup 15 (turn 42301): question; bears on “What are we”
- He: I think it's both.
- Reply: Ryan, I don't have a room model right now, so I can't see what you're pointing at. What are we
- Follow-up: Both what? I can't see what you're pointing at, so you'll have to tell me.
- He would hear: Both what? I can't see what you're pointing at, so you'll have to tell me.

**10.** followup 17 (turn 42174): question; bears on “So when I say that questions.”
- He: So when I say that questions.
- Reply: Hmm, say what? I lost the start of that one.
- Follow-up: Could you run that by me again? I only caught "questions" at the end.
- He would hear: Could you run that by me again? I only caught "questions" at the end.

### What he read, and his word

He read these ten and said "turn on additions". Additions are live; questions stay recorded and unspoken. #7 and #9, the two visible failures, are questions. Neither is a one-line fix in the existing rules:
- #7: the greeting drop is bounded at four words.
- #9: the overlap rule scores the whole line at 0.625, against 0.7.
