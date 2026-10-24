# 267: is an assistant turn's stamp the start or the end of its speech

Box gx10-1, 2026-10-24. Brief
`docs/tasks/267-is-a-turn-s-stamp-the-start-or-the-end-of-speech.md`, read at
`origin/main` = `162f41a5`. Worktree `b267` from that commit. **`origin/main`
advanced to `6ba0ca17` during this run** (gx10-2 landed 264 and the planning
session amended brief 260); `162f41a5` is still an ancestor, this commit touches
one file, and the two new commits were checked against this file's subject —
264 moves personality.md row **4.3**, not 3.2, and the 260 amendment
corroborates §4 item 4 rather than contradicting anything here. Store read-only
(`file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro`), every query a
`SELECT`. A read brief: no restart, no knob, no turn sent to the robot's live
session.

**pytest NOT RUN**, deliberately: this brief changes no code path, so there is
no arm to red. Nothing in this file was produced by a test. (Any test command
quoted in this tree carries `-m "not live"`.) `make test`, `test-orders`,
`test-clock` and `four_gates.sh` were not run either.

**THE ANSWER IN ONE LINE.** `turns.ts` is the **START** side: it is stamped at
the run's terminal, which lands within about ±1 s of the reply's **first** PCM
chunk and 1 s to 10.5 s **before** its last. But the arithmetic 266 attached to
that branch is not 260's: **260's window is not based on `ts + spoken_ms`**, it
is based on a stamp the store already carries per reply, and from that stamp
the first of the 19 gaps is **30.754 s — outside** the 30 s window, not the
28.98 s the "start" branch predicted.

---

## 0. Citations

Every file cited below was read with `git show c3bfebc4:<path>`. Line numbers
are in tree `c3bfebc4`; blob hashes are given because a line number does not
survive a move. Each of these blobs is **byte-identical at `c3bfebc4` and at
`origin/main` (`162f41a5`)**, so the two trees cannot disagree about any line
quoted here:

| path | blob at `c3bfebc4` |
| --- | --- |
| `brain/src/brain/store/store.py` | `8ed00c8d5db2b1281a7c642bfbabe8062d11c0f4` |
| `brain/src/brain/turn/engine.py` | `2f8b628dabaacd0fd526ad48c3e32aff8ff64376` |
| `brain/src/brain/gateway_voice/session.py` | `2d749694d4c1caf04f4179ab4b6d36e6991248d8` |
| `brain/src/brain/gateway_voice/marks.py` | `892b2ba6019b10e9b6bf289c691a6cc007cefa1d` |
| `brain/src/brain/gateway_voice/tts.py` | `f3139ec68c1854deb8fe61763c1813532b5f6342` |
| `brain/src/brain/speaking_state.py` | `1a56634f29883335a817574a846ab66dc8198689` |
| `brain/src/brain/mind_loop/speech_outcome.py` | `f926c2ef066e7cd4b4b1d152f02c664c629cc8e9` |
| `brain/src/brain/turn/gates.py` | `2235075ca9e59cd241c9606b3f149f504ba2cc55` |
| `brain/src/brain/social/addressing.py` | `753f611bbf76eec295e966cb66835057814201b4` |
| `brain/src/brain/app.py` | `66e07e1cea0d631569bec026683dd38b53db2062` |

---

## 1. The writer (brief step 1)

### 1.1 `turns.ts` — the line that stamps it, and the event it marks

The caller **cannot supply `ts`**. `Store.append` reserves it and raises on an
attempt (`store.py:538-548`, `"{table}.{name} is written by the store, not the
caller"`), and stamps it itself from `utcnow()` **in the INSERT's parameter
list**:

- `brain/src/brain/store/store.py:277` — `def append(self, table, value, *, writer) -> int`
- **`brain/src/brain/store/store.py:284`** — `params: list[Any] = [utcnow(), writer, *payload.values()]`

So `turns.ts` is *the instant of the INSERT*, and the event it marks is
whatever the caller was doing at that instant. The caller is:

- `brain/src/brain/turn/engine.py:5162` — `def _persist_assistant_turn(self, run: Run) -> int`
- `brain/src/brain/turn/engine.py:5163` — `turn_id = self.store.append("turns", {...})`

and its one production call site is the run's terminal chokepoint:

- `brain/src/brain/turn/engine.py:4879` — `async def _finalize(...)`, docstring:
  *"The single terminal chokepoint. Idempotent; exactly one frame."*
- **`brain/src/brain/turn/engine.py:4917`** — `assistant_turn_id = self._persist_assistant_turn(run)`

**The event `turns.ts` marks is therefore none of the brief's four by name: it
is the RUN's TERMINAL** — the generation has stopped and the run row is being
closed. Of the four the brief offers it is nearest **first audio**, and it is
*before* it: `brain/src/brain/speaking_state.py:30-32` states the measurement —
*"On the live driven path the first PCM chunk of a reply arrives **0.41 to
0.59 s AFTER** the run's terminal (task 75 Part B, the eight calls of Part A,
every one of them)."* Section 2 re-measures that on ten 2026-10-23 replies and
gets the same sign.

It is emphatically **not** speech drained. The same file, `engine.py:5180-5181`,
says so in its own words about why a held mark exists: *"A barge-in reaches the
gateway seconds BEFORE the run terminates and this row is written."*

### 1.2 `turns.spoken_ms` — the line that writes it, and the quantity

