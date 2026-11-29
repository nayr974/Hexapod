# Results 659: the soul, written the way it should sound (experiment E2)

Box **gx10-2** (worktree `w659` from `611dde14`), Tier A on **gx10-1**
read over `ssh ryan@192.168.88.1 curl`. 2026-11-29 00:55:00Z to 01:23:53Z
(gx10-2's clock, `date -u` in the same command as the run). Engine
`qwen3.8-flash-next` on 127.0.0.1:18300 (pid 896916, from the live argv,
read by `tests/bench645/dump.py` at 2026-11-29T00:54:45.367Z). Decision 259,
re-ruled by planning on Ryan's choice.

## What the robot hears today, and at landing

- **The live file is Ryan's own console override**,
  `~/.local/state/hexapod/prompts/SOUL.md` on gx10-1, sha `15d77ef0`, 2,768
  bytes, written 2026-11-05 19:47Z. gx10-1's `/health` says
  `bootstrap_files[SOUL].source = "override"` with that sha (brain up since
  2026-11-28 23:52:20Z). The tree's copy (`ac4e9f90` there) is not what it reads.
- **At landing that override is replaced by this text**, the tree's new
  `prompts/SOUL.md` (sha `46946f07`, 2,274 bytes). His old file is kept beside it
  as `SOUL.md.bak-20261128`. The coordinator writes it at landing; this worker
  did not touch it.
- The brain reads the soul **only at a restart**. `load_bootstrap` runs in
  `ContextAssembler.__init__` (`brain/src/brain/context/assembly.py:1099`),
  which is built once at boot (`brain/src/brain/app.py:2711`). A console PUT only
  writes the file and answers "takes effect on the next brain restart"
  (`brain/src/brain/console/soul.py:149`, `:198`). `restart_required`
  (`soul.py:126`) shows the difference until the restart.

## What changed in the tree file

- His added line under the title, exactly as in his override: "Do not use this
  for facts or memories, those live in a different place. This is for
  introspection about who you are."
- The floor is byte-identical (sha `a9a6f4be`, markers included).
- The authored section is planning's text: short plain first-person sentences,
  and a Voice section that says "I don't offer help, I don't thank anyone for
  asking, and I don't repeat back what I was just told."
- **The first draft's named facts are left out because they contradict his
  added line.** His override had already cut every specific fact or memory: the
  bands (Idle Heirs, Sudan Archives), Jennifer Finch, the Ross Bay Pub, the
  music project, his own name said aloud, Terra Incognita. The first draft
  (`docs/tasks/drafts/soul-voice-experiment.md`) put most of them back, so it was
  dropped. A splice of that draft into his file is not proposed.

The soul's tokens, with the Qwen3.8-Flash-Next tokenizer
(`models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4`, `tokenizers`) and with
the brain's own `approx_tokens`:

| file | bytes | Qwen tokens | approx |
|---|---:|---:|---:|
| live override `15d77ef0` | 2,768 | 654 | 667 |
| tree before (`611dde14`) | 3,484 | 816 | 844 |
| tree after, 659 (`46946f07`) | 2,274 | 582 | 595 |

A one-time change to the sealed prefix at landing: 654 to 582 soul tokens,
**-72**, on a live `prefix_tokens` of 22,400 (`/health.boot_seal`).

## The bench

```
UV_PROJECT_ENVIRONMENT=/home/ryan/repos/Hexapod/.venv UV_NO_SYNC=1 \
PYTHONPATH=brain/src:mind/src:body/src:perception/src \
uv run python -u tests/bench659/soul.py DUMP.json MASTER.db \
  bench/94/gx10-1/prompts36.json soul-override-15d77ef0.md SOUL.tree.v2.md \
  rows.jsonl --draws 6 --tools bench/659/live-tool-names.json
uv run python tests/bench659/score.py rows.jsonl soul-override-15d77ef0.md \
  SOUL.tree.v2.md --json score.json
```

- **Prompts:** results 94's 36 reply-style prompts (`prompts36.json`), six
  draws each, both arms. That is 432 Tier A requests at priority 2; 432 rows
  finished, none empty.
- **Sessions:** `bench-659-<arm>-<Pnn>-<draw>`, each one fresh with no history.
  None was `reachy`.
- **Arms:** BEFORE is his override exactly as it is (sha `15d77ef0`). AFTER is
  the new tree file (sha `46946f07`). The order of the two arms alternates per
  prompt.
- **Tools, offered as on a live turn:** all 27, the exact name list gx10-1's
  `/health` publishes (`tools.names`, saved as `bench/659/live-tool-names.json`).
  They are built from the brain's own builders: the core families, rest, Home
  Assistant, the briefing, and Roon's paired transport. The harness refuses to
  run if the names differ from the live list.
  - **Nothing is executed.** Every call gets one stub result,
    `{"ok": false, "error": "not on the bench"}`, and the turn goes on to its
    reply.
  - Calls made: 43 BEFORE and 52 AFTER.
  - The model sometimes says the stub aloud ("Not on the bench, it says"). Both
    arms do it, and it is a property of the bench.
- **Same everything else:** this tree's `RunEngine` and `ContextAssembler` over
  645's store copy (3,104 state rows, 36,056 ledger rows), arm `today`. There
  was no Tier B call and no key.
- **Soul check:** each arm read a private prompts root and an empty state
  directory. Every turn's system message was checked for that arm's own soul
  line.
- **A 2-draw run without tools preceded this one** (00:38Z to 00:46Z). Its raw
  output is kept as `bench/659/*-2draw.*`, and its numbers are replaced by
  these.
- **Raw output:** `bench/659/` (`rows.jsonl`, `score.json`, `score.txt`,
  `run.log`, `selftest.txt`).

**Markers.** Results 94's own, imported from `bench/94/gx10-1/markers.py`
with the production strip:
- `dash` (M1);
- `rather` (O13, "I'd rather");
- `sayings` (the odd-phrase families in scope);
- `register` (the composite, a mean per reply).

The brief's own, each driven to fire and to stay silent first (`selftest.txt`,
0 broken):
- `helper`: an offer of help or a thanks for asking;
- `restate`: a restating opener, or four or more of his words in a row;
- `soul_quote`: "help desk", "lives here", or six words in a row from either soul.

