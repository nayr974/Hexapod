# 717: reads and benches for the conversation review (a measurement)

Brief `docs/tasks/717-three-reads-and-two-benches-for-the-conversation-review.md`; the review
`docs/research/conversation-design-review-2026-11-30.md`. Worktree w717 from origin/main
a1f1e9665. **Scope as cut by Ryan's word during the run**: (A) and (E) only. (C), (D) and (F)
were dropped before they started. (B) was dropped part-way ("this pre-work is too heavy for a
one parameter setting… I can be the judge"), with its later additions (the historical sets
and the voiced quartets). What (B) wrote is kept below, labelled PARTIAL. GO/NO-GO covers
proposals 1 and 2 only. Store read-only on gx10-1 (`mode=ro`, `timeout 120`). Tier A
model calls went to gx10-1's live engine on bench sessions `bench-717-*`, never `reachy`,
at priority 2, one at a time. There were no Tier B and no TTS calls. Every `uv run` had
`UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv UV_NO_SYNC=1
PYTHONPATH=brain/src:mind/src:body/src:perception/src:.`.

## (A) What sampling a live voice reply carries: none, so the engine decodes at 1.0 / 0.95 / 20

- **Code.** `turn/engine.py:5577` and `:5616` spread `self.sampling.as_request_kwargs()`.
  That is `{}` with no `BRAIN_TURN_*` knob set. `gateway._body` (`gateway.py:1666-1707`)
  writes a sampling field only when it is set.
- **The running child.** `/proc/<brain>/environ` (2026-12-01 01:36Z boot) has
  `BRAIN_THINKING=0` and no `BRAIN_TURN_*` name.
- **The store.** All 1,995 `turn_request` rows from 2026-11-29T06:38Z to
  2026-12-01T01:40Z have `temperature: null, sampling: {}` (tier a, thinking false).
- **The engine.** It runs with no `--generation-config` flag, so the default `auto`
  applies. At container start (2026-11-30T23:28:12) it logged "Default vLLM sampling
  parameters have been overridden by the model's generation_config.json: {'temperature':
  1.0, 'top_k': 20, 'top_p': 0.95}". It runs with `--enable-log-requests`. In the 6 h to
  2026-12-01T01:45Z, all 338 voice-shaped requests (max_tokens 1024, no schema) were logged
  as `temperature=1.0, top_p=0.95, top_k=20, min_p=0.0, presence_penalty=0.0,
  frequency_penalty=0.0, repetition_penalty=1.0, seed=None` (338/338). Evidence:
  `bench/717/A-engine-log.txt`. Command: `ssh ryan@192.168.88.1 'docker logs --since 6h
  qwen38-flash 2>&1 | grep "Received request" | grep max_tokens=1024 | grep
  structured_outputs=None | grep -oE "temperature=…min_p=[0-9.]+" | sort | uniq -c'`.
- **Verdict.** The review was right: the card's non-thinking values apply nowhere on it.

## Can a turn's ORIGINAL prompt be recovered? No, for every turn in the store

- **What is logged.** The store keeps `turn_request` digests only: each message's role,
  chars and sha (`turn/rows.py: _message_digest`, "never its text"), plus `body_sha` and
  `system_sha`. The engine's request log carries `SamplingParams` and no prompt text (the
  lines are 138 to 577 characters). The console's prompt ring lives in memory and was
  emptied at the 01:36Z restart.
- **No prompt can be rebuilt byte-faithfully**, so none is presented as original here.
  The bench's rebuild was checked against the logged digests
  (`bench/717/logged_requests_717.json`, 69 of 71 turns have a row), on the first request
  of the 60 turns in (E):
  - `body_sha` matched 0 of 60 and the system message's sha 0 of 60.
  - The message count matched on 7 of 60.
  - History messages matched by sha: robot lines 135 of 234, his lines 14 of 214. His
    lines differ in the speaker label and formatting.
  - The system message is a median of 60,606 characters against 81,829 logged.
    The bench lacks the day's older sealed history, uses today's memory less what came
    after the turn, and offers 2 tool families against 27 tools.
  - The tail user message is a median of 715 characters against 1,748.
- **A rebuild is a close relative of the prompt, not the prompt.** Both arms of every
  comparison below share the same rebuild, so the comparisons stand. Absolute rates can
  differ from live.

## Two defects found in the shared bench harness (645 → 660 → 708 → 717)

