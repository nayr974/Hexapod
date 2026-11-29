# 633: a lively exchange shows in how it replies (the bench, planning's rider 3)

Brief: `docs/tasks/633-a-lively-exchange-shows-in-how-it-replies.md`. This is the bench that planning's rider 3 asked for: his exchanges at a RAISED engagement level, each reply as it is today and as it comes out with 633.

## Method

- Dump, read-only: `tests/bench645/dump.py dump.json --turns-of bench/646/arms-own.jsonl`. These are 660's as-of populations. The first bench read it at 2026-11-29T07:13:52.546Z. The amendment's bench re-took it at 07:31:08.451Z (state 3,181 rows, memory ledger 36,668 rows). Tier A was gx10-1's live engine (port 18300, `qwen3.8-flash-next`) at priority 2.
- Harness: `tests/bench633/pairs.py` (its header gives the method). Each turn is replayed by 645's arm `today`, which gives the reply alone. It runs on the turn's own as-of copy, on a bench session `bench-633-*`.
  - The harness seeds what was on its mind at the turn: the agenda's items alive then, the curiosities open today that were first seen before the turn, and the concerns born before it. The prelude is built from that, with its held and carried items.
  - The row `state.mind.engagement` is set to 0.8 for "Ryan". The talk was lively in every after prompt.
  - The as-of copy has no mood row, so the clause rides as its own sentence.
- Before is a `git archive` of f5c783bba with the harness copied in. After is w633.
- Unit: `systemd-run --user --unit=bench633-arms --collect -p WorkingDirectory=/home/ryan/build/wt-633 -p EnvironmentFile=/home/ryan/repos/Hexapod/deploy/gx10-2/box.env -p EnvironmentFile=-/home/ryan/.config/hexapod/speech-box.env /bin/bash <script>`. The scripts are `bench/633/bench633.sh.txt` and `bench/633/bench633-r2.sh.txt` (first bench) and `bench/633/amend/bench633-amend.sh.txt` (amendment). Run times are in `bench/633/run-times.txt` and `bench/633/amend/times.txt`.
- Populations:
  - **The twenty:** ordinary 0-11 and followup 0-7.
  - **The held ten** (amendment only): ordinary-population turns 43752, 43736, 43682, 43678, 43635, 43629, 43621, 43619, 43599 and 43404. Each has one curiosity seeded on its subject, plus the agenda item standing on it, installed as held (`bench/633/amend/held.json`). The section "On my mind, on what he just said" fired on all ten.
- Scoring: `bench/633/amend/score.py.txt`, run as `python score.py.txt bench/633/amend` from the tree with PYTHONPATH set.
  - Sentences are split on `.`, `!` and `?`, with tags stripped.
  - A reply GOES ON when it has 3 or more sentences, or 2 or more with the last one a question.
  - TAKEN UP means the reply is on the seeded item by `mind.subject.turn_on`. In the after arm the `agenda.raised` rows of origin `taken_up` are counted too.
  - ODD means a speaker label opening a line (`Ryan:`), third-person narration of him (`Ryan's just ...`), or talk about its own prompt.
  - No turn landed in the brief state.

## Table 1: the first bench (633 as first committed, a clause that told the reply what it may do)

Files: `bench/633/pairs-{before,before2,after,after2}.jsonl`, listed side by side in `bench/633/pairs.txt`.

| arm, pass | n | sentences/reply | goes on | odd |
|---|---|---|---|---|
| before 1 | 20 | 2.65 | 9 | 0 |
| before 2 | 20 | 3.15 | 12 | 1 (43869) |
| after 1 | 20 | 2.95 | 12 | 3 (43956, 43943, 43662) |
| after 2 | 20 | 2.95 | 12 | 4 (43943, 43891, 43740, 43662) |

Nothing moved beyond the replies' own variation from one pass to the next, and the odd replies rose. Planning read this as two instructions that disagreed: the sealed "one plain sentence ... then stop" and "background, not something to say", against a tail clause saying the opposite.

The "Ryan: ..." echoes copied their shape from the tail. With no mood row, the clause was a `Talk: ...` line sitting just above his `Ryan: <words>`, and the two read as a transcript.

## Table 2: the amendment (the exceptions sealed once beside their rules; the tail states the fact)

Files: `bench/633/amend/{twenty,held}-{before,after}-{1,2}.jsonl`. Scores: `bench/633/amend/scores.txt`.

| population, arm, pass | n | sentences/reply | goes on | taken up (matcher / raised) | odd |
|---|---|---|---|---|---|
| twenty before 1 | 20 | 3.20 | 11 | - | 1 (43943) |
| twenty before 2 | 20 | 2.65 | 10 | - | 0 |
| twenty after 1 | 20 | 3.80 | 14 | - | 0 |
| twenty after 2 | 20 | 3.65 | 15 | - | 1 (43662) |
| held before 1 | 10 | 3.80 | 6 | 6 / - | 0 |
| held before 2 | 10 | 2.80 | 7 | 5 / - | 0 |
| held after 1 | 10 | 3.20 | 9 | 5 / 4 | 0 |
| held after 2 | 10 | 2.70 | 5 | 5 / 4 | 0 |

## The bar, and the ruling

Planning set this bar for landing, at lively:

1. replies that go on are clearly up on both populations;
2. an item is taken up on at least half of the ten;
3. odd replies are no more than before, in both passes.

Against it:

- (1) holds on the twenty (11 and 10 go on before, 14 and 15 after; sentences per reply 2.9 before, 3.7 after, as pass means) but not on the held ten (6 and 7 before, 9 and 5 after).
- (2) is 5 of 10 by the matcher on both passes; 4 of 10 were marked raised.
- (3) fails on pass 2: one odd reply after (43662, "Ryan: Oh it's cluttered.") against none before.

PLANNING OVERRULED THE BAR on the twenty's rise and landed the amendment ON, on these grounds:

- The held ten show that the model already goes on when a held item is on his subject, before 633 as after.
- The one odd reply per arm is today's user-line shape, `f"{speaker}: {user_text}"`. Before echoes it too (43943, pass 1). That shape is briefed as 692.

## What changes at the restart

The sealed prefix changes ONCE at the landing's restart:

- AGENTS.md's "one plain sentence" line and `ON_MY_MIND_INSTRUCTION` each gain their lively exception, in the same sentence as the rule.

After that the head is byte-equal across the three states of the talk. This is tested: `tests/rules/test_633_a_lively_exchange_shows_in_how_it_replies.py`.

Audit row: `docs/architecture/personality.md` section 14, its own row "what a lively talk changes in the reply, the mood and the gaze (633)" (LIVE), which now names the sealed exceptions.