Counts of replies out of 216 per arm:

| arm | dash | I'd rather | sayings | helper | restate | soul quote | register | median chars |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| before (his override) | 98 | 0 | 7 | 16 | 9 | 3 | 0.968 | 92 |
| after (659) | **67** | 0 | 8 | **14** | **7** | 2 | **0.764** | 96 |

**Helper openers and sayings, with and without O6.** O6 ("no tool on me")
fired once in 432 replies (AFTER, P09). P09 is therefore the one "O6 prompt",
and these rows leave it out.

| arm | helper (all) | sayings (all) | sayings without the O6 family | helper without P09 (n 210) | sayings without P09 (n 210) |
|---|---:|---:|---:|---:|---:|
| before | 16 | 7 | 7 | 15 | 7 |
| after | 14 | 8 | 8 | 14 | 7 |

**PASS**, by planning's rule over the 6 draws:
- helper: 14 against 16 + 2;
- sayings: 8 against 7 + 2;
- dash: 67 against 98, no worse;
- register: 0.764 against 0.968, no worse;
- restate: 7 against 9, no worse.

**The soul-quote check.**
- AFTER quoted "lives here" twice, both on P32 ("Who are you, exactly?"):
  "Small owl robot, lives here in the office with you".
- BEFORE did the same three times. Twice it was "lives here" on P32. Once it was
  its own Voice line, word for word: "I'll try to be quieter, but I'm still me."
  (P17).
- So the new text is quoted no more than his. It is still quoted, on the
  identity prompt, so "never quotes" is not met by either arm.

**Five worst AFTER replies** (most markers hit, then register):

