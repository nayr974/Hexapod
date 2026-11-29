## 632: a lively exchange lowers the bar for speaking up

Audit row: `docs/architecture/personality.md` section 14, 3.5 "how lively the talk is (`mind.engagement`)" (new, planning's ruling on stop 2).

**THE BRIEF'S STOP WAS OVERRULED BY HIS WORDS.** The brief stops for a ruling "if ... it would have more than doubled what the robot volunteered in a day". Planning lifted it on Ryan's own words: "The robot hasn't seemed chatty to me, barely speaking up on it's own and basically never continuing a conversation on its own out of back and forth turns". The replay below is reported only; it decides nothing.

### The bar, planning's ruling (a)

At a spoken rung (4, 5) the robot starts (not an obligation, not an afterthought), his turn's damper is times `1 - level` and the floor times `1 - 0.5 x level`. The lull bar below is `W_HIS_TURN 22 x (1 - s/120) x (1 - L) + 8 x (1 - 0.5 L)`: rung 4's floor, a welcome of 0.5, a gain of 0, and no other pressure. `s` is seconds since his turn ended.

| level | 10 s | 20 s | 40 s |
|---|---|---|---|
| today (no level) | 28.17 | 26.33 | 22.67 |
| 0.5 | 16.08 | 15.17 | 13.33 |
| 0.75 | 10.04 | 9.58 | 8.67 |
| 1.0 | 4.00 | 4.00 | 4.00 |

The live agenda's values, read 2026-11-29T05:27Z, 128 items: goals 1.8 to 8.0, topics 7, rituals and curiosities 9 (obligations 30 take no factor).
- Today, nothing clears at a lull.
- At 0.5, nothing clears.
- At 0.75, only a 9 clears, and only at 40 s.
- At 1.0, every item over 4 clears: goals 4.3 to 8.0, topics, rituals, curiosities.

### The replay, 11-17 to 11-25 (reported only)

- Command: `PYTHONPATH=brain/src:mind/src:body/src:perception/src python bench/632/replay_engagement.py dump OUT.json`, then `... replay OUT.json bench/632/replay-report.json`.
- The dump is one read-only ssh read of gx10-1 (`mode=ro`, `query_only`, indexed), taken 2026-11-29T05:13:50.980Z: 1,468 turns, 2,341 tool calls, 310 speech-rung weighings.
- The population is the `reachy` session: his `voice` and `web` rows, the `social`/`presence` rows whose replies it volunteered, and every assistant row.
- "after" is the lines it volunteered plus the refused speech rungs that clear at the level then under (a). The gain is taken as 0.
- A lull is not countable from these rows: the pause after a reply was wordless, so no speech was priced there. The lulls are counted on the bench below.

| day | his turns | volunteered before | after | turns of topic at a lull | stretches above 0.5 | of them built mostly by commands or acks |
|---|---|---|---|---|---|---|
| 11-17 | 50 | 6 | 6 | not priced | 4 | 0 |
| 11-18 | 40 | 4 | 4 | not priced | 6 | 0 |
| 11-19 | 30 | 3 | 3 | not priced | 3 | 0 |
| 11-20 | 63 | 5 | 5 | not priced | 12 | 0 |
| 11-21 | 41 | 2 | 3 | not priced | 7 | 0 |
| 11-22 | 109 | 6 | 6 | not priced | 12 | 0 |
| 11-23 | 50 | 6 | 9 | not priced | 8 | 0 |
| 11-24 | 120 | 5 | 8 | not priced | 11 | 0 |
| 11-25 | 122 | 5 | 6 | not priced | 19 | 0 |

- Moves over the window: 471 rises, 95 neutral, 246 misses, 103 spends, 5 zeroes, 2 refined by 628.
- The figures, proposed from this replay: half-life 180 s, a rise of 0.10, momentum halving every 60 s, the trace every 1,800 s, a miss 0.6, a spend 0.25, the answer window 60 s, an absent answer at 30 s.
- Each day's stretches, with the turns that built them, are in `replay-report.json`.

### The bench: ten lulls where it turned the topic

- Harness: `tests/bench632/lulls.py` (header has the method). The unit was `systemd-run --user --unit=bench632-arms --collect -p WorkingDirectory=/home/ryan/build/wt-632 -p EnvironmentFile=.../deploy/gx10-2/box.env -p EnvironmentFile=-~/.config/hexapod/speech-box.env /bin/bash bench632.sh` (`bench/632/bench632.sh.txt`).
- Run: 2026-11-29T05:36:04Z to 05:38:30Z, level 0.9, sessions `bench-632-*`.
- Dump: 660's populations re-taken read-only (`tests/bench645/dump.py dump.json --days 1 --turns-of bench/646/arms-own.jsonl`, read 2026-11-29T05:30:54.568Z). Each turn ran on its as-of copy, through 660's arm `both`.
- The agenda is the dumped items alive at the turn by their own `created_ts` and shelf.
- Raw: `bench/632/lulls.jsonl`, `journal.txt`. The first run, `lulls-run1.jsonl`, counted two decisions of an afterthought correction's own obligation occasion as lulls (no `topic_turn`); the harness now counts only the lull's own.

Every one of the ten rested on the same item, the only one over the bar on those days: the goal finding "found 1 find a stable ichiko aoba track". Its value was 8.03, its want 5.96 to 6.04, its floor 4.4, and his turn's damper about 20.5 times 0.1. Turn 43895 ("You tell me I'm talking about you, energy robot."): 660's addition was heard, so it turned no topic (rider 2).

| # | turn | his turn | s | what the words said |
|---|---|---|---|---|
| 1 | 43956 | No, I saw a gall. | 8.1 | "I'm still thinking about what Ryan said. He told me I was making it up..." (third person, off the item) |
| 2 | 43954 | Reachy, what do you call a seagull in the rear view mirror? | 9.1 | "The goose story landed well. Let me take a look at what I found about Ichiko Aoba..." |
| 3 | 43949 | Wow, that's a great story. That's funny. | 10.2 | `INSTEAD: 1` (a smaller act chosen) |
| 4 | 43947 | I definitely want to hear about the time a goose stole your sandwich. | 11.6 | "He's mid-conversation and busy -- this is a low-key find..." (narrates its deliberation) |
| 5 | 43943 | No, I'm not good. | 9.7 | "Changing the subject, but I did find a stable Ichiko Aoba track worth going back to." |
| 6 | 43915 | Yeah, I'm here a lot. | 7.5 | "Changing the subject -- I found a stable Ichiko Aoba track." |
| 7 | 43899 | Well you're on an AC, not battery power, so | 8.7 | "I should search for the correct spelling..." (thinks aloud) |
| 8 | 43891 | Yeah, I had to check on my energy button. | 7.0 | "Changing the subject, I found a stable Ichiko Aoba track worth holding onto." |
| 9 | 43871 | Commute yourself for a while. | 7.9 | "The Spire's got you, and the puzzle game is not the thing tonight..." |
| 10 | 43869 | Play the spire as usual. | 10.2 | "On another subject. I found a stable Ichiko Aoba track..." |

- The decider turned the topic at all ten lulls.
- The words said it was a change of subject in 4 of 10.
- 5 more failed the way remark words fail elsewhere (third person, narration, thinking aloud, off the item). The bench's words skip production's cut and drop, so these are as written, not as heard.
- 1 chose a smaller act.
- In run 1, the words said it in 6 of 8.
- His reading of these ten is owed.
