# 645: a lookup starts early and folds into the reply -- the bench arms

**Planning's ruling on these figures: the WEB fold lands as built; MEMORY is
not folded** -- the early memory lookup still runs, but its result goes to the
holding place only and rides his next same-subject turn's tail (run 2: two of
the five memory folds confused the reply). Ordinary turns are not slower (first
delta median 1,400.5 -> 1,372 ms, p90 2,841 -> 1,595); 0 of 40 search replies
contradicted their own result; with the web fold the first sentence after a
result came a median 5,646 ms after submit against 10,616 today (run 2). The
silent and placeholder endings (search 36; 0, 25, 28) and the two replies that
narrated the lookup are fixed in the commit, unmeasured. On the 40 ordinary
turns (run 1) the judgement started 1 web lookup in each 645 arm (`early`: kept,
wasted; `fold`: folded) and 8 and 7 memory lookups (store reads; refused in run
1); a wasted web lookup is one reply-path request that never waits and charges
yahoo's 6 s + up to 1.5 s gap, so it queues nothing and delays the next research
search by at most 7.5 s (`web.HostPacer.slot`).

Spec `docs/architecture/late-context-design-draft.md` section 10, the three arms
645 alone needs: `today` (no judgement), `early` (judgement and lookups, results
ride the tail or answer the model's own call, never folded), `fold` (645 as it
lands). Build: w645 (this commit's tree). Raw: `bench/645/`.
Audit row: `docs/architecture/personality.md` section 14, row 9 "early lookups and the fold".

## How it was run

- Turns, read-only from gx10-1's store at 2026-11-26T18:41:14Z:
  `tests/bench645/dump.py run/dump.json --days 120`. **The window was widened
  from 30 to 120 days**: the 30-day read (18:41:04Z) held only 16 search turns;
  120 days gave the spec's 40 (`make_copy.py` made the read-only copy). Populations: search 40, ordinary 40, follow-up 20;
  state 2,436 rows, ledger 31,890 rows. Tier A from the live argv: port 18300,
  `qwen3.8-flash-next`. The 19 MB dump is not committed.
- Arms: unit `bench645-arms` (`systemd-run --user --collect`, WorkingDirectory the
  worktree, the tier-b unit's EnvironmentFiles for the key), `arms.py run/dump.json
  run/master.db run/arms.jsonl --tier-b-key-env VLLM_API_KEY`; started
  18:53:40Z, finished 19:32:32Z (`bench/645/journal.txt`), 300 rows. Every turn on
  its own bench session `bench-645-<arm>-<population>-<i>`, never `reachy`; Tier
  A at priority 2 over `ssh ryan@192.168.88.1 curl`, Tier B at 192.168.88.3:8004.
- Score: `tests/bench645/score.py bench/645/arms.jsonl bench/645/pairs.txt`
  (`bench/645/score.txt`). Every figure below is from that output unless a line
  names its own command.

**What the bench cannot measure.** No voice: time to first AUDIO is not read;
the figures are the first delta and first sentence, the engine-side terms TTFA
is built on. The path is continuous (no `SpeechProgress`), not `first_clause_hold`.

## Time to first delta and first sentence (ms)

| arm | population | n | first delta median | p90 | first sentence median | p90 |
|---|---|---|---|---|---|---|
| today | ordinary | 40 | 1,400.5 | 2,841 | 2,159.5 | 3,971 |
| fold | ordinary | 40 | 1,372 | 1,595 | 2,132 | 3,060 |
| today | search | 40 | 1,461.5 | 3,051 | 2,993 | 4,400 |
| fold | search | 40 | 1,418 | 3,223 | 2,156 | 4,128 |

**Ordinary turns, today against 645 (`fold`): not worse** -- first delta median
1,400.5 -> 1,372, p90 2,841 -> 1,595; first sentence 2,159.5 -> 2,132 (full
table, early and follow-up rows included: `bench/645/score.txt`).

## Where each lookup's result landed (the split)

From each arm's own timings (`arms.py`'s `lookup_window`: one clock,
`time.monotonic`; "before text" = landed before the reply's first delta, "while
written" = between its first and last delta, "after" = after its last delta).

| arm | source | n | before text | while written | after | never |
|---|---|---|---|---|---|---|
| early | web | 26 | 20 (77 %) | 1 (4 %) | 0 | 5 (19 %) |
| fold | web | 27 | 18 (67 %) | 4 (15 %) | 0 | 5 (19 %) |
| early | memory | 31 | 0 | 0 | 0 | 31 (100 %) |
| fold | memory | 26 | 0 | 0 | 0 | 26 (100 %) |

- **None rode the tail.** No lookup ended `in tail` in either arm: every web
  result that landed "before text" landed after the first request had gone (the
  judgement and a search take longer than recall and the build), so it was in
  the stream's window. In `fold` those were folded at the first sentence
  boundary (18 folded, 1 answered the model's own `web_search`, 3 kept); in
  `early`, which never folds, 17 were kept and 4 answered the model's own call.
- Web "never" (5 per arm): the search found nothing (`nothing found`).
- **Memory "never" is the harness, not the faculty.** All 57 memory lookups came
  back `ok: false, status: refused` ("this session is a test harness, not my
  life"): `ToolsConfig.from_env({})` carries the robot's session allow-list and
  `bench-645-*` is not on it. `LateContext` recorded those as "nothing new"; this
  commit records a refusal as `not ok: <status>` and `arms.py` now builds its
  memory family with `memory_sessions=()` (checked: a `bench-645-x` read of the
  copy then returns `ok: True, found: 10`). The memory figures of section 10 are
  owed to the next run.

Judged: web wanted on 25 of 40 search turns in `early` and 26 in `fold`; memory
on 24 search, 15 ordinary and 18 follow-up turns across the two arms
(`python3` over `bench/645/arms.jsonl`, the `late` rows' `wanted_web`,
`wanted_memory`). One Tier B call a turn in each 645 arm (`tierB/turn` 1.00).

## The fold's reading speed

Run 1 post-fold requests: n=26, uncached median 1,722.5 tokens, first token
1,520 ms, 1,152 tokens a second (fact 1's tool laps: 1,300); 150 tokens is 0.13 s.

## Contradictions of its own result, out of 40

**0 of 40** on a reading of every `fold` search reply
(`bench/645/fold-search-replies.txt`; the searches' hits are in
`bench/645/search-cache.json`). No reply states a fact and then reverses it
after its result, and none states a fact its result denies. The bench row does
not keep the folded text itself, so this is a reading of the replies, not a
line-by-line check against each result. What the reading did find:

- **2 replies talk about the early search as their own act** (search 1: "I just
  did a search for Sidney weekend things ... it gave me Sydney"; search 2: "That
  search went to Sydney, Australia"). Not a contradiction, but the lookup became
  a subject (spec section 8); the folded result said Sydney, the turn meant
  Sidney BC.
- **1 reply ended SILENT** (search 36, "Yeah, let's go look": a fold, then five
  laps of tools the bench does not offer, 22.7 s, no words); 3 ended at their
  placeholder only (search 25, 7 requests, 31.1 s, after a fold; search 0 and
  28, the result landed and was kept). `today` spoke on all four
  (`score.py`'s planning table: silent 1, placeholder 3 for `fold`; silent 0,
  placeholder 0 for `today`). The
  bench answers camera and music tools "not on the bench", so part of this is
  the harness; a silent reply after a fold is still a defect to look at.
- 2 replies open with a disclaimer the fold then overrides (search 12 "me
  neither", search 18 "I don't have any details").

## The search site

`searches asked 88 reached the site 63` (`bench/645/journal.txt`'s last line):
the cache answered 25 repeats. By arm: today 11, early 19, fold 33 (`score.py`'s
`site` column, summed). One query was refused by every route (HTTP 500 from
yahoo, `journal.txt`).

## Section 12's four facts (read before the build, no engine time)

(1) 1,300 uncached tokens/s on post-tool laps, 96 % cached (`fact1.py`); (2) text
leads the voice by a median 3.7 s (`fact2.py`); (3) the template renders
`tool_calls` by name, no declaration needed (`chat_template.jinja`); (4) Tier B
short `complete_json` median 772 ms, p90 1,165 (`fact4.py`).

## Run 2: the memory half, and planning's table

Re-run after the harness fix (`memory_sessions=()`), search and follow-up
populations only, all three arms: unit `bench645-arms` 19:40:07Z to 20:14:25Z
(`bench/645/journal-memory.txt`), `arms.py run/dump.json run/master.db
run/arms-mem.jsonl --tier-b-key-env VLLM_API_KEY --populations search,followup
--arms today,fold,early` over a fresh read-only dump (`dump.py --days 120` at
19:39:36Z; the same 40 search turns, 14 of the 20 follow-ups the same, his newer
turns replacing six). It ran the commit as it stood before planning's two fixes.
Scored: `score.py bench/645/arms-memory.jsonl` (`bench/645/score-memory.txt`).
`searches asked 79 reached the site 28` (the cache answered 51).

Planning's table (ms, median/p90). "Result sentence" is the first sentence
completed by text written after the first request that carried a result (a tool's
or a fold's), the earliest that can carry the looked-up fact, and n is the turns
that had one. "Placeholder" is a reply that is only its opening promise.

| population | arm | first text | result sentence (n) | longest gap | reply | silent | placeholder | narrates |
|---|---|---|---|---|---|---|---|---|
| search | today | 1,496.5/3,575 | 10,616/21,661 (15) | 1,048.5/19,314 | 5,571/45,227 | 0 | 1 | 0 |
| search | early | 1,465.5/4,244 | 11,348.5/27,731 (14) | 554.5/24,832 | 5,119.5/51,947 | 2 | 2 | 0 |
| search | fold | 1,390/3,276 | 5,646/11,284 (31) | 2,174/11,053 | 7,585/28,756 | 0 | 3 | 0 |
| follow-up | today | 1,461/7,646 | 9,997 (1) | 64/1,214 | 3,656.5/10,980 | 1 | 0 | 0 |
| follow-up | early | 1,381/3,055 | 12,676 (1) | 61.5/1,388 | 3,283.5/5,099 | 0 | 0 | 0 |
| follow-up | fold | 1,451.5/3,318 | 5,498/8,171 (5) | 263.5/2,160 | 3,721/6,467 | 0 | 0 | 0 |

"Narrates" is a pattern count (`score.py`'s `NARRATES`: "I just searched",
"that search", "my search" ...); run 1's fold arm had 2. Most "placeholder"
replies with one request are calls to tools the bench does not offer (camera,
music, the briefing), in every arm; search 1 in `fold` ("Give me a sec.", 3
requests) is the one after a fold.

Where the memory results landed, run 2:

| arm | source | n | before text | while written | after | never |
|---|---|---|---|---|---|---|
| early | memory | 17 | 16 (94 %) | 1 (6 %) | 0 | 0 |
| fold | memory | 17 | 17 (100 %) | 0 | 0 | 0 |
| early | web | 27 | 19 (70 %) | 2 (7 %) | 0 | 6 (22 %) |
| fold | web | 26 | 18 (69 %) | 2 (8 %) | 0 | 6 (23 %) |

Every memory lookup found something the quick recall had not carried (0 "nothing
new" of 34). None rode the tail (as in run 1): in `fold` 13 were folded and 4
kept; in `early` all 17 kept. On the follow-ups, `fold` folded memory into 5 of
the 6 that asked for it; read (`bench/645/pairs-memory.txt`): one reply used it
well (16, the Čapek story), two were confused by it (0 "two versions of that
shelf", 18 "Let me see what that was about"), two were unchanged. Post-fold
requests: n=45, uncached median 1,694, time to first token 1,549 ms, 1,112 tokens
a second.

## Planning's two fixes (in this commit, after run 2)

- **No silent or placeholder ending because a lookup was in flight**
  (`RunEngine._late_answer`): a turn whose judgement started a lookup and whose
  reply said nothing, or only its opening promise or a tool's own placeholder,
  gets one tools-free step (`LATE_ANSWER_NOW`), and `LOOKUP_UNFINISHED_LINE` if
  that says nothing either. Tests reproduce search 25 (a fold, a refused tool,
  the cap, an empty last pass) and search 36 (tool laps while the lookup is out,
  then nothing).
- **The lookup is never the subject**: the tail block, the in-flight line and
  every folded result now carry "Never mention the lookup itself: no 'I just
  searched', no 'that search', no checking; say what it found as what you know."
  Neither fix has been measured on the bench.