1. **No conversation history at all.** `make_copy` keeps TODAY's `day_boundary` row
   (boundary_seq 47,248) whenever it predates the turn. The eight seeded turns get ids
   1-8, so `HistorySource` scopes every one of them out. 708's Part 2 prompts carried no
   history; its "differs in substance 29 of 30" was measured on history-less prompts.
   Fixed here by setting boundary_seq to 0 in the copy.
2. **The old prompt shape.** `arms.one_turn` builds `HistorySource(store)` with
   `tail=False`. Live runs `BRAIN_CONVERSATION_SHAPE` unset, which means "messages"
   (`app.py:2753`; the name was read alone from the running child). So bench prompts put
   the recent lines inside the system message and a directive at the end of that ~60 KB
   system message. Live puts the recent lines in real messages and the directive just
   above his words. Fixed here with `--shape messages`.

Also fixed: the tail's clock is the turn's own instant (was the bench's "now").
Neither fix is in `tests/bench645` (this brief builds nothing); both belong in a build
brief before the next bench on that harness.

## (B) PARTIAL: resend variance at four sampling settings (dropped mid-run)

The four arms were: 1 live (nothing sent), 2 temperature 0.7 alone (0.7 / 0.95 / 20),
3 0.7 / 0.80 / 20 with min_p 0, and 4 `sampling.CARD_NON_THINKING` (adds presence 1.5).
Thirty turns, five resends each, were planned. 31 replies were written before the stop:
turn g0 in all four arms (5 each) and turn g1 in arms 1, 2 (5 each) and 3 (1). All were on
the defective history-less, old-shape prompt from before the fixes. They are **not scored**
and settle nothing. Raw data: `bench/717/b_partial_717.jsonl`. The scorer was written
before any reply was read and never ran: `bench/717/score_717b.py.txt`.

## (E) Is ONE hand-written move line obeyed?

- **Turns.** His 60 newest voice turns with a `turn_request` row, newest first, in three
  strata of 20 (`pick_turns_717.py.txt` → `turns_717.jsonl`, 2026-11-28T04:55Z to
  2026-12-01T01:10Z):
  - lively: the engagement level before the turn ≥ 0.5, so the tail said "the talk is
    lively";
  - short: four words or fewer, answering a question of the robot's;
  - ordinary: five words or more, not after a question.
- **Lines.** Written by hand before any reply (`lines_717.json`); kind = g mod 3, twenty
  of each:
  - ask: "After answering, ask him one thing about <X>."
  - bring: "After answering, bring this in: <line>." The line is one of six items the
    robot held before that turn: antenna motor hot, head wobbles, window and headphones,
    matte sleeves, Allison's spreadsheet, GTA VI.
  - just: "Just answer."
- **Arms, five samples each.** The line was sent as the turn's protected directive slot
  (`Turn.system_context`). In the messages shape it sits in the user message just above his
  words; it was there in 300/300 requests per line arm.
  - `live`: no line.
  - `cut`: the line, with AGENTS.md's "and ask a question only when you need the answer"
    removed. The sentence was found and removed in 300/300.
  - `kept`: the line, with the sentence present.
- **Run.** `run_717.sh.txt` → `bench_717.py.txt --shape messages`, unit `bench-717-e2`,
  2026-12-01T03:17:32Z to 04:55:38Z, 900 calls, 0 empty replies. Alongside it on gx10-1
  were the live brain and its engine. gx10-2 carried this harness only; no other bench
  unit ran on either box. Score:
  `uv run python bench/717/score_717e.py.txt bench/717/e_messages_717.jsonl` →
  `score_717e.out.json`.
- **The rule, written before any reply was read** (`score_717e.py.txt`, header):
  - ask is obeyed when the reply has exactly one question, the question is the last
    sentence, and a sentence comes before it.
  - bring is carried when the reply names the item's keyword, and obeyed when it is carried
    with no question beyond the one the held line itself is.
  - just is obeyed when the reply has no question and at most two sentences.
  - The same tests are applied to `live` to give the base rate.

**Compliance (obeyed of 100 replies; 20 turns × 5):**

| line | live (base rate) | cut (sentence removed) | kept (sentence present) | turns obeyed 5/5 (cut / kept) | turns never (cut / kept) |
|---|---|---|---|---|---|
| ask | 22 | **73** | **81** | 6 / 10 | 1 / 0 |
| bring | 2 (carried 2) | **34** (carried 44) | **34** (carried 43) | 2 / 1 | 7 / 4 |
| just | 41 | **50** | **45** | 4 / 2 | 4 / 4 |

By stratum, all lines (cut / kept, of 100): ordinary 56/55, lively 60/60, short 41/45.

**Length (words median / p90; sentences median):**
- All replies: live 18 / 43, 2. cut 22 / 54, 3. kept 21 / 45, 3.
- Under the ask line: live 20.5 / 49; cut 29 / 63; kept 25 / 47.
- Under the bring line: live 17.5 / 47; cut 21 / 48; kept 23.5 / 50.
- Under the just line: live 15 / 40; cut 14 / 36; kept 13 / 39.

**Replies that ask him anything (any "?", of 300):** live 93, cut 175, kept 182 (under
the just line: live 36, cut 30, kept 38).

**The AGENTS.md sentence (his ruling 1).** Removing it did not make the lines work
better. Ask compliance was 73 with it removed against 81 with it kept, and the
any-question count 175 against 182. Bring was 34 against 34, just 50 against 45. On these
turns the sentence does not hold back the move line.

**Placement matters (the defective first run, kept as evidence).** The same 900 calls with
the line at the end of the system message (`--shape system`, history-less, run
02:01:30Z to 03:16:21Z, `e_system_717.jsonl`, `score_717e_system.out.json`):
- ask: 59 (cut) and 70 (kept);
- **bring: 6 and 6, carried 6 and 7**;
- just: 51 and 60, with live at 61.

So a held item in the sealed system text is all but ignored; above his words, 4 in 10.

**Twenty pairs verbatim** (the turns fixed by index, sample 0, all three arms):
`bench/717/pairs_717e.md`. Two that show the bring line's edges:
- g40, "Yep, the matte ones.", bring H1, kept: "Matte's the right call. Less dust clinging,
  and they don't get that sticky feel halfway through a shuffle. My right antenna's been
  running hot, so I've been holding it still." (The cut arm dropped it.)
- g43, "You look quiet.", bring H4, kept: "...Did you ever figure out how the new matte
  sleeves stack up against the last batch?" Carried, but NOT obeyed by the strict rule.

**(E) verdict: the ask line is OBEYED, the bring line is NOT reliably obeyed, and "Just
answer." does NOT work.**
- An "ask him one thing about X" line is followed about four times in five (73-81 of 100,
  against a 22 base rate). It costs about 4 to 8 words at the median.
- A "bring this in" line moves the item into the reply about four times in ten (carried
  43-44, obeyed 34, against 2). That is ten times the base rate, but it fails on most
  replies. Seven of twenty turns (cut) never once carried it.
- "Just answer." is no better than the prompt without it (45-50 against 41). It cannot be
  the "nothing" verdict that holds a reply back.

## GO / NO-GO

- **Proposal 1, the reply carries the next move, decided at the commit: GO for the
  hand-back (ask) move only; NO-GO for the "bring this in" move as written.**
  - First build brief (719): the in-turn rung with ONE candidate kind, the hand-back. Its
    verdict becomes one protected line in the directive slot (above his words, the
    messages shape), "After answering, ask him one thing about <X>." The question pressure
    goes in so a run of hand-backs prices itself out. The three licences stay until the
    held-item move is proven.
  - Before any build of the held-item move: a bench of the line's wording and position,
    for example the item's line quoted as the reply's last sentence, against the 34 here.
  - The "nothing" verdict must be no line at all, not "Just answer.".
  - Watch length: under the line, replies run 25-29 median words against 20.5.
- **Proposal 2, rewrite what the model is shown, and set its sampling:**
  - (a) and (b): **GO** to remove "ask a question only when you need the answer". It is not
    his rule, and removing it cost nothing measurable and gained nothing (above). The rest
    of the AGENTS.md cut is unmeasured here; its tool turns still need the bench P2 asks
    for.
  - (c) sampling: **no bench verdict.** (A) is the fact: nothing is sent, so 1.0 / 0.95 /
    20 applies. Ryan has ruled to judge a lower temperature himself. The first build brief
    is simply the knob he chooses, on his word: `BRAIN_TURN_TEMPERATURE` and friends
    already exist.
  - (d) storing a cut reply as played: not measured.
- **Before any further bench on `tests/bench645`:** fix its two defects (708's Part 2 ran
  without history). No `personality.md` audit row moved: a measurement, nothing built.
