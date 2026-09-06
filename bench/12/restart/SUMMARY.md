# The restart that closes task 12: migration, the warm fix, and deep_think live

`gx10-1`, 2026-09-06 16:48–17:30 UTC. The brain was restarted at **16:49:15Z**
(`MainPID=790536`, `NRestarts=0`) on HEAD **386821a** with a clean working
tree, with `BRAIN_DECODE_PACING=first_clause_hold` and
`BRAIN_FIRST_CLAUSE_RELEASE=poll` set explicitly. Everything in this directory
was measured on that process.

| file | what |
|---|---|
| `00-before.txt` | the box, the units, the three env anchors, before anything |
| `01-health-before.json` | `/health` of the old build (`MainPID=748437`, 15:55:49Z) |
| `02-store-before.txt` | the live store, read-only, before and after the restart |
| `03-knob-release-poll.txt` | `BRAIN_FIRST_CLAUSE_RELEASE=poll` appended, line 98 |
| `04-restart-A.txt` | the restart and this start's own log lines |
| `05-health-A.json` | `/health` after it |
| `06-warm-proof-turn1.txt` | the first turn after the restart, and its per-request rows |
| `07-deepthink-a-normal.txt` | deep_think check (a) |
| `08-…`, `09-deepthink-b-rows.txt` | deep_think check (b), Part E turn 6's shape |
| `10-memory-turn.txt`, `11-memory-rows.txt` | the memory tool under migration 0005 |
| `12-memory-recall-followup.txt` | recall finds the `source='memory'` row |
| `13-deepthink-c-forced-cap.txt` | deep_think check (c), the wall cap forced |
| `deepthink_cap_probe.py` | the script for (c), and why it is not a restart |
| `input-deepthink.tsv`, `input-memory.tsv` | one-row `mic_feed` inputs, rows copied byte for byte out of `bench/12/partE/inputs.tsv` |
| `runs/deepthink-hold/`, `runs/memory-hold/` | those two turns' `mic_feed` output |

## 1. Migration 0005 had already been applied; the restart applied nothing

The live store was at **schema 5 before this pass started**: `state.schema_version`
was stamped `5` at **16:08:33Z**, which is Part E's own fixture keepalive
running `bench/11/partD/fixture_rows.py` out of the working tree while another
session had just written the migration (Part E, "Deviations", item 5).

| | before (16:48:51Z) | after (16:49:20Z) |
|---|---|---|
| `state.schema_version` | **5** | **5** |
| `schema_migrations` | `[1, 2, 4, 5]` | `[1, 2, 4, 5]` |
| `ledger` rows / max id | **1086** / 1086 | 1090 / 1090 |
| `runs` / `turns` | 480 / 326 | — |
| `ledger.source` CHECK | already the ten values | unchanged |
| `source='memory'` rows | **0** | 0 (the first arrives at 16:55:52Z, below) |

The four rows the restart added are the prefix warm's `model_gateway` row and
the three integrations' first `reachable: false` transitions — no migration
ran, and `brain.log` carries no migration line, only
`store: /home/ryan/.local/share/hexapod/hexapod.db (schema version 5)`.

## 2. The warm now carries the tools, and the first turn is warm

Start-up line, 16:49:17Z:

```
context: prefix warm 1006 ms (prompt 15755, cached 14112, 2 completion token(s),
                             7 tool spec(s) on the request)
```

`/health` `prefix_warm` = `{ran: true, ok: true, tools: 7, prompt_tokens: 15755,
cached_tokens: 14112, ms: 1006}`, `tools.count` 7, `schema_version` 5,
`decode_pacing.release` `"poll"`, all three integrations `reachable: false`
with the credentials file absent.

**The proof is the first turn after the restart** (`06-warm-proof-turn1.txt`,
session `restart-probe`, 16:49:38Z), against Part E's finding 2:

| | Part E, before the fix | here, after it |
|---|---|---|
| request 1 `prompt` | 15,946 | 15,941 |
| request 1 **`cached`** | **0** | **15,680** |
| request 1 **TTFT** | **7,366 ms** | **240.6 ms** |

`cached` is 15,680 rather than the 14,112 the fix's own section predicted,
which is better and has a reason: the warm's tools-bearing prompt is now the
same prefix the turn sends, so the turn hits **ten** whole 1,568-token blocks —
one more than the warm itself reported, because the warm's own request
populated the tenth. **30.6× off the first turn's time to first token.**

## 3. deep_think, the three checks the 6.1 section asked for

### (a) a normal call — `07-deepthink-a-normal.txt`, session `deepthink-probe`

`ledger` row: `thinking_tokens 447`, `thinking_chars 2095`, `answer_chars 460`,
`wall_ms 50221`, **`capped: false`**, **`fallback_used: false`**,
`wall_s 180.0`, `thinking_budget 1200`. Turn `FINAL`, 78.4 s, `tool_loop`
`iterations 1, calls 1, ms 50221, cap_hit false`. The model gave its own lead
("Let me think that through properly"), so the backstop placeholder did not
fire — `run.seq` was not 0.

A second, longer one landed inside arm A of the release measurement
(`bench/12/release/runs/poll/tool-rows.md`, run `r94c6ef32f4e7`):
`thinking_tokens **1199**` against `thinking_budget 1200`, `wall_ms 158160`,
`capped: false`. That is the budget ending the thought on the live brain, which
until now had only been measured on the wire with a budget of 32.

