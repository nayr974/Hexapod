# Task 108: the second-pass transcriber (gx10-2)

Brief: `docs/tasks/108-second-pass-stt.md`. Ryan, 2026-09-25T06:49Z:
*"Let's build and enable the second-pass transcriber. Keep the silence
threshold as a future option."*

Raw under `bench/108/`.

# Part A — the service

## A.1 The unit

`deploy/gx10-2/stt-second-pass.service`, Parakeet TDT 0.6b v3 q8_0 on
**`192.168.200.2:18804`**, in the shape task 107 left the other two speech
units. As installed, read back rather than assumed:

    UnitFileState=enabled        LoadState=loaded
    Restart=always               RestartUSec=5s
    TimeoutStartSec=300          ActiveState=active / running
    ExecStartPost=/bin/sh -c 'for i in $(seq 1 120); do
        curl -sf -m 2 http://${HEXAPOD_BIND_ADDR}:18804/health >/dev/null
        && exit 0; sleep 1; done; echo "..." >&2; exit 1'

The three address checks the brief asks for:

| probe | result |
|---|---|
| `192.168.200.2:18804/health` | 200 |
| `192.168.200.2:18804/v1/models` | 401 — keyed |
| `127.0.0.1:18804` | **000** — fabric-bound; the 000 is the binding working, not an outage |
| `ss -ltn` | `LISTEN 192.168.200.2:18804` only — never `0.0.0.0`, never loopback |