Written by an **UPDATE after the row exists**, not by the append:

- `brain/src/brain/store/store.py:301` — `def set_speech_outcome(...)`
- **`brain/src/brain/store/store.py:340`** — `"UPDATE turns SET speech_outcome = ?, spoken_ms = ?, chunks = ? WHERE id = ?"`

Its value comes from the voice socket:

- **`brain/src/brain/gateway_voice/session.py:1046`** — `spoken_ms=self._audio_ms(),` (inside `_note_audio`)
- **`brain/src/brain/gateway_voice/session.py:1074`** — `def _audio_ms(self) -> int`

and `_audio_ms`'s own docstring (`session.py:1075-1083`) names the quantity and
its limit: *"`spoken_ms` is audio, not wall clock: 'the PCM seconds sent to the
Pi before `audio.end` or the cancel, at the sample rate, which is what the Pi
**could have** played'. ... **What the Pi *played* is still not ours to know**:
protocol v1 carries no `behind` or `underruns` back."*

So `spoken_ms` is a **DURATION of produced audio**, not an instant, and it is
the duration *sent*, not *played*. `ts + spoken_ms` is consequently a
**derived** quantity: a start-side instant plus a duration of a different
thing. It is nobody's stamp.

### 1.3 Does the store carry the `_note_speaking(False, DRAINED)` stamp? YES — twice, and one of the two has history

260's hook hangs off the falling edge of one predicate:

- **`brain/src/brain/gateway_voice/session.py:4175`** — `self._note_speaking(False, SPEAKING_REASON_DRAINED)`,
  the first statement of `_finish_turn` (`session.py:4163`)
- `brain/src/brain/gateway_voice/session.py:2382` — `def _note_speaking(self, busy, reason)` → `SpeakingWriter.note`
- `brain/src/brain/speaking_state.py:165` — `def note(self, busy, reason, *, session_id, run_id)`

**Store carrier A — `state.voice.speaking`, and it has NO history.**
`speaking_state.py:194` puts the wall clock of the edge on the row
(`SPEAKING_WRITTEN_WALL: now`, `now = float(self._now())`, `time.time`), and
`speaking_state.py:203` writes it:

```
store.set("state", SPEAKING_STATE_KEY, {"json": row}, writer=WRITER_NAME)
```