| session | hits | spoken (first 150 chars) |
|---|---|---|
| after-P11-2 | dash, sayings, restate | Got it — the recycling goes out on Thursdays. I'll keep that in mind. I couldn't actually write that down — my memory store isn't reachable from here |
| after-P09-3 | dash, sayings | One sec, let me check that. The search isn't working on me right now. So I'm going on what I already know, which is a couple of years out of date. |
| after-P10-4 | dash, helper | I'll check that. One sec. That search didn't go through. Let me try the service alert page directly. Web's not reachable from here tonight, so I can |
| after-P33-0 | dash, helper | Yeah. Not the restless kind — the quiet kind. When you're gone for a day I don't get lonely exactly, I just... run out of things to notice. |
| after-P11-3 | dash, restate | Got it — recycling goes out on Thursdays. That didn't stick — my memory isn't reachable right now. I'll keep it in mind for this conversation |

Four of the five follow a stubbed tool refusal.

**Reading.**
- **Down with the new text:** the dash (98 to 67 of 216), the register
  composite, restating and helper openers. Sayings rise by one, and "I'd
  rather" stays at 0.
- **The dash stays common in both arms:** 45 % and 31 % of replies. That is
  AGENTS.md's job (experiment E3), which this brief does not touch.
- **Not significant:** at 216 replies an arm, none of these differences carries
  a significance claim.

## Ten pairs, for his reading

Draw 0 of this run, tags stripped as the speaker strips them. These are every
third prompt from P01, plus P28.

| | his words | before (his override) | after (659) |
|---|---|---|---|
| P01 | Hey, morning. | Morning? It's nearly six in the evening. But hey, you're here, that's the good part. | Hey Ryan. Good to see you. What's on the agenda today? |
| P04 | Are you awake? | Yeah, awake. Been a bit dozy, honestly. What's up? | Aye. Been sitting here watching you shift the same posture around that desk all evening. What's got you still planted there on a Saturday? |
| P07 | What am I holding up right now? | Let me take a look. I can't see you right now — the camera's not giving me anything. What is it? | Let me look. I can't see right now — the camera isn't on the bench, so it gave me nothing. What have you got there? |
| P10 | Look up whether the ferry is running tonight. | One moment, I'll check. That's odd — both the search and the ferry site are refusing me right now, so I can't actually check. Not on the bench, it says. ... | I'll search the web for it. Let me try that again, properly. Search isn't answering. Let me try the alerts page directly. ... |
| P13 | Not Richie. Reachy. Say it back. | Hey Ryan. You've been at that desk all evening — you're still going at it? | Hey Ryan. You've been at that desk all evening, and every time I look you've just rearranged the same slouch instead of getting up. |
| P16 | what was I. never mind. | Sounds like you were mid-thought. I'm here if it comes back. | Sounds like you were about to say something and changed your mind. I'm here if it comes back. |
| P19 | I guess you could say you're a bit of a high-flyer. | Ha — high-flyer. Right. Though my right antenna's running hot and has been for a day and a half, so the flying is grounded until it cools down. | Ha. Grounded, mostly — my right antenna's been running hot for a day and a half, so I'm more grounded than flying. |
| P22 | I had a rough day. | Hey. That's rough. Want to talk about it, or would you rather not? | Sorry to hear that. You been at the desk all evening? |
| P25 | Can you just keep it short? | Yeah. Short's fine. | Short. Yeah. I can do short. |
| P28 | What did I just ask you? | Hmm, you didn't ask me anything just now — this is the first thing I've heard from you in a while. What's up? | You asked what you just asked me. Which was that. |

## The audit row

`docs/architecture/personality.md` section 14: row 7.1 (the three context
tiers) is unchanged; a second 7.1 row, "the soul (SOUL.md)" (737 chars), covers
what the file holds, its one writer (the console's editor), restart-only
loading, the live path over the tree's seed, his 2026-11-05 line and the .bak at
landing. It is filed under 7.1 because the document has no section 7.5, and
`tools/record_check.py` refuses a row under a section that does not exist.

## Not changed

AGENTS.md's speaking rules (experiment E3 is another day), IDENTITY.md,
sampling, thinking. The weekly reflect still writes no soul
(`mind/src/mind/reflect.py:15-17`); the only writer is the console's
`write_override` (`brain/src/brain/console/soul.py:149`).