### (b) Part E turn 6's exact shape, under the hold, on `reachy` — `09-deepthink-b-rows.txt`

`parte-deepthink` fed through `mic_feed` (`--drive-speak 0`, one turn), run
`r5f75dd59c257`, 16:52:55Z.

| | Part E turn 6 (`r47c30d30532b`) | here |
|---|---|---|
| `request1_max_tokens` | **40** | **512** (the whole reply budget) |
| request 1 `completion` | 40, `finish_reason: tool_calls`, arguments cut | aborted at the first clause, `abort_used: true`, `first_clause_chars 54` |
| the tool call | `arguments are not JSON` | complete, on request 2: `prompt 15943, cached 15680, completion 91, finish tool_calls` |
| Tier A | **HTTP 400** on the continuation | **no 400 anywhere in the window** |
| the run | `ERROR`, no audio | **`FINAL`**, 85.3 s, reply spoken |
| `deep_think` | never ran | `thinking_tokens 476`, `wall_ms 54046`, `capped false`, `fallback_used false` |

The reply's opening line is *"Let me think about that properly."* — the
model's own, because `prompts/TOOLS.md:109` tells it to say exactly that; it is
textually identical to `deep_think`'s backstop placeholder, which did not fire.

**A cleaner instance of the same fix is the memory turn below**: it opened
straight into a tool call with **no text at all** (`first_clause_chars 0`,
`abort_used false`), took `request1_max_tokens 512`, spent 90 completion
tokens on the call, and ended `FINAL`. Under Part E's build that is the exact
shape that died at 40 tokens.

### (c) the wall cap, forced — `13-deepthink-c-forced-cap.txt`

`BRAIN_DEEP_THINK_WALL_S` is read once, by `ToolsConfig.from_env()` when the
registry is built, so the only way to give the *running* brain a 20 s wall is a
restart — and by the time this check was due the working tree carried another
session's uncommitted edits under `brain/src/brain/`, which that restart would
have loaded. So the tool was driven **in-process** against the real Tier A
through a real `ModelGateway`, by `deepthink_cap_probe.py`. `git diff` on
`tools/deep_think.py` at that moment was a single added `expected_s=` kwarg on
the `Tool`; the cap and salvage path is byte-identical to `386821a`.

```
wall_s 20.0, thinking_budget 1200, max_tokens 1600, tool timeout_s 55.0
(1) stream_turn tier=a deadline_s=20.0 ttft_ms=158.5 total_ms=20003.9
    error=DeadlineExceeded "tier a: deadline of 20.0 s passed (TimeoutError)"
    tags={'tool': 'deep_think'}
(2) complete   tier=a deadline_s=30.0 ttft_ms=7175.8 total_ms=7175.9
    prompt=315 cached=0 completion=76 finish=stop
    tags={'tool': 'deep_think', 'phase': 'fallback'}
result: {"ok": true, "capped": true, "partial": true, "answer": "…"}
```

The wall fired at 20.004 s, the salvage request is there with **`phase:
fallback`**, its prompt is the 315-token tail of the reasoning, and the answer
came back marked `capped` and `partial`. **Not covered by this form:** the
`ledger` row (the gateway's ledger is in-memory here, so nothing was written to
the store) and the turn-level path through the engine. `BRAIN_DEEP_THINK_WALL_S`
was therefore never written to `~/.config/hexapod/brain.env`, and there is
nothing to reset.

## 4. Migration 0005 in the live store: the label, and recall

`10-memory-turn.txt`, `11-memory-rows.txt` — `parte-memory` through `mic_feed`
on `reachy`, run `r28ae40cdb346`, 16:55:52Z. **No rephrase was needed**, unlike
Part E turn 4: the model called `remember_fact` on the first attempt.

```
ledger id 1128  source='memory'   <- the first row in the live store to wear it
{"event": "remember_fact", "family": "memory", "run_id": "r28ae40cdb346",
 "session_id": "reachy", "key": "fact.ryan.state.the-spare-key-is-in-the-blue-tin-on-the-840347ff",
 "who": "ryan", "fact": "The spare key is in the blue tin on the kitchen shelf.",
 "kind": "state", "provenance": "stated", "pin": true}
```

So `BRAIN_MEMORY_LEDGER_SOURCE` is **not** pinned to `gateway` in the live env
file — which is what the migration section flagged as unverified from there,
and it is answered here without reading the file: the row itself says so.

**And recall finds it** (`12-memory-recall-followup.txt`). A following turn,
"Where did I say the spare key is kept?", answered *"In the blue tin on the
kitchen shelf — you mentioned it earlier today, so I saved it"* with
`tool_loop: iterations 0, calls 0` and `recall hits 5` — the fact came out of
the recall block, not out of a tool call. Hand-running recall's own
`ledger_fts` leg read-only against the live store returns **that row and only
that row**:

```
recall.LEDGER_SOURCES = ('perception', 'integration', 'scheduler', 'memory')
match: "Where" OR "did" OR "say" OR "the" OR "spare" OR "key" OR "kept"
  1128 memory {"event": "remember_fact", … "fact": "The spare key is in the blue tin …"}
```

Under the pre-0005 label (`gateway`) that leg would have filtered it out, which
is precisely what `recall.py`'s new comment says.

The follow-up ran on the probe session `restart-probe`, not on `reachy`: the
`ledger_fts` leg is not session-scoped (`recall._ledger_fts_leg` passes no
`session_id`), so the check is the same one, and it keeps a text turn off the
robot's socket.