**The key is the same value as the streaming engine's**, established from the
box rather than from the unit's wording: both units pass `--config
/home/ryan/.config/hexapod/stt-api-key.yaml`, that file holds one `api-key`
line, and the same secret returns 200 on `:18801` and 200 on `:18804`. So the
brain sets nothing — `config.py` reads `BRAIN_VOICE_SECOND_PASS_KEY` and falls
back to `BRAIN_VOICE_STT_KEY` — and no value has to cross a message. It is not
on any argv.

**No `Requires=` and no barrier**, deliberately: this is an optional
improvement behind a flag that defaults off, so it must neither tear anything
down nor be torn down, and the voice path has to keep working when it is
absent.

Two `ExecStartPre` checks so a bad start fails at START and not at the first
turn: the key file, and the model at its pinned revision.

### The first start, and the restart policy driven

Linked (never `make units-install`), `daemon-reload`, enabled. **First start
under the watchdog** — guard up first awaiting the unit's MainPID, resolved
after 12.1 s, floor `MemAvailable < 16 GiB` and ceiling `pressure > 20` with a
3-sample dwell. **No announced outage**, and the reasoning rather than the
assertion: stage 1 measured this model at ~1.1 GiB beside a serving Tier B
against 56 GiB available and pressure 0.00. It went under the watchdog anyway
because a first *unit* start is the transient the rule is about.

The policy was **driven** while nothing depended on the unit:

    06:59:59.658Z  SIGTERM to MainPID 870380, by PID
    07:00:04       systemd: "Scheduled restart job, restart counter is at 1"
    07:00:05.794Z  /health 200

**6.6 s, recovered with no hand**, `NRestarts=1`.

### `--access-log`, added before it was asked for

The unit logs completed request lines — `method path status remote`, **no
body**, so no audio and no text. It was added before the flag is ever switched
on, because the claim to be checked at gx10-1's flag-OFF restart is *"no
request reached this engine"*, and without a log this box can only say *"no
connection at this instant"*. Those are different statements and the weaker one
has already cost this project twice (results 105 B.9).

The brain is `192.168.200.1` and this box's own readiness probe is
`192.168.200.2`, so the two are distinguishable without parsing anything.

## A.2 The hour, with TTS beside it

`07:01:30.357Z .. 08:00:14.316Z`, **n=3,524 samples** at 1 Hz.

| | min | p50 | max |
|---|---|---|---|
| `MemAvailable` | 54.22 | 54.91 | 55.10 GiB |
| GPU memory, all processes | 51,646 | 51,646 | 51,646 MiB |
| GPU utilisation | 0 | 6 | 96 % |
| `pressure_some_avg10` | 0.00 | 0.00 | **0.00** |
| **second pass's own GPU** | 911 | 911 | **911 MiB** |

**Pressure did not leave 0.00 for a single sample in the hour.** Against the
56.1 GiB baseline before the unit existed, the host cost is **~1.2 GiB** —
consistent with the ~1.1 GiB stage 1 measured by a different route (a process
started by hand rather than a unit).

The GPU utilisation max of 96% is **Tier B serving**, not this unit: the second
pass received no request all hour (0 rows from `192.168.200.1` in the access
log).

**The 911 MiB comes from two pids and that is worth stating.** I restarted the
unit at 07:37:21Z to add `--access-log`, so 870671 covers 07:01–07:37
(n=2,151) and 925291 covers 07:38–08:00 (n=1,334) — and **both read 911 MiB
min/p50/max**. That makes the constant the model's footprint rather than one
process's luck, which is a better reading than a single-pid hour would have
given; it was an accident of my own restart and is not presented as design.

### TTS beside it: 30 syntheses, 0 failures

One short synthesis every two minutes throughout. mean **1,580 ms**, median
1,552, stdev 158, range 1,375–2,302.

**Did the voice pay anything? No, and here is the arithmetic rather than the
claim.** First half mean 1,548 ms, last half 1,613 ms — **+65 ms against a
pooled stdev of 158 ms, so within noise.** The last half's own stdev is 217
against the first half's 24, i.e. the difference is one or two slow syntheses
(max 2,302 ms) and not a drift.

I would not report +65 ms as a cost, and I do not report it as proof of no
cost either: **30 samples with an outlier cannot resolve 65 ms.** What the hour
supports is that nothing degraded visibly and nothing failed.

## A.3 A caveat for the next reader of the 1 Hz record

The sampler's file is read **positionally** here. `hexapod-1hz-sampler.py`
records that a 13-name header sat over 12-field rows from 2026-09-23T23:24Z.
Checking the files rather than the source narrows it usefully:

    2026-09-23.tsv   header 12 / rows 12   OK
    2026-09-24.tsv   header 13 / rows 12   MISMATCH
    2026-09-25.tsv   header 12 / rows 12   OK

So the bug was fixed on 09-24 and **only that one file** carries the bad
header. **No change to the sampler was needed** — my first attempt to read
`COLS` with a regex was garbled by inline comments and would have had me
"fixing" something already fixed. This hour is in `2026-09-25.tsv`, correctly
headed, and was read positionally regardless.

## A.4 Found while locking the model, not mine, fixed

`check-models.sh` had been printing *"93/94 ... Do not start them"* for every
unit **since task 72**: `deploy/tts-qwen3-vc/run_server.py` grew 9,171 →
17,763 B in `c07bbb19` ("the TTS service gets a clock") and the lock was never
regenerated. A stale gate is worse than none — it gets ignored, and then it
cannot report the failure it exists for.

Regenerated as one entry in its own commit, and **asserted about the running
file rather than the tree**: `deploy/tts-qwen3-vc` is bind-mounted at
`/config` (`docker inspect`) and the unit runs `python3 /config/run_server.py`
(`:432`), so the container executes the tree file itself — no copy, same
inode; the file's mtime (2026-09-23 01:40:30 PDT) precedes the container's
start (2026-09-24 22:41:59 PDT) by ~45 h, so the running process loaded these
bytes; and `git status`/`git diff HEAD` on the path are empty, so the on-disk
bytes are the committed bytes. After: **94/94 files OK**, exit 0.

The parakeet row also moved `opt` → `req` with its label `stt-tdt-rescore` →
`stt-second-pass`, because a unit now loads it and a miss must fail the boot
check. Its sha256 and size were verified against the file on disk before the
flag was changed.

## Part A: state

The unit is enabled, active, serving, and **not in the voice path** — the
gateway flag defaults off and gx10-1 lands it off for one restart's sanity
before turning it on. Part B is built (see the task file and `2253c33d`);
Part C is gx10-1's live read.

---

# Part C — the live read on gx10-1

Written 2026-09-25 16:5xZ (`date -u`, this box), by the gx10-1 session, while
the robot was live and mid-conversation. **No source file changed, no unit
touched, no restart, no bench, no probe, nothing sent to session `reachy`, no
commit and no `git add`.** Store opened
`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro` throughout.

**Privacy.** No `turns.text`, no `turn_cut.partial`, no `tts_trace` clause
text, no scene text and no `SELECT *` or `SELECT json` on a text-bearing source
is in this section. Every `json` read selects its keys by name; the
double-encoded rows were unwrapped with
`CASE WHEN json_type(json)='text' THEN json_extract(json,'$') ELSE json END`
and then extracted by named key, never printed. His side is reported as
character counts, booleans and timings only. The one proper name that appears
is an identity label (`wake.kind`), written here as `arrival:<name>`.

**Process, verified.** `brain.service` `MainPID=3568849` is the `uv run brain`
wrapper (0 fds on `hexapod.db`); the brain is its child **3568858** (3 fds on
the store), identified from
`/sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice/brain.service/cgroup.procs`,
not from a pattern. `ActiveEnterTimestamp=2026-09-25 11:11:45 UTC`,
`NRestarts=0`, `Restart=on-failure`. That restart is the one that turned
`BRAIN_HISTORY_DEFER_RESEAL` on (task 96 B), so every row below was written by
one process with the flag on and the second pass in the voice path.

## C.0 The population, stated before anything is counted

`session_id='reachy'`, the first traffic since 2026-09-25T05:48:35.504Z
(turn 7578). The brief called it "his six turns"; it is **three exchanges** —
three user rows and three assistant rows:

| id | role | ts | source | run_id | chars | speaker | outcome |
|---|---|---|---|---|---|---|---|
| 7579 | user | 16:40:03.170Z | *(null)* | `r76f2e75a210d` | 91 | — | — |
| 7580 | assistant | 16:40:05.321Z | — | `r76f2e75a210d` | 21 | — | spoken 1,630 ms / 1 chunk |
| 7581 | user | 16:40:14.270Z | voice | `rb3f27e0adbc9` | 20 | speaker_1 | — |
| 7582 | assistant | 16:40:17.266Z | — | `rb3f27e0adbc9` | 101 | — | spoken 4,930 ms / 2 chunks |
| 7583 | user | 16:40:24.478Z | voice | `r95499549c494` | 15 | speaker_2 | — |
| 7584 | assistant | 16:40:27.606Z | — | `r95499549c494` | 107 | — | spoken 5,660 ms / 2 chunks |

    SELECT id, ts, role, source, turn_seq, run_id, speech_outcome, spoken_ms,
           chunks, length(text) AS chars, speaker
      FROM turns WHERE session_id='reachy' AND id >= 7575 ORDER BY id;

**Turn 7579 has `turns.source = NULL`, not `'voice'`, and that is not a
defect**: it is the arrival wake (§C.2.3), a turn the robot started. It carries
no utterance, so it has no STT block at all, and its `turn_marks` row carries
all seven `stt_*` keys as `NULL`.

Turns 7587–7599 landed on `reachy` while this read was being taken and are
included where they add a reading; they are not part of the three-exchange
population.

## C.1 The seven fields, per turn by id

| turn | `stt_source` | `second_pass_status` | latency | `differ` | first-sound leg | `opens_with_promise` | `room_block` |
|---|---|---|---|---|---|---|---|
| **7579** u | *(no STT; all seven `stt_*` keys NULL)* | n/a | — | n/a | — | — | chars 274, scene 41, sha `ef3c3a8a7a58a3d3` |
| **7580** a | — | — | **ttft 1,729 ms** (total 2,152) | — | anchor `attach`; `eos_to_first_heard_ms` **1,053.503** | **false**, `calls` 0 | — |
| **7581** u | **`second_pass`**, 21.4 ms | NULL | — | **true**; 19 → 20 chars, **Δ +1**; `truncated` false | eos→commit 511.978, eos→final 559.757 | — | chars 273, scene 41, sha `7ea9188e86ad6d10` |
| **7582** a | — | — | **ttft 546 ms** (total 2,998) | — | anchor `attach`, **1,381.287**; true eos→first heard **2,813 ms** | **false**, `calls` 0 | — |
| **7583** u | **`second_pass`**, 35.8 ms | NULL | — | **false**; 15 → 15, Δ 0; `truncated` false | eos→commit 511.928, eos→final 556.280 | — | chars 272, scene 41, sha `9fba7bac43f19104` |
| **7584** a | — | — | **ttft 478 ms** (total 3,129) | — | anchor `attach`, **1,459.6**; true eos→first heard **2,858 ms** | **false**, `calls` 0 | — |

Later turns on the same instruments, for shape only: 7587 `second_pass`,
`differ` **true**, `truncated` **true** (42→42), ttft 566, leg 1,632.1;
7589 `second_pass`, `differ` false (28→28), ttft 664, leg 1,333.5;
**7591 `second_pass_error`**, status NULL, 146.1 ms, `streaming_chars` 0;
7593 `second_pass`, `differ` true (38→38), ttft 608, leg 3,682.0.

### C.1.1 `stt_source` — and the join it needs

`turn_marks` ledger rows, `source='gateway'`, built by
`gateway_voice/marks.py:build_turn_marks_row` and populated from
`gateway_voice/session.py:3165-3175`.

**The block is written on the MIC-side row and copied onto the REPLY-side
row, and the two are different rows.** The mic row has `reason='final'`,
`anchor='speech_end'` and **`run_id` NULL**; the reply row has
`reason='audio_end'`, `anchor='attach'` and carries the `run_id`. Pairing them
by time is the failure task 95 B.5 named; they are joined on
**`speech_end_key`** (`row_keys.py:MARKS_SPEECH_END_KEY`), which is how the
table above is built:

| `speech_end_key` | mic row | reply row | turns |
|---|---|---|---|
| `2026-09-25T16:40:13.682Z` | 16:40:14.264Z | 16:40:20.085Z `rb3f27e0adbc9` | 7581 / 7582 |
| `2026-09-25T16:40:23.878Z` | 16:40:24.471Z | 16:40:30.628Z `r95499549c494` | 7583 / 7584 |

    WITH r AS (SELECT ts, CASE WHEN json_type(json)='text'
                            THEN json_extract(json,'$') ELSE json END AS j
                 FROM ledger
                WHERE ts >= '2026-09-25T16:39:00' AND ts <= '2026-09-25T16:47:00')
    SELECT ts, json_extract(j,'$.run_id'), json_extract(j,'$.reason'),
           json_extract(j,'$.anchor'), json_extract(j,'$.speech_end_key'),
           json_extract(j,'$.stt_source'), json_extract(j,'$.second_pass_status'),
           json_extract(j,'$.second_pass_ms'), json_extract(j,'$.streaming_chars'),
           json_extract(j,'$.second_pass_chars'), json_extract(j,'$.texts_differ'),
           json_extract(j,'$.second_pass_truncated')
      FROM r WHERE json_extract(j,'$.event')='turn_marks' ORDER BY ts;

**`second_pass` on every voice turn.** The flag is on, the pass answers, and
the brain acts on its text.

### C.1.2 `second_pass_status` — NULL is the contract, not a missing writer

Grepped for the CONSTANT, as the brief required:

    brain/src/brain/row_keys.py:1356               MARKS_SECOND_PASS_STATUS = "second_pass_status"
    brain/src/brain/gateway_voice/session.py:3175  MARKS_SECOND_PASS_STATUS: result.http_status
    brain/src/brain/gateway_voice/marks.py:402     (copied onto the row)

`result.http_status` is assigned at **exactly one place**,
`gateway_voice/second_pass.py:195`, inside the
`except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError)`
branch, as `int(status) if status else None` where
`status = getattr(e, "code", None)`. It is **not** set on success, not on the
timeout branch (`:181`), and not on the empty-transcript branch (`:196-198`).
`HTTPError` subclasses `URLError`, so an auth failure lands in that branch with
its `.code` — which is the whole reason the field exists.

**So NULL on a `second_pass` row means "no HTTP error occurred", exactly as
`row_keys.py:1361-1365` documents. It does not mean the field has no writer.**

**The branch is live, and there is a row proving it.** At 16:46:12.736Z, mic
row for turn 7591: `stt_source = 'second_pass_error'`, `second_pass_ms` 146.1,
`streaming_chars` 0, `second_pass_status` **NULL** — the exception carried no
`.code`, i.e. a transport error and not an HTTP one. **A numeric status has not
been produced on this box today**; a 401 would show as one.

### C.1.3 latency — the column, and why this row may be read

Column used: **`runs.ttft_ms`**, read off the `FINAL` row of the run.

    SELECT run_id, state, ts, gate, ttft_ms, total_ms, prompt_tokens,
           cached_tokens, completion_tokens, admission_priority
      FROM runs WHERE session_id='reachy' AND ts >= '2026-09-25T16:39:00'
      ORDER BY id;

CLAUDE.md's hazard here is that a `runs` row carries `ttft_ms` from a turn's
FIRST call beside `prompt_tokens`/`cached_tokens` from its LAST, so pairing
them on one row can say the two are unrelated (task 46). **It does not bite on
these three turns**, and the reason is on a different row: `tool_loop`
`iterations = 0` and `calls = 0` on all three, so each turn was one call and
the row summarises nothing. On 7587 and 7589 (`iterations = 2`) the pairing
would not be safe and is not made here.

Second, independent reading from `turn_marks.chain.attach_to_first_clause_ms`:
376.2 / 693.0 / 756.5 ms.

### C.1.4 `differ` — boolean and char delta only

`turn_marks.texts_differ`, computed at `second_pass.py:203-205` as
`text.strip().lower() != streaming_text.strip().lower()`, so casing and
trailing punctuation do not read as a disagreement about the words.

* 7581: **true**, streaming 19 chars → second pass 20 chars, **Δ +1**.
* 7583: **false**, 15 → 15, Δ 0.
* 7587: **true**, 42 → 42, Δ 0 — **and `second_pass_truncated` true**, so the
  buffer's cap meant the pass saw less audio than the streaming model did and
  that difference is **not** evidence about the models
  (`row_keys.py:MARKS_SECOND_PASS_TRUNCATED`).

No text was read to produce any of these; the flag and the two counts are what
the row carries.

### C.1.5 the first-sound leg — the anchor, and a gap in the instrument

**The reply row anchors on `attach`, not on `speech_end`.** `marks.py`'s
`_ANCHOR_ORDER` picks the first ordered mark present, and `first_heard` is
excluded from candidacy outright by the task-95 fix (`marks.py:324-332`). So
`eos_to_first_heard_ms` on the reply row is **attach → first heard**, not
end-of-utterance → first sound.

**All values are POSITIVE — 1,053.5, 1,381.3, 1,459.6, 1,632.1, 1,333.5 and
3,682.0 ms.** The `playback.py:436-441` regression (300 of 303 rows negative
for six days, results 95 Part A) is **not** recurring on this process. Nothing
was averaged away; the six values are listed.

**The true end-of-utterance → first-sound leg is not computed by anything
today.** It has to be assembled across the `speech_end_key` join, as
(reply `anchor_ts` + `eos_to_first_heard_ms`) − (mic `anchor_ts`):

| turns | eos (mic `anchor_ts`) | reply `anchor_ts` (attach) | attach-anchored | **true leg** |
|---|---|---|---|---|
| 7581/7582 | 16:40:13.682Z | 16:40:15.114Z | 1,381.287 ms | **2,813 ms** |
| 7583/7584 | 16:40:23.878Z | 16:40:25.276Z | 1,459.600 ms | **2,858 ms** |

**The attach-anchored number understates the leg by ~1.4 s** (1,432 and
1,398 ms of commit + admit + build sit between the two anchors). Recorded as an
instrument item in §C.6.6 and in `docs/rules/turn-latency-invariants.md`.

Turn 7580 has no eos: it is the arrival wake and there was no utterance, so
1,053.5 ms is attach → first heard and there is no true leg to compute.

### C.1.6 `opens_with_promise` — task 104 item 4's first live rows

`tool_loop` ledger row, written by `RunEngine._record_tool_loop`;
`turn/engine.py:4115` sets
`TOOL_LOOP_OPENS_WITH_PROMISE: opens_with_promise(run.text)`.

Every `tool_loop` row written since the 11:11:45Z restart carries the key
(the contract change landed), and **`opens_with_promise` is false on 8 of 8**:

| ts | run | `opens_with_promise` | `calls` | `iterations` | `request1_finish_reason` |
|---|---|---|---|---|---|
| 16:40:05.321Z | `r76f2e75a210d` | false | 0 | 0 | `stop` |
| 16:40:17.266Z | `rb3f27e0adbc9` | false | 0 | 0 | `aborted:first_clause` |
| 16:40:27.606Z | `r95499549c494` | false | 0 | 0 | `aborted:first_clause` |
| 16:40:58.704Z | `r83bb95c3ce2a` *(`reachy-iv`)* | false | 0 | 0 | `stop` |
| 16:44:12.615Z | `rc35d676efa3a` | false | **2** | 2 | `aborted:first_clause` |
| 16:45:11.861Z | `r4cb091b5088b` | false | **2** | 2 | `aborted:first_clause` |
| 16:46:14.898Z | `r1d97d6bd15b5` | false | 0 | 0 | `aborted:first_clause` |
| 16:46:29.035Z | `rd285a090cd12` | false | **1** | 1 | `aborted:first_clause` |

**n = 8. That is the number, and no rate is read into it.** A conditional rate
(`opens_with_promise AND calls = 0`) needs a population this is far too small
to be, and the base-rate rule in CLAUDE.md applies: a population that cannot
be rebuilt is not a base rate. What the eight rows support is the weaker and
still useful statement that **the `prompts/TOOLS.md` change has not been
contradicted** — zero promise-openings, and the three turns that needed tools
made their calls.

### C.1.7 `room_block` — the block reached the model

`turn_request.room_block`, built at `turn/rows.py:646` from
`engine._note_room_block` (`turn/engine.py:3738`), read off the **fitted** tail
slot so a block the tail budget trimmed reads as trimmed.

Non-empty and non-trimmed on all three turns: `chars` 274 / 273 / 272,
`scene_chars` **41** on each, with distinct `sha` and `scene_sha` per turn
(later turns: `chars` 326/322/321, `scene_chars` 85). The room-and-scene block
was rendered and reached the model on every one of his turns.

## C.2 Presence during his turns — no fault, and the premise that said there was

The read was briefed on the hypothesis that perception had not registered him:
`person.arrive` count since the 08:34:33.639Z `person.leave` reading **0**
while he was demonstrably in the room. **That hypothesis is refuted, and the
premise behind it was an instrument fault** (§C.6.1).

### C.2.1 What the gate actually read, per turn

The per-turn carrier is the **`turn_admitted`** ledger row:

    WITH r AS (SELECT ts, CASE WHEN json_type(json)='text'
                            THEN json_extract(json,'$') ELSE json END AS j
                 FROM ledger
                WHERE ts >= '2026-09-25T16:39:00' AND ts <= '2026-09-25T16:47:00')
    SELECT ts, json_extract(j,'$.turn_id'), json_extract(j,'$.n_present'),
           json_extract(j,'$.n_present_fresh'), json_extract(j,'$.room_age_s'),
           json_extract(j,'$.trigger'), json_extract(j,'$.speaker')
      FROM r WHERE json_extract(j,'$.event')='turn_admitted' ORDER BY ts;

| turn id | ts | `n_present` | `n_present_fresh` | `room_age_s` | `trigger` | `speaker` |
|---|---|---|---|---|---|---|
| **7579** | 16:40:03.172Z | **1** | 0 | *(null)* | **presence** | — |
| **7581** | 16:40:14.270Z | **1** | **1** | 0.599 | voice | speaker_1 |
| **7583** | 16:40:24.479Z | **1** | **1** | 0.354 | voice | speaker_2 |
| 7587 | 16:43:50.222Z | 1 | 1 | 0.620 | voice | speaker_1 |
| 7589 | 16:44:48.598Z | 1 | 1 | 0.146 | voice | speaker_2 |
| 7591 | 16:46:12.790Z | 1 | 1 | 0.773 | voice | — |
| 7593 | 16:46:15.970Z | 1 | 1 | 0.537 | voice | speaker_1 |

**`n_present_from` (`turn/gates.py:512-524`) did not take the blind path.** Its
fallback returns 1 when the room mapping is absent or `now - room.ts > fresh_s`;
`n_present_fresh = 1` with `room_age_s` 0.146–0.773 s says the snapshot was
fresh and the 1 is a real count. `solo = n_present <= 1` (`gates.py:900`) was
therefore true **because he was genuinely alone**, and at `gates.py:1511-1513`
the gate returned `Ruling(False, "floor:solo")` — through on the solo path, not
the name bypass and not the fail-open.

Corroborated independently by a different column: **`runs.gate` reads
`presence:present rest:awake floor:solo`** on every voice run from 16:40:14
onward. `presence:present` is `gates.py:509` returning `"present"` — not
`"camera-dark"` and not `"nobody-visible"`.

`n_present_fresh = 0` with `room_age_s` NULL on **7579** is the row being
honest about a path it did not walk: that turn's gate is `gates:not-voice`, the
floor gate never ran, and no `RoomSeen` snapshot was taken.

### C.2.2 What is NOT on the row, and must not be substituted

`RoomSeen.as_json()` (`brain/src/brain/turn/why.py:227-239`) emits exactly four
keys — `n_present`, `n_present_fresh_s`, `n_present_fresh`, `room_age_s`.
**`people` and `unknowns` are consumed inside `n_present_from`
(`gates.py:512-524`, via `_count` at `:446-456`) and are never persisted
separately on any per-turn row.** `turn_request.room_block` carries
`chars`/`sha`/`scene_chars`/`scene_sha` only, deliberately, because the roster
is his. And `state` holds one CURRENT row per key with no ledger history.

**So there is no stored snapshot of `room_now` at 16:40, and a later read of
`state.room_now` is not one.** The split can be **inferred**:
`person.identity_resolved` fired at 16:39:58.424Z with a non-null `identity`
(`typeof` = `text`), 4.75 s before turn 7579, so the tracked person was
identity-resolved — a named person, not an unknown — before he spoke; with
`n_present = 1` that gives `people = 1, unknowns = 0`. **That is an inference
from the transition events plus the sum, not a stored field, and is labelled as
one.**

If the breakdown is wanted on the row it is a one-line contract change to
`why.py:227-239` adding `people` and `unknowns` as COUNTS. Counts only, no
roster, so it clears the privacy rule. Recorded as an option, not taken.

### C.2.3 The arrive edge fired, and the whole chain worked

| ts | row | detail |
|---|---|---|
| 08:34:33.639Z | `person.leave` | `present_s` 719.949 |
| **16:39:54.945Z** | **`person.enter`** | `pid` set, `retired_from` set, `identity` null |
| 16:39:56.890Z | `person.enter` | second track |
| **16:39:58.424Z** | **`person.identity_resolved`** | `identity` non-null (`typeof` text), `was_key` set |
| 16:39:58.426Z | `wake` | `kind='arrival:<name>'`, **`away_s` 29,166.872** (8.102 h), `delivered` 0, `why_not` "no wake transport for a second process" |
| **16:40:03.169Z** | **`wake_delivered`** | `kind='arrival:<name>'`, `spoke` 1, `why` "submitted", `run_id` `r76f2e75a210d`, `admission` "run_now" |
| 16:40:04.888Z | `person.enter` | third track |
| 16:40:37.902Z | `person.leave` | `present_s` 43.733 |

`r76f2e75a210d` is turns **7579/7580** — the robot's opening line. The
arithmetic closes: 08:34:33.639Z + 29,166.9 s = 16:39:58.4Z.

**A fresh `person.enter` was the correct edge, and a `person.reappear` would
have been the bug.** `PERSON_ENTER_REFRACTORY_S = 600.0`
(`perception/src/perception/people.py:147`, guarded at `:715` and `:751`) turns
a same-pid return **within 600 s** into `person.reappear`. His absence was
29,167 s — **48.6× the refractory** — so the refractory had long expired.

### C.2.4 Arrival-wake latency: 4.74 s, bounded by a shared 10 s poll

`delivered = 0` with `why_not = "no wake transport for a second process"` on
the perception-side row is **the field recording the architecture honestly, not
a failure**: `perception/src/perception/room.py:454` writes that literal, and
`perception/src/perception/replay.py:549-552` states it in full — "the brain
has no wake transport for a second process (results 31 B.3.9)". Perception has
never been able to deliver a wake. **The brain's own presence consumer
(`brain/mind_loop/presence.py:101,320`) is the DESIGNED delivery path and the
only one; it is not a fallback covering a dead primary, and must not be read as
one.**

What is worth recording is the **measured characteristic**:

> the wake was minted at **16:39:58.426Z** and delivered at **16:40:03.169Z** —
> **4.74 s** — bounded by the consumer's **10 s** poll, **not** by identity
> resolution, which had already completed at 16:39:58.424Z, **2 ms before the
> mint**.

`TICK_S = 10` (`brain/src/brain/mind_loop/loop.py:93`); the presence consumer
is registered at `:1068` as `name=PRESENCE_JOB, every_s=TICK_S,
handler=PRESENCE_JOB, misfire="skip"`, with `PRESENCE_JOB = "mind_presence"`
(`:90`) and handler `tick_presence` (`:695`, wired at `:969`). The constant's
own comment (`:92`) cites `IV:83` `TICK_INTERVAL_S`, 10 s, "the tick floor was
a model-speed bound" — **the 10 s was chosen for model speed, not for presence
latency.** (Source read and figures supplied by the orchestrating session;
corroborated on this box by the scheduler's own lines, `job mind_presence
success` at 16:45:03, 16:45:13 and 16:45:23.)

Under a uniform arrival within the tick the expected latency is **5.0 s with a
10 s worst case**, and **4.74 s is one observation consistent with that, not a
distribution.** It is not averaged, projected, or called typical.

**`TICK_S` is shared**, and that is the part that makes this actionable later:
`mind_route`, `mind_appraise`, `mind_residents` and the rest are all registered
`every_s=TICK_S`, so lowering the constant moves every mind-loop job, not just
presence. A targeted lever would be a **separate cadence for `PRESENCE_JOB`
alone**. That is the shape of the option; **no value is recommended and nothing
was changed** — this is a results file, not a fix.

It cost nothing here: Ryan's first word landed at 16:40:14, eleven seconds
after the mint.

### C.2.5 The motion rows, and what they do not establish

`sev_call` rows with `trigger='motion'` since the 08:34:33.639Z leave:
**100 as of 2026-09-25T16:55:34Z** (the count is still rising; a count of this
is a reading with a time on it, not a constant).

    WITH r AS (SELECT ts, CASE WHEN json_type(json)='text'
                            THEN json_extract(json,'$') ELSE json END AS j
                 FROM ledger WHERE source='perception'
                  AND ts >= '2026-09-25T08:34:33')
    SELECT COUNT(*) FROM r
     WHERE json_extract(j,'$.event')='sev_call'
       AND json_extract(j,'$.trigger')='motion';

Two of them sit at 14:37:39.079Z and 14:41:02.227Z; the rest begin at
16:39:59.031Z and run continuously at 4–12 s spacing. **They do bracket
16:40:03–16:40:27** (16:39:59.031, 16:40:07.605, 16:40:11.565, …).

**They are not asserted to be him.** What establishes his presence is the
`person.enter` at 16:39:54.945Z and the `person.identity_resolved` at
16:39:58.424Z — 4.1 s before the first motion call — and the fresh `n_present`
of 1 on every turn. The motion rows are consistent with that and prove nothing
on their own.

### C.2.6 The gist was running, and the room block was not empty

`gist_call` rows in the window, all `ok = 1`: 16:39:05 (18 chars, 6 completion
tokens), 16:41:05 (107 / 26), 16:42:05 (164 / 34), 16:43:05 (62 / 17),
16:46:05 (73 / 19). The three `gist_skipped` rows give
`reason = 'run_queued'` (16:40:04) and `'run_streaming'` (16:44:05, 16:45:04) —
**skipped because a turn was in flight, not because the room was empty.**

**Whether the gist's sentence says the room is empty cannot be reported here:
it is scene text of his room and the privacy rule forbids reading it.** What
can be said is that the stage ran and succeeded, and that the block it fed
reached the prompt at 272–274 chars with a 41-char Scene line on every one of
his turns (§C.1.7).

## C.3 What this read owed and could not get

* **`second_pass_status` as a number.** No HTTP-status-bearing failure has
  occurred on this box. The field is NULL on every row, which is the contract
  and not an absence of a writer (§C.1.2), and the `second_pass_error` row at
  16:46:12.736Z proves the branch is live. **A numeric status remains
  unobserved**; it is not substituted with a 200.
* **`people` / `unknowns` during his turns.** Not stored per turn (§C.2.2).
  Inferred, labelled as inferred, not substituted with a later `state` read.
* **The true eos → first-sound leg as an instrument reading.** Nothing computes
  it; the two values in §C.1.5 were assembled by hand across the
  `speech_end_key` join and are stated as such.

## C.6 Instrument faults found in this read

All six are the same family CLAUDE.md keeps naming: **an instrument asked in
the wrong name, the wrong shape or the wrong population returns a plausible
answer rather than an error.** Two of them are mine.

### C.6.1 `person.arrive` has no writer anywhere in this store

The brief's "`person.arrive` count since the leave is 0" is a read of a key
that does not exist. The event is **`person.enter`**.

    -- all-time control, every source:
    WITH r AS (SELECT CASE WHEN json_type(json)='text'
                         THEN json_extract(json,'$') ELSE json END AS j FROM ledger)
    SELECT COUNT(*) FROM r WHERE json_extract(j,'$.event') LIKE '%arrive%';
    -- 0

Census, `source='perception'`, taken **2026-09-25T16:55:34Z**:

| event | today | all time |
|---|---|---|
| `person.enter` | **45** | 2,004 |
| `person.leave` | 25 | 930 |
| `person.identity_resolved` | 26 | 424 |
| `person.reappear` | 14 | 351 |
| *anything containing "arrive"* | **0** | **0** |

(An earlier run of the same query at ~16:47Z read `person.enter` 43 and
`person.leave` 24. Both were right when taken; a count carries its time.)

Source: `perception/src/perception/row_keys.py:277`
`PERSON_ENTER = "person.enter"`, and
`perception/src/perception/people.py:178` lists the whole room-event
vocabulary. `grep -rn "person\.arrive\|ARRIVE" perception/src brain/src`
returns only prose about frames arriving.

**Second half of the same fault: a transition event's absence is not a state.**
`person.enter`/`leave`/`reappear` are edges; presence is `state.room_now`. The
same shape as `runs` holding one row per state TRANSITION, which CLAUDE.md
already names.

### C.6.2 `room_now.people` and `room_now.unknowns` are INTEGERS

Both are counts, not arrays. `json_array_length()` on a non-array returns
**0**, so a reader that asks for the wrong SHAPE gets a convincing "nobody in
the room" — the `pcm_sec`/`pcm_seconds` family with the key spelled right.
`turn/gates.py:446-456` `_count` documents both shapes deliberately (RRRobot
wrote a roster LIST; this store writes the count).

    SELECT json_type(json_extract(json,'$.people')),      -- integer
           json_type(json_extract(json,'$.unknowns')),    -- integer
           json_extract(json,'$.people'),                 -- 1
           json_extract(json,'$.unknowns'),               -- 0
           json_extract(json,'$.n_present')               -- 1
      FROM state WHERE key='room_now';

**The trap fires twice, not once** — both fields take it.

Also worth a line for the next reader: `state.room_now`'s **`ts` column** reads
`2026-09-06T13:03:52.999Z` while `updated_at` and the JSON's own `$.ts` are
current. The freshness of the row is `$.ts` (`room.py:26`: "`room_now.ts` is
the WALL CLOCK at the tick that produced the snapshot"), never the `ts` column.

### C.6.3 The motion count was briefed as 17

It was 38 by 16:47Z and **100 by 16:55:34Z** (§C.2.5). A rolling count quoted
without its time drifts out of true within minutes on a live box.

### C.6.4 `brain.log` timestamps use a SPACE, not a `T`

Mine. The store's `ts` is ISO with a `T`; `brain.log` writes
`2026-09-25 16:40:05,322`. A first grep for `^2026-09-25T16:4` over the slice
returned **zero lines and no error**, which would have read as "the seal never
deferred". Caught only by reading the log's own tail before believing the
zero — CLAUDE.md's rule that a reader returning zero is shown a window it must
find rows in. Every log figure in results 96 was re-taken with the space form.

### C.6.5 `last_row_id - 1` crosses the session boundary

Mine. The pre-lever control (results 96, this date) first asked "is
`fold.last_row_id - 1` in `history_row_ids`?" as a stand-in for "is the
previous assistant turn there?". It reported **3 misses**, all three false:
ids 7555/7556, 7575/7576 and 7585/7586 belong to `session_id='reachy-iv'`,
the inner voice, not `reachy`. Re-derived with an explicit same-session
predicate:

    (SELECT MAX(t.id) FROM turns t
      WHERE t.session_id='reachy' AND t.role='assistant' AND t.id < tr.last_row)

and the answer became **36 of 36 PRESENT**. This is CLAUDE.md's grouping rule
(results 44: a prompt that "shrank" was two sessions read as one) reappearing
in a new place, and it would have produced a false regression report against a
lever landed four hours earlier.

### C.6.6 `eos_to_first_heard_ms` on the reply row is attach-anchored

Not a fault in the field — the anchor is deliberate and the row names it — but
a gap in what anyone reading the field alone will conclude. The number
understates the true end-of-utterance → first-sound leg by ~1.4 s
(2,813 and 2,858 ms true against 1,381.3 and 1,459.6 attach-anchored), and
**nothing computes the true leg today**; it needs the `speech_end_key` join
across the mic and reply rows.

**All six values are positive**, so the `playback.py:436-441` negative
regression is not recurring.

## B.7 — the second-pass block bled into turns that never ran one, and it was my comment that lied

gx10-1's read: `stt_source='second_pass'` and `second_pass_ms=113.9`
**identical** on a 16:48Z voice turn and on wake-triggered turns at 17:20Z and
17:24Z that had no speech at all.

**The defect is one word.** `self._stt_source` is set in `_maybe_second_pass`
on the turn that runs a second pass, and the row builder **read** it. Nothing
cleared it, so every later row found the last one — a wake turn publishing a
voice turn's numbers under its own timestamp.

**The comment on that very line claimed the property it did not implement:**

    #: TASK 108, and taken with the rest of the turn's marks
    #: so it can never bleed into the next row.
    stt_source=self._stt_source,

I wrote that. It is read, not taken, and a reader checking the comment instead
of the code would have concluded the field was safe. That is worse than no
comment: the marks beside it really are taken
(`marks, self.marks = self.marks, {}`), so the claim was plausible.

**Same family as the `_audio_run_id` fallback results 95 removed**, and worth
naming as such: a value that survives its turn *on purpose*, consulted by a
turn it does not belong to. The fix is the same one — take it with the turn:

    def _take_stt_source(self) -> dict[str, Any] | None:
        block, self._stt_source = self._stt_source, None
        return block

So a turn that ran no second pass can only find `None`, and every second-pass
field on its row is NULL rather than the previous turn's value.

Two tests, both failing before (`session.py` stashed alone, tests kept): that
the block is **taken** and gone on the second ask, and that a wake-triggered
turn following a voice turn reads NULL on all seven fields.

`make lint` clean. `make test`: **6,261 passed, 0 failed.** Lands with B.6 at
gx10-1's next gated restart.

### C.7 — `stt_source` on a reply-side row is trustworthy only on VOICE turns (2026-09-25 17:5xZ)

**Caveat on C.1's table, added after the table was published.** C.1's turns are
all genuine voice turns and **its numbers stand**. What follows is a limit on
reading that column anywhere else, until 108 B.7 lands on gx10-2.

The reply-side `turn_marks` row takes `stt_source`, `second_pass_status`,
`second_pass_ms` and `texts_differ` **by copy from the mic-side row** over the
`speech_end_key` join (task 95 B.5). **When no mic-side row joins for that turn,
the copy carries the LAST KNOWN VALUE forward instead of writing NULL.**

Measured on this box, same day:

| ts | side | reason | `stt_source` | `second_pass_ms` |
|---|---|---|---|---|
| 16:48:09.767Z | mic | `tts_cancel` | `second_pass` | 113.9 |
| 16:48:14.490Z | reply | `audio_end` | `second_pass` | 113.9 |
| **17:20:09.531Z** | **reply** | `audio_end` | **`second_pass`** | **113.9** |
| **17:24:57.950Z** | **reply** | `audio_end` | **`second_pass`** | **113.9** |

The last two are **36 minutes** after the value they carry, on turns where no
STT ran at all: `SELECT … reason='final' AND run_id IS NULL` returns **zero
rows** after 16:48:09, and both turns were admitted `trigger='presence'` —
turn 7600 from the arrival wake at 17:20:00.876Z (`kind=arrival:Ryan`) and turn
7602 from a dwell wake at 17:24:43.375Z. The robot spoke to him; he did not
speak to it. The second pass had nothing to do, and gx10-2 correctly logged no
request at `:18804` in that window — the endpoint answers HTTP 404 in 0.9 ms,
so nothing was broken on the wire or in the unit.

**This is the `_audio_run_id` family** (task 95 Part A: a fallback that returns
the last value rather than absent put negative `eos_to_first_heard_ms` on 300 of
303 rows for six days). A join that falls back instead of returning NULL reports
a plausible number for something that never happened, and a plausible number is
harder to catch than a missing one.

**Ruled to gx10-2 as 108 B.7**: the reply-side copy writes NULL for every
second-pass field when no mic-side row joins for that turn, driven on a
wake-triggered turn that follows a voice turn, **seen to fail first**. Until it
lands, `stt_source` on a reply-side row is read only on turns with a mic-side
`final`.

**How this was found, because the route matters:** it was not found by reading
the column. It was found because a peer reported that gx10-2 had logged no
second-pass request while `turns` appeared to show recent conversation, and the
two facts were reconciled rather than one of them believed. The apparent
conversation was my own misreading — rows counted in `turns` for `session_id
='reachy'` without reading `source` or the admitting trigger, so two
wake-triggered user rows with no speech behind them were reported as his. The
contradiction that error created is what exposed the carry-forward.