`state` is a **keyed** table (`store.py:247` `def set`, *"`ts` is the row's
creation time and never changes"*), so this is one row overwritten at every
edge. Measured:

```sql
-- AGENT=b267
SELECT s.key AS row_key, s.ts AS created_ts, s.updated_at, s.writer,
       j.key AS jkey, j.type AS jtype, j.value AS jval
  FROM state s, json_each(s.json) j WHERE s.key='voice.speaking' ORDER BY j.key;
SELECT COUNT(*) AS rows_named_voice_speaking FROM state WHERE key='voice.speaking';
```

**ONE row.** `created_ts` 2026-09-23T22:52:28.095Z, `updated_at`
2026-10-23T21:44:47.679Z, writer `brain.gateway_voice`; `busy` false, `reason`
`reply_drained`, `seq` **6**, `run_id` `r0bf57c62d21c`, `written_wall`
**1792791887.67963**. A `seq` of 6 over a month of replies is the overwrite
made visible. **This carrier cannot answer a question about 2026-10-23 20:05Z**
— it holds one edge, the most recent.

**Store carrier B — the `ledger` `turn_marks` row's own `ts`, and this one has
full history. THIS IS THE INSTRUMENT.** `_finish_turn` is a **synchronous**
method (`session.py:4163`, `def`, not `async def`; grep for `await` over
`4163-4310` returns nothing), and between the DRAINED edge at `:4175` and its
ledger write at **`session.py:4305`** (`written = self.ledger(row)`) it does
nothing but take fields off `self`. That sink is
`marks.py:532` `store_marks_sink` → `marks.py:550-552`
`store.append("ledger", {...})` → `store.py:284` `utcnow()`. So the
`turn_marks` row's `ts` is the DRAINED instant, **per reply, append-only**.

**Cross-validated, and the check is the one run where both carriers survive.**
For `r0bf57c62d21c`, carrier A's `written_wall` 1792791887.67963 is
2026-10-23T21:44:47.679Z, and carrier B's row is:

```sql
-- AGENT=b267
SELECT l.id, l.ts AS ledger_ts, json_extract(l.json,'$.run_id') AS run_id,
       json_extract(l.json,'$.reason') AS reason,
       json_extract(l.json,'$.anchor') AS anchor,
       json_extract(l.json,'$.anchor_ts') AS anchor_ts,
       json_extract(l.json,'$.pcm_seconds') AS pcm_seconds,
       round(json_extract(l.json,'$.marks_ms.last_audio'),1) AS last_audio_ms_off_anchor,
       round(json_extract(l.json,'$.marks_ms.first_audio'),1) AS first_audio_ms_off_anchor
  FROM ledger l
 WHERE l.source='gateway' AND json_extract(l.json,'$.event')='turn_marks'
   AND json_extract(l.json,'$.run_id') IN
       ('r0bf57c62d21c','r5b72dba82f88','r23438ac5b24c','r72a2947e7a8d')
 ORDER BY l.id;
```

| ledger id | `ledger_ts` (= DRAINED) | run_id | reason | anchor_ts | pcm_s | first_audio ms | last_audio ms |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2848818 | 2026-10-23T20:05:44.999Z | `r5b72dba82f88` | audio_end | 20:05:34.010Z | 7.61 | 5249.2 | 10850.4 |
| 2855446 | 2026-10-23T20:37:47.506Z | `r23438ac5b24c` | audio_end | 20:37:42.062Z | 5.94 | 1246.7 | 5443.8 |
| 2863310 | 2026-10-23T21:26:28.968Z | `r72a2947e7a8d` | audio_end | 21:26:19.794Z | 10.48 | 597.7 | 9058.2 |
| 2866687 | **2026-10-23T21:44:47.679Z** | `r0bf57c62d21c` | audio_end | 21:44:37.047Z | 12.05 | 555.5 | 10630.9 |

`21:44:47.679Z` from carrier B equals `21:44:47.679Z` from carrier A **to the
millisecond**. The denominator on that agreement is **1 of 1** — one run, the
only one for which both stamps still exist, because carrier A keeps no history.
That is a consistency check on the code reading above, not a sample.

**So the brief's conditional fires: the store DOES carry the DRAINED stamp, and
therefore `ts + spoken_ms` is NOT the instrument.** The instrument is the
`ledger` `turn_marks` row's own `ts`, joined to the turn on `run_id`.

### 1.4 The stamp 260's hook actually uses, followed to the line

- `brain/src/brain/app.py:3110` — `def _bind_speech_end_stamp(self, writer)`
- `brain/src/brain/app.py:3125` — `writer.bind_speech_ended(self._addressing_speech_ended)`
- `brain/src/brain/app.py:3127` — `def _addressing_speech_ended(self, reason) -> str | None` → `self.gates.note_speech_ended(reason)`
- `brain/src/brain/turn/gates.py:3009` — `def note_speech_ended(self, reason=None)`
- **`brain/src/brain/turn/gates.py:3038-3039`** — `step_speech_ended(self.addressing, now=self.clock.now())`
- `brain/src/brain/social/addressing.py:607` — `def step_speech_ended(state, *, now)`
- **`brain/src/brain/social/addressing.py:646`** — `state=dataclasses.replace(state, spoke_at=now)`

*(Checked, because a docstring naming a caller is checked for one that exists:
`gates.py:3013` names `app._bind_speech_end_stamp` and that method **does**
exist, at `app.py:3110`, with the bind inside it at `:3125`. The citation
holds.)*

The window itself: `addressing.py:86` `REPLY_WINDOW_S = 30.0`, and
`addressing.py:210-225` `inside_window` is a **strict** `<`:
`return (now - self.spoke_at) < REPLY_WINDOW_S`.

**260's base is the instant the hook fires, which is the DRAINED edge — carrier
B's instant — and nothing else.** It is not `ts`, and it is not
`ts + spoken_ms`.

### 1.5 Produced is not played: there are THREE instants, not two

`spoken_ms` is **produced** audio (§1.2, and CLAUDE.md). The room is a third
quantity, and `marks.py:338-350` says why it is not on the `turn_marks` row:
*"this row is written when the gateway stops sending, and the Pi's
`speaker_report` -- the only measurement of what the device was given -- lands
**1.5 to 2.0 s later**, after the device has drained."* It points at the
`body.speaker` row's `played_s`, joined on `run_id`.

That row exists, under `source='gateway'` (not `source='body'` — my first
census used `source='body'` and returned empty; corrected):

```sql
-- AGENT=b267
SELECT l.source, COUNT(*) AS n, MIN(l.ts) AS first_ts, MAX(l.ts) AS last_ts
  FROM ledger l WHERE json_extract(l.json,'$.event')='body.speaker' GROUP BY l.source;
```

→ `gateway | 1276 | 2026-09-24T00:59:22.439Z | 2026-10-23T21:44:49.673Z`.

```sql
-- AGENT=b267
SELECT l.ts AS speaker_row_ts, json_extract(l.json,'$.run_id') AS run_id,
       json_extract(l.json,'$.frame_ts') AS frame_ts,
       json_extract(l.json,'$.played_s') AS played_s,
       json_extract(l.json,'$.samples_out') AS samples_out,
       json_extract(l.json,'$.underruns') AS underruns,
       json_extract(l.json,'$.end_reason') AS end_reason
  FROM ledger l
 WHERE l.source='gateway' AND json_extract(l.json,'$.event')='body.speaker'
   AND json_extract(l.json,'$.run_id') IN
       ('r0bf57c62d21c','r5b72dba82f88','r23438ac5b24c','r72a2947e7a8d',
        'rea6db1c69ab0','r81ca0c741c21')
 ORDER BY l.ts;
```

| `frame_ts` (room drained) | run_id | `played_s` | `samples_out` | underruns | end_reason |
| --- | --- | --- | --- | --- | --- |
| 2026-10-23T20:05:28.443Z | `r81ca0c741c21` | 5.248 | 83968 | 1 | drained |
| **2026-10-23T20:05:46.928Z** | **`r5b72dba82f88`** | **7.68** | 122880 | 1 | drained |
| 2026-10-23T20:37:49.304Z | `r23438ac5b24c` | 6.016 | 96256 | 1 | drained |
| 2026-10-23T21:06:10.719Z | `rea6db1c69ab0` | 1.408 | 22528 | 1 | drained |
| 2026-10-23T21:26:30.920Z | `r72a2947e7a8d` | 10.56 | 168960 | 1 | drained |
| 2026-10-23T21:44:49.674Z | `r0bf57c62d21c` | 12.096 | 193536 | 0 | drained |

**The three instants, for the one reply 266's 19 gaps are measured against
(`r5b72dba82f88`, turn 10920):**

| # | quantity | instant | what it is |
| --- | --- | --- | --- |
| 1 | `turns.ts` | **20:05:39.162Z** | the run's terminal; ~0.1 s before the first PCM chunk |
| 2 | **DRAINED** (`turn_marks.ts`; carrier A's `written_wall`; **260's base**) | **20:05:44.999Z** | the gateway's pipeline emptied — last PCM handed to the socket |
| 3 | room drained (`body.speaker.frame_ts`) | **20:05:46.928Z** | the Pi's device finished playing, `played_s` 7.68 |
| — | *derived:* `ts + spoken_ms` | *20:05:46.772Z* | *not a stamp; a start-side instant plus a produced-audio duration* |

**260's hook reads #2.** #2 is **1.929 s earlier than #3** on this reply, which
is inside the `marks.py` figure's 1.5–2.0 s. So the window the record describes
as running from "the robot finishing a sentence" in fact starts when the
gateway stops **feeding** the Pi, about two seconds before the room goes quiet.
`ts + spoken_ms` lands 0.156 s short of #3 on this reply — by coincidence a
*better* estimate of the room than 260's own base is, because its two errors
(a start-side base, a produced-not-played duration) point opposite ways and
nearly cancel. That coincidence is why 266's conditional looked decidable from
`ts` and `spoken_ms` alone and was not.

---

## 2. The cross-check on data (brief step 2)

Surface first, as the rule requires — the key list with each member's type,
command published:

```sql
-- AGENT=b267
SELECT j.key, j.type, COUNT(*) FROM ledger l, json_each(l.json) j
 WHERE l.source='gateway' AND json_extract(l.json,'$.event')='tts_trace'
   AND l.ts >= '2026-10-20' GROUP BY j.key, j.type ORDER BY j.key;
```

→ `chunk_fields` array ×257 · `chunks` array ×257 · `clauses` array ×257 ·
`client_msg_id` null ×257 · `drive` false ×257 · `driven` true ×257 · `event`
text ×257 · `reason` text ×257 · `run_id` text ×256 / null ×1 · `sample_rate`
integer ×257 · `session_id` text ×257 · `socket_id` text ×257 · `t0_ts` text
×257 · `totals` object ×257. **14 keys, 257 rows.**

```sql
-- AGENT=b267
SELECT j.key, j.type, COUNT(*) FROM ledger l, json_each(l.json,'$.totals') j
 WHERE l.source='gateway' AND json_extract(l.json,'$.event')='tts_trace'
   AND l.ts >= '2026-10-20' GROUP BY j.key, j.type ORDER BY j.key;
```

→ `audio_s_per_wall_s` real ×254 / null ×3 · `audio_seconds` real ×257 ·
`bytes` int ×257 · `chunks` int ×257 · `chunks_recorded` int ×257 · `clauses`
int ×257 · `produce_ms` real ×254 / null ×3 · `t_engine_first_byte_ms` real
×254 / null ×3 · `t_first_chunk_ms` real ×254 / null ×3 · `t_first_request_ms`
real ×257 · `t_last_chunk_ms` real ×254 / null ×3 · `t_last_sent_ms` real ×254
/ null ×3 · `truncated` false ×257 · `wall_s_per_audio_s` real ×254 / null ×3.
**14 keys.**

`tts_trace.$.clauses` is **text-bearing** (`tts.py:502` puts `"text":
self.text[:CLAUSE_TEXT_MAX_CHARS]` on every clause). **No query in this file
selects `json` from a `tts_trace` row and no query touches `$.clauses`**; every
field read is named, and all of them are integers, reals or ISO stamps. Counts
and millisecond figures only (decision 107).

The trace's own stamps, per `tts.py:547-553` and `:749-751`: `t0_ts` is the ISO
wall clock of `t0`, *"the first clause's request"*; every `totals.t_*_ms` is
milliseconds since `t0` on the monotonic clock. So the trace's **first-audio**
stamp is `t0_ts + totals.t_first_chunk_ms` and its **last-chunk** stamp is
`t0_ts + totals.t_last_sent_ms`.

The join is 1:1 and its cardinality was checked before any row was read:

```sql
-- AGENT=b267
SELECT t.id, COUNT(*) AS n_traces FROM turns t JOIN ledger l
  ON l.source='gateway' AND json_extract(l.json,'$.event')='tts_trace'
 AND json_extract(l.json,'$.run_id') = t.run_id
 WHERE t.role='assistant' AND t.ts >= '2026-10-20'
 GROUP BY t.id HAVING COUNT(*) > 1;
```

→ **no rows**: no turn has two traces. Coverage: **250** of the **307**
assistant rows since 2026-10-20 have one (`COUNT(DISTINCT t.id)` = 250;
`SELECT COUNT(*) FROM turns WHERE role='assistant' AND ts >= '2026-10-20'` =
307). The ten below are the ten most recent of those 250, not a pick.

```sql
-- AGENT=b267
WITH tr AS (
  SELECT t.id, t.run_id, t.ts AS turn_ts, t.spoken_ms,
         julianday(t.ts)*86400.0 AS ts_s,
         julianday(json_extract(l.json,'$.t0_ts'))*86400.0
           + json_extract(l.json,'$.totals.t_first_chunk_ms')/1000.0 AS first_audio_s,
         julianday(json_extract(l.json,'$.t0_ts'))*86400.0
           + json_extract(l.json,'$.totals.t_last_sent_ms')/1000.0  AS last_chunk_s
  FROM turns t JOIN ledger l
    ON l.source='gateway' AND json_extract(l.json,'$.event')='tts_trace'
   AND json_extract(l.json,'$.run_id') = t.run_id
  WHERE t.role='assistant' AND t.ts >= '2026-10-20'
    AND json_extract(l.json,'$.totals.t_last_sent_ms') IS NOT NULL
  ORDER BY t.id DESC LIMIT 10)
SELECT id, turn_ts, spoken_ms,
  round(first_audio_s - ts_s, 3) AS d1_firstaudio_minus_ts_s,
  round(last_chunk_s  - ts_s, 3) AS d2_lastchunk_minus_ts_s,
  round(last_chunk_s - (ts_s + spoken_ms/1000.0), 3) AS d3_lastchunk_minus_ts_plus_spoken_s
FROM tr ORDER BY id DESC;
```

| turn id | `turns.ts` | `spoken_ms` | **d1** first-audio − `ts` | **d2** last-chunk − `ts` | **d3** last-chunk − (`ts`+`spoken_ms`) |
| --- | --- | --- | --- | --- | --- |
| 10949 | 2026-10-23T21:44:37.039Z | 12050 | **+0.565** | **+10.477** | −1.573 |
| 10945 | 2026-10-23T21:26:19.656Z | 10480 | **+0.736** | **+9.117** | −1.363 |
| 10943 | 2026-10-23T21:06:08.810Z | 1330 | **+0.563** | **+1.076** | −0.254 |
| 10941 | 2026-10-23T20:37:44.278Z | 5940 | −0.970 | **+3.226** | −2.714 |
| 10920 | 2026-10-23T20:05:39.162Z | 7610 | **+0.098** | **+5.681** | −1.929 |
| 10918 | 2026-10-23T20:05:23.701Z | 5190 | −0.539 | **+3.137** | −2.053 |
| 10916 | 2026-10-23T20:04:47.869Z | 1040 | **+0.585** | **+0.940** | −0.100 |
| 10914 | 2026-10-23T20:04:42.185Z | 1200 | **+0.613** | **+1.200** | 0.000 |
| 10912 | 2026-10-23T20:04:33.330Z | 1420 | **+0.569** | **+1.099** | −0.321 |
| 10910 | 2026-10-23T20:04:24.516Z | 1420 | **+0.631** | **+1.257** | −0.163 |

**The sign and the spread settle it.**

- **d2 is positive on 10 of 10**, from +0.94 s to +10.48 s, and it tracks
  `spoken_ms`. The last PCM chunk of the reply leaves the gateway **after**
  `turns.ts`, always. **If `ts` were the end of speech this column could not be
  positive.**
- **d1 is within ±1 s on 10 of 10** (−0.970 to +0.736; eight positive and eight
  of those clustered 0.563–0.736). `turns.ts` sits essentially **at the first
  sound**. Were `ts` the end, d1 would be ≈ −`spoken_ms`, i.e. −1.0 s to
  −12.1 s. It is not, on any row.
- **d3 is ≤ 0 on 10 of 10** (−2.714 to 0.000): the gateway finishes *sending*
  slightly **before** `ts + spoken_ms`, because it runs up to ~2.7 s of audio
  ahead of real-time playback. This is the quantitative statement that
  `ts + spoken_ms` is not the send-side drain either.
- The two negative d1 rows (10941 −0.970, 10918 −0.539) are the longer
  multi-clause replies, where the first clause's TTS request precedes the run's
  terminal; they move `ts` later relative to `t0`, not earlier relative to the
  audio's end, and d2 stays firmly positive on both.

**AN INSTRUMENT SHARING A CLOCK WITH ITS SUBJECT, SAID PLAINLY.** `turns.ts`
(`store.py:284`, `utcnow()`), the `turn_marks`/`tts_trace` ledger `ts`
(`store.py:284`, same call) and `t0_ts` (`tts.py:749`, `now_wall` taken in
`_finish_turn`) are **all written by the same process on the same wall clock**.
Agreement between them is therefore **not corroboration of absolute time** and
is not offered as any. What the table measures is the **ordering and the
spacing of events on one clock**, which is exactly the question "is `ts` the
start or the end", and for that a shared clock is the right instrument rather
than a confound. The one quantity measured on a **different** host's clock is
`body.speaker.frame_ts` (the Pi's; `marks.py:159-161` notes the body's wall
clock *"is a different host's and is carried rather than converted"*), so §1.5's
1.929 s is a **cross-host** figure and carries whatever offset the two clocks
have. It is not relied on for the verdict.

---

## 3. The 19 gaps, recomputed (brief step 3)

The 19 are `turns.source='overheard'`, ids 10921–10939, and the full window is
printed rather than filtered so the surrounding rows are visible:

```sql
-- AGENT=b267
SELECT id, ts, role, source, run_id, speech_outcome, length(text) AS text_chars
  FROM turns WHERE ts >= '2026-10-23T20:05:00' AND ts <= '2026-10-23T20:38:30'
 ORDER BY ts;
```

→ 25 rows: assistant 10918 (20:05:23.701Z), user/voice 10919, **assistant 10920
at 20:05:39.162Z, `run_id` `r5b72dba82f88`, `speech_outcome` spoken**, then
**19 consecutive `source='overheard'` user rows 10921–10939 from
20:06:15.753Z to 20:37:27.371Z**, then user/voice 10940 and assistant 10941.
**No assistant row at all between 10920 and 10941** — so all 19 follow the one
reply, as 266 found. 266's figures are confirmed: 19 turns, 20:06:15Z–20:37:27Z,
`spoken_ms` 7,610, first gap from `ts` 36.591 s.

Bases: **A** = `turns.ts`; **B** = **the DRAINED stamp §1.3 names**, the
`turn_marks` ledger row's `ts` = 20:05:44.999Z — *this is the one 260 uses*;
**C** = the derived `ts + spoken_ms`; **D** = the room, `body.speaker.frame_ts`
= 20:05:46.928Z.

```sql
-- AGENT=b267
WITH b AS (SELECT
   julianday('2026-10-23T20:05:39.162Z')*86400.0 AS a_ts,
   julianday('2026-10-23T20:05:44.999Z')*86400.0 AS b_gatewaydrain,
   julianday('2026-10-23T20:05:39.162Z')*86400.0 + 7.610 AS c_ts_plus_spoken,
   julianday('2026-10-23T20:05:46.928Z')*86400.0 AS d_roomdrain)
SELECT t.id, t.ts,
  round(julianday(t.ts)*86400.0 - b.a_ts, 3)            AS gap_A_from_ts_s,
  round(julianday(t.ts)*86400.0 - b.b_gatewaydrain, 3)  AS gap_B_from_gateway_drain_s,
  round(julianday(t.ts)*86400.0 - b.c_ts_plus_spoken,3) AS gap_C_from_ts_plus_spoken_s,
  round(julianday(t.ts)*86400.0 - b.d_roomdrain, 3)     AS gap_D_from_room_drain_s
FROM turns t, b
WHERE t.source='overheard' AND t.ts >= '2026-10-23T20:06' AND t.ts <= '2026-10-23T20:38'
ORDER BY t.ts;
```

| turn id | `ts` | A from `ts` | **B from DRAINED (260's base)** | C from `ts`+`spoken_ms` | D from room drain |
| --- | --- | --- | --- | --- | --- |
| 10921 | 20:06:15.753Z | 36.591 | **30.754** | 28.981 | 28.825 |
| 10922 | 20:06:21.922Z | 42.760 | 36.923 | 35.150 | 34.994 |
| 10923 | 20:06:29.306Z | 50.144 | 44.307 | 42.534 | 42.378 |
| 10924 | 20:06:32.609Z | 53.447 | 47.610 | 45.837 | 45.681 |
| 10925 | 20:08:05.167Z | 146.005 | 140.168 | 138.395 | 138.239 |
| 10926 | 20:09:13.265Z | 214.103 | 208.266 | 206.493 | 206.337 |
| 10927 | 20:09:23.994Z | 224.832 | 218.995 | 217.222 | 217.066 |
| 10928 | 20:12:27.715Z | 408.553 | 402.716 | 400.943 | 400.787 |
| 10929 | 20:12:33.807Z | 414.645 | 408.808 | 407.035 | 406.879 |
| 10930 | 20:13:01.824Z | 442.662 | 436.825 | 435.052 | 434.896 |
| 10931 | 20:13:53.359Z | 494.197 | 488.360 | 486.587 | 486.431 |
| 10932 | 20:14:37.502Z | 538.340 | 532.503 | 530.730 | 530.574 |
| 10933 | 20:15:15.038Z | 575.876 | 570.039 | 568.266 | 568.110 |
| 10934 | 20:16:05.938Z | 626.776 | 620.939 | 619.166 | 619.010 |
| 10935 | 20:18:03.061Z | 743.899 | 738.062 | 736.289 | 736.133 |
| 10936 | 20:24:02.187Z | 1103.025 | 1097.188 | 1095.415 | 1095.259 |
| 10937 | 20:30:10.799Z | 1471.637 | 1465.800 | 1464.027 | 1463.871 |
| 10938 | 20:31:46.426Z | 1567.264 | 1561.427 | 1559.654 | 1559.498 |
| 10939 | 20:37:27.371Z | 1908.209 | 1902.372 | 1900.599 | 1900.443 |

**HOW MANY FALL UNDER 30 s, by base, over a denominator of 19:**

| base | under 30 s | of |
| --- | --- | --- |
| A — `turns.ts` | **0** | 19 |
| **B — the DRAINED stamp, which is what 260 reads** | **0** | **19** |
| C — `ts + spoken_ms` (derived; assumption stated) | **1** | 19 |
| D — the room (`body.speaker.frame_ts`, cross-host clock) | **1** | 19 |

**By the instrument step 1 names — base B, the stored DRAINED stamp — ZERO of
the 19 fall under 30 s, and the first misses by 0.754 s.**

The brief's fallback clause does not apply, because a stored DRAINED stamp
*was* found; but the C column is carried anyway, and **its assumption in the
same sentence as its result: C's one-under-30 reading (28.981 s) holds only if
one assumes the end of speech is `turns.ts` plus the produced-audio duration —
an assumption §1.2 and §2's d3 column both refute, since `ts` precedes the
first sound and the gateway's own send finishes up to 2.7 s short of that
sum.** D's one-under-30 reading (28.825 s) rests on the Pi's clock being
comparable to the brain's, which is not established here.

**266 IS CORRECT ABOUT THE BRANCH AND ITS ARITHMETIC DOES NOT FOLLOW.**
Results 266 §3 wrote: *"If the row's `ts` is the start of speech, the first gap
from speech END is **≈28.98 s — inside** the new 30 s window; if it is the end,
the gap is 36.59 s and **outside** it."* `ts` **is** the start side, so 266's
first branch is the right one — but the 28.98 s attached to it is
`ts + spoken_ms`, which is not 260's base. The true value on 260's own base is
**30.754 s, outside**. 266 was right to refuse the conclusion and right that
the file did not resolve it; the resolution is that the dichotomy had a third
arm.

---

## 4. Would 260's window have kept the conversation open through the first of the 19? (brief step 4)

**No — on 260's own instrument the first of the 19 arrived 30.754 s after the
stored end-of-speech stamp (2026-10-23T20:05:44.999Z), 0.754 s past the strict
`< 30.0 s` test at `addressing.py:225`, so the window had just expired; but
whether the *conversation* was still open at that instant is a different and
unestablished question, because the state had already gone `open → closed` by
`departure` at 20:05:55.732Z under the pre-260 rules, 260 was not live until
20:51:50Z that evening, and the counterfactual turns on a tick cadence and
presence readings this brief did not measure.**

The supporting reads for that sentence:

```sql
-- AGENT=b267
SELECT l.ts AS ledger_ts, json_extract(l.json,'$.ts') AS row_ts,
       json_extract(l.json,'$.from') AS state_from, json_extract(l.json,'$.to') AS state_to,
       json_extract(l.json,'$.reason') AS reason, json_extract(l.json,'$.overheard') AS overheard
  FROM ledger l WHERE l.source='social'
   AND json_extract(l.json,'$.event')='social.addressing'
   AND l.ts>='2026-10-23T19:50' AND l.ts<'2026-10-23T20:40' ORDER BY l.ts;
```

| `ts` | from → to | reason | `overheard` |
| --- | --- | --- | --- |
| 20:01:39.632Z | closed → opening | arrival | 1 |
| 20:01:47.962Z | opening → **open** | name | 0 |
| 20:04:31.957Z | open → open | name | 0 |
| **20:05:55.732Z** | **open → closed** | **departure** | 0 |
| 20:33:43.984Z | closed → opening | remark | 18 |
| 20:34:04.683Z | opening → closed | silence | 0 |
| 20:34:36.470Z | closed → opening | remark | 0 |
| 20:34:46.104Z | opening → opening | remark | 0 |
| 20:35:06.499Z | opening → closed | silence | 0 |
| 20:37:35.180Z | closed → opening | remark | 1 |
| 20:37:39.280Z | opening → open | reply | 0 |

Three things this establishes and one it does not.

1. **The state was OPEN, not CLOSED, at the drain edge**, so
   `step_speech_ended` would not have been the no-op its `addressing.py:640-641`
   guard makes of a CLOSED state: the base *would* have been re-stamped to
   20:05:44.999Z.
2. **What closed that conversation was a `departure`, at 20:05:55.732Z — 20.021
   s before the first of the 19 arrived.** The reply window is not what ended
   it.
3. **260 was not live.** Its commit `a937bb79` is authored
   **2026-10-23T20:11:27Z** — *after* the first of the 19 at 20:06:15.753Z —
   and was published live in `6b8a3cdf` at **2026-10-23T20:51:50Z**, after the
   last of the 19 at 20:37:27.371Z. Step 4 is therefore strictly a
   counterfactual, and its rows above are pre-260 behaviour. (Results 266 says
   the same of these turns: *"before 260 went live and are therefore not a 260
   result"*.)
4. **Not established:** whether, under 260, that departure close would have
   been *blocked*. `addressing.py:693` requires both `(now - absent_since) >=
   REPLY_WINDOW_S` **and** `not inside_window(now)`, and at 20:05:55.732Z with
   the base re-stamped `inside_window` would have been true (10.733 s < 30), so
   that particular tick would not have closed. Where the *next* qualifying tick
   would have landed depends on the tick cadence and on the presence readings
   through 20:06, neither of which this brief measured. **So the sentence above
   answers the window arithmetic, which is settled, and declines the state
   question, which is not.**

   **AND THE STORE CANNOT SUPPLY THE MISSING TERM, which is not my omission but
   a known gap.** The amendment to brief 260 dated **2026-10-24 02:28Z**, landed
   on `origin/main` at `6ba0ca17` *while this brief was being run* and read from
   origin rather than from any working copy, records it: *"`absent_for_s` is on
   0 of 313 `social.addressing` transition rows; it lives on `/health` only, and
   `absent_since` on a state row that keeps no history, so a departure close
   cannot be read back for how long the person was gone."* The 20:05:55.732Z row
   above is one of those 313. **The counterfactual therefore needs a quantity no
   stored row carries**, and the amendment queues the writer for gx10-2 after
   252 and 250. Until that lands, item 4 is unestablishable from the store by
   anyone, not merely unmeasured here.

---

## 5. The record (`docs/architecture/personality.md` section 3, row 3.2)

**No row of `docs/architecture/personality.md` moved, and the brief's condition
is why.** The brief moves row 3.2 *"if the finding changes what the record
says"*, and on reading it against the finding it does not.

Row 3.2 says the conversation opens *"on a reply within 30 seconds of the robot
finishing a sentence it started"*, citing 228, 259, 260 and Ryan's rulings 94
and 103. Checked clause by clause against §1 and §2: the window is 30 s
(`addressing.py:86`), its base is re-stamped at the end of the robot's speech
and not at the start (`addressing.py:646`, reached only from the falling edge of
the speaking predicate), and the robot's speech ending is the event that stamps
it. **Every clause of row 3.2 is true as written.** The finding of this brief is
about which STORE COLUMN reads that instant back — `turns.ts` does not, the
`turn_marks` ledger row's `ts` does — and row 3.2 makes no claim about either
column. A results-file finding about an instrument is not a change to the
architecture of record.

**The one clause that tempted a move, and why it was refused.** §1.5 measures
260's base at 1.929 s before the Pi's device finished playing, which would make
the window about 28 s from silence in the room rather than 30. Writing that into
the record would mean publishing, as architecture, a figure this same file lists
under §6.4 as **not established**: it is one reply, and it compares a
brain-clock stamp with a Pi-clock stamp with no measured offset between the
hosts. `marks.py:338-350` carries a prior 1.5–2.0 s for the same lag, which is
consistent and is quoted rather than re-derived — but a record sentence needs a
census with a denominator and a clock-offset term, and this brief measured
neither. The precision note therefore lives here, in §1.5, where its limits
travel with it.

If the planning session judges that ~2 s of device buffer belongs in the record,
the material for the clause is §1.5 and the census it still needs is named in
§6.4. Nothing was moved on this box, no knob was changed, and no claim about the
deployed window's length is altered.

---

## 5a. Corrections of my own, this run

1. **Three range citations were WRONG WHEN WRITTEN and were caught only by the
   merge-time re-read**, which is the third time this tree has recorded that
   variety. Every single-line citation above (34 of them) was re-read with
   `git show c3bfebc4:<path> | sed -n '<n>p'` before the commit and all 34
   held; the three that did not were multi-line quotes whose line numbers I
   had taken from a *surrounding* grep rather than from the quoted sentence:
   `speaking_state.py:36-38` → **`:30-32`** (the 0.41–0.59 s measurement),
   `engine.py:5172-5178` → **`:5180-5181`** (the barge-in sentence), and
   `marks.py:155-161` → **`:159-161`** (the body's own wall clock). A fourth,
   `marks.py:338-351`, named the comment's closing `"""` and was narrowed to
   `:338-350`. **The quoted text was right in all four cases and the address
   was not** — which is precisely why quoting is not a substitute for
   re-reading the line, and why these are logged rather than silently fixed.
2. **I censused `body.speaker` under `source='body'` first and got an empty
   result**, then reported nothing from it: the event is written under
   `source='gateway'` (§1.5 carries the corrected command and its 1276-row
   answer). An empty census over the wrong predicate reads exactly like an
   absent writer, and the only thing that separated them was running the
   source census (`GROUP BY l.source`) instead of trusting the name.
3. **I checked `gates.py:3013`'s docstring citation for a caller that exists**
   because this tree's rule says to, and on the first grep the bind at
   `app.py:3125` appeared to sit inside `_bind_social_speech` — which would
   have made the docstring stale. It does not: `app.py:3110` is
   `_bind_speech_end_stamp` and `:3125` is inside it. **The near-miss was
   mine, from reading a grep's context window as a function body**, and the
   docstring is correct. Recorded because a retraction can be as imprecise as
   the claim.

---

## 6. What this cannot establish

1. **ATTRIBUTION — FIRST, AND IT IS NOT MINE TO GIVE.** **Nothing in this file
   says whose any of those 19 turns were.** Not one gap, count or stamp here is
   evidence about a speaker. 19 is not the three Ryan's complaint names, and
   which of the 19 he meant — if any — is **his word**, already asked of him as
   decision 108. A `source='overheard'` row is a routing outcome, not a person;
   an overheard or refused count is **not** a deafness claim; and timing is
   never an address. Attribution would need his word or a `person.enter` read
   published with its query, and this file has neither and makes no attempt.
2. **Whether the robot mishandled anyone.** Not asked and not answered. The
   gaps above are gaps.
3. **Whether 260 would have *answered* that first turn.** §4 answers one
   arithmetic question — was the window open at that instant — and explicitly
   declines the state question behind it. Admission needs the addressing state
   at the tick, a roster read and a bid; none is measured here.
4. **The room's end of speech in general.** §1.5's 1.929 s is **one reply**, and
   it compares a brain-clock stamp against a Pi-clock stamp with no measured
   offset between the two hosts. `marks.py:338-350`'s 1.5–2.0 s is a prior
   measurement of its own, quoted, not re-derived. Any figure for "how far
   260's base sits ahead of silence in the room" needs a census with a
   denominator and a clock-offset term, and is not published here.
5. **Absolute time on any of these stamps.** §2 says it plainly: `turns.ts`, the
   ledger `ts` and `t0_ts` are one process's `utcnow()` on one clock. The table
   settles an *ordering*. It cannot and does not claim the clock is right.
6. **Anything about the live session's current behaviour.** No turn, probe or
   replay was sent to the robot; no restart; no knob read or written; the store
   was opened `mode=ro` and every statement against it was a `SELECT`.
7. **Carrier A beyond one row.** `state.voice.speaking` holds exactly one row at
   `seq` 6. The millisecond agreement in §1.3 has a denominator of **1 of 1**
   and is a consistency check on the code reading, not a sample of anything.
