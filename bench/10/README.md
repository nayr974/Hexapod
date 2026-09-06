# bench/10

Task 10's raw output, per part. `docs/results/10-turn-latency-and-hardening.md`
is the write-up; nothing here is a conclusion.

| path | what |
|---|---|
| `turn_chain.py` | Part A.2's instrument: the per-turn chain out of the store |
| `mic_feed.py` | Parts C.3 / D: the microphone stand-in, ten LibriSpeech turns |
| `pi_summary.py` | Parts C.3 / D: the Pi's `ws-speak summary` lines, joined |
| `inputs.tsv` | the ten inputs both decode modes feed, byte for byte |
| `stub_gateway.py` | a stub `/v1/realtime`, so the two above can be validated with no robot |
| `partA/` | Part A's defects and records |
| `partB/` | Part B's tokens |
| `partC/` | Part C's levers and the C.3 measurement |
| `partD/` | Part D's two decode modes |
| `runs/` | the C.3 / D measurement itself: `c3-continuous/` (ten turns, continuous), `d-paced/` (the first paced arm, stopped at turn 3 -- read its `BLOCK.md`), `COMPARISON.md`, `arm_table.py` |
| `runs/addendum/` | the three-arm rerun on the fixed build: `continuous/`, `paced/`, `paced_first_clause/`, ten turns each on the same ten inputs, `COMPARISON.md` first; plus `box_state.sh`, `ledger_audit.py`, `arm_summary.py` and `restart-final-off.txt` |

---

## Part A.2: the per-turn gateway record

The voice gateway writes **one `ledger` row per turn**, `source='gateway'`,
`json.event='turn_marks'`
(`brain/src/brain/gateway_voice/marks.py`, wired in `session.py`). It carries
the marks `VoiceSession` already collected and never read
(`bench/09/partD/SUMMARY.md`: "written and never read"), the bytes of PCM sent
to the Pi, the run id, the session id and the transcript length. `runs` has a
fixed column list and no `json` column (`docs/contracts/store.md`), so `ledger`
is where a per-reply record goes -- the same argument
`brain/turn/engine.py:_record_stripped_cues` makes for its row.

### The timebase, in one paragraph

The marks are `time.monotonic()`, which means nothing outside the process that
took them, so each row stores its marks as **milliseconds relative to that
turn's end of speech** plus one UTC wall-clock stamp for the anchor
(`anchor_ts`), which is what joins a row to the robot's journal. End of speech
has two anchors and the row says which it used:

* `anchor='speech_end'` -- the VAD's `speech_end` less the silence it had to
  hear first. The true end of speech. Present when VAD is running.
* `anchor='commit'` -- the endpointer's commit, which is end of speech **plus**
  the VAD hold (0.35 s in service). Task 09 subtracted that hold by hand to
  build its EOS column; a `commit`-anchored row is short by exactly it.

Rows from the two anchors are not one population. `turn_chain.py` prints which
anchors are in the set it summarised.

### The row

```json
{
  "event": "turn_marks",
  "run_id": "r0123456789ab", "session_id": "reachy",
  "socket_id": "9f2c1a77", "client_msg_id": "…",
  "reason": "audio_end", "drive": true,
  "anchor": "speech_end", "anchor_ts": "2026-09-07T07:14:32.811Z",
  "transcript_chars": 32, "transcript_words": 6,
  "pcm_bytes": 1128960, "pcm_seconds": 23.52, "sample_rate": 24000,
  "marks_ms": {"speech_end": 0.0, "first_partial": -812.0, "commit": 352.0,
               "final": 397.0, "submit": 408.0, "first_delta": 653.0,
               "first_clause": 1922.0, "first_audio": 3275.0,
               "last_audio": 28064.0},
  "chain": {"eos_to_first_partial_ms": -812.0, "eos_to_commit_ms": 352.0,
            "eos_to_final_ms": 397.0, "final_to_send_ms": 11.0,
            "send_to_first_delta_ms": 245.0,
            "first_delta_to_first_clause_ms": 1269.0,
            "eos_to_first_clause_ms": 1922.0,
            "first_clause_to_first_audio_ms": 1353.0,
            "eos_to_first_audio_ms": 3275.0, "audio_ms": 24789.0}
}
```

`reason` is why the row was written: `audio_end` (the turn's audio ended),
`final` / `rejected` (a socket that is not driving turns: the transcript half
is all it has), `aborted` / `error` (the run's terminal state), `tts_cancel`,
`barge_in`, `closed` (the socket went; this is how the Pi's per-reply TTS
socket ends its reply). A mark the turn never reached is absent from
`marks_ms` and `null` in `chain` -- an aborted turn writes the row it has.

**Two sockets, two rows, on the deployed topology.** Contract 2.3: the Pi keeps
one microphone socket and opens a socket per TTS reply. The microphone socket's
row carries end of speech, first partial, commit and final and stops there
(`reason='final'`); the reply's row carries first audio sent, last audio sent
and `pcm_bytes` (`reason='closed'`), with no run id, because that socket never
saw the turn. Join them on `anchor_ts`. A `?drive=1` socket carries the whole
chain in one row **when it is the only speaker**; with the Pi attached as a
driven speaker there are still two rows for the turn, both with the run id, and
the join is the one "Part C.3 / D measurement" below describes. `role` in
`turn_chain.py`'s table says which row is which: `mic` (neither flag, the Pi's
microphone), `drive`, `driven`.

### The SQL

The chain per turn, newest last:

```sql
select json_extract(json,'$.anchor_ts')                    as end_of_speech,
       json_extract(json,'$.anchor')                       as anchor,
       json_extract(json,'$.run_id')                       as run_id,
       json_extract(json,'$.transcript_chars')             as chars,
       json_extract(json,'$.chain.eos_to_final_ms')        as eos_to_final_ms,
       json_extract(json,'$.chain.eos_to_first_clause_ms') as eos_to_tts_req_ms,
       json_extract(json,'$.chain.eos_to_first_audio_ms')  as eos_to_audio_ms,
       json_extract(json,'$.chain.audio_ms')               as audio_ms,
       json_extract(json,'$.pcm_seconds')                  as pcm_s
  from ledger
 where source = 'gateway'
   and json_extract(json,'$.event') = 'turn_marks'
 order by id;
```

p50 and p95 of the two numbers task 09 reported (2.07 s to the first TTS
request, 5.03 s to first audio), over the turns that produced audio. SQLite has
no percentile function, so it is a window over the ordered set -- nearest rank,
the same rule `bench/09` used:

```sql
with turns as (
  select json_extract(json,'$.chain.eos_to_first_clause_ms') as tts_req_ms,
         json_extract(json,'$.chain.eos_to_first_audio_ms')  as audio_ms
    from ledger
   where source = 'gateway'
     and json_extract(json,'$.event') = 'turn_marks'
     and json_extract(json,'$.chain.eos_to_first_audio_ms') is not null
),
ranked as (
  select tts_req_ms, audio_ms,
         row_number() over (order by tts_req_ms) as r_req,
         row_number() over (order by audio_ms)   as r_aud,
         count(*)    over ()                     as n
    from turns
)
select n,
       max(case when r_req = max(1, cast(round(0.50 * n + 0.5) as int)) then tts_req_ms end) / 1000.0 as tts_req_p50_s,
       max(case when r_req = max(1, cast(round(0.95 * n + 0.5) as int)) then tts_req_ms end) / 1000.0 as tts_req_p95_s,
       max(case when r_aud = max(1, cast(round(0.50 * n + 0.5) as int)) then audio_ms   end) / 1000.0 as audio_p50_s,
       max(case when r_aud = max(1, cast(round(0.95 * n + 0.5) as int)) then audio_ms   end) / 1000.0 as audio_p95_s
  from ranked
 group by n;
```

Add `and json_extract(json,'$.run_id') is not null` to keep the Pi's
per-reply TTS-socket rows out of a driven-turn population, `and json_extract(json,'$.anchor') = 'speech_end'` to either query to keep
the two anchors out of one population, and `and ts >= '2026-09-07'` to scope a
run.

### The script

`turn_chain.py` is the same two queries with the formatting done for you.
stdlib `sqlite3` only, and it opens the file `mode=ro`, so it is safe to run
against the live brain's store while the brain owns it for writing.

```
python3 bench/10/turn_chain.py                        # ~/.local/share/hexapod/hexapod.db
python3 bench/10/turn_chain.py path/to/hexapod.db     # any store
python3 bench/10/turn_chain.py --since 2026-09-07 --session reachy
python3 bench/10/turn_chain.py --turns-only --limit 10      # the last ten driven turns
python3 bench/10/turn_chain.py --spoken-only --csv rows.csv # and keep the rows
python3 bench/10/turn_chain.py --json                       # everything, unformatted
python3 bench/10/turn_chain.py snap.sqlite --runs run_ids.txt  # one mic_feed.py pass
python3 bench/10/turn_chain.py snap.sqlite --runs run_ids.txt --role driven
```

```
           end of speech      anchor             run      reason   chars   eos>final   final>send   send>delta   eos>tts req   eos>audio     audio    pcm s
------------------------  ----------  --------------  ----------  ------  ----------  -----------  -----------  ------------  ----------  --------  -------
2026-09-06T08:14:49.609Z      commit   r0123456789ab   audio_end      32       0.000        0.001        0.000         0.001       0.001     0.001     1.34
…
span                           n       p50       p95       min       max
eos -> final                   3     0.000     0.000     0.000     0.000
eos -> first TTS request       3     0.001     0.002     0.001     0.002
eos -> first audio sent        3     0.001     0.002     0.001     0.002
first audio -> last audio      3     0.001     0.003     0.001     0.003
```

(that sample is the stubbed suite, `tests/test_turn_marks.py`, where every
engine answers instantly -- it shows the shape, not a measurement.)

---

## Part C.3 / D measurement

Ryan at the robot is the first choice; the brief's fallback is "feed ten
recorded LibriSpeech utterances from task 04's manifest into the gateway with
the task 04 harness as the microphone, with the Pi's real TTS socket left in
place, and take the timings from the new ledger rows". `mic_feed.py` is that
harness and `pi_summary.py` is the Pi half.

### The ten inputs

`bench/10/inputs.tsv`, a seeded pick of `bench/04/corpus/manifest.tsv` rows
between 2 and 6 s (`--seed 20260906`), written once and **read back** on every
later run so Part D's two arms feed the same audio:

```
uv run python bench/10/mic_feed.py --write-inputs      # already done; do not rerun
```

| # | id | s | # | id | s |
|---|---|---|---|---|---|
| 1 | 5639-40744-0009 | 2.375 | 6 | 121-127105-0032 | 3.170 |
| 2 | 4970-29095-0034 | 5.810 | 7 | 8455-210777-0054 | 2.520 |
| 3 | 6829-68769-0028 | 3.290 | 8 | 7021-85628-0005 | 5.015 |
| 4 | 8455-210777-0029 | 3.085 | 9 | 4446-2273-0001 | 4.660 |
| 5 | 1580-141083-0008 | 4.305 | 10 | 1089-134686-0037 | 5.210 |

39.44 s of speech. `--refresh-inputs` is the only thing that rewrites the file;
if it is ever used, Part D's comparison is no longer against Part C.3's inputs.

### What the harness does, and the one thing to know before reading the numbers

One microphone socket to
`ws://127.0.0.1:18800/v1/realtime?session=reachy&drive=1&speak=0`, `Authorization:
Bearer` from `~/.config/hexapod/brain.env` (never in the URL: the query carrier
is what uvicorn logs). PCM16 16 kHz in 80 ms chunks at wall-clock pace, then
1.0 s of silence so the VAD's 0.35 s hold fires and `turn_end.py` path 1 ends
the turn on its own — **no `commit` frame**, because a client commit skips the
`speech_end` event and every row would then be anchored 0.35 s late
(`marks.py`, `anchor='commit'`).

`?drive=1` is required: the deployed brain runs `BRAIN_VOICE_DRIVE_TURNS=0`, so
without it the microphone socket's `final` is not submitted by anyone (the Pi
submits what its *own* microphone heard, and it never hears this audio) and no
turn happens. The Pi still speaks the reply: `driven.RunObserver` watches the
**session**, begins on any `user_message_ack` the hub broadcasts, and hands the
Pi's driven socket "the session's current or next run" regardless of who
submitted it (`brain/src/brain/gateway_voice/driven.py`).

**A `drive=1` socket also speaks — unless it is told not to.** `session.py`
registers a hub client for it, cuts its deltas and synthesises them down the
harness's own socket, so with the Pi attached as a driven speaker the reply was
synthesised **twice** on the same `tts-qwen3-vc` engine, and every number taken
that way was a pessimistic bound on the deployed single-speaker path.
`--drive-speak 0` is the fix and is part of the measurement command below: it
adds `&speak=0` to the URL, and a `speak=0` socket submits the turn, forwards
`partial` / `final` / `error`, and sends no `audio.*` frame and no PCM at all
(`docs/results/10-turn-latency-and-hardening.md`, Part C "Pre-measurement
fixes"). Its `turn_marks` row keeps the run id and the whole submit chain —
`speech_end`, `commit`, `final`, `submit`, `first_delta` — and carries no
`first_clause` / `first_audio`, because the audio is on the Pi's row.
`--close-at-final` does the same thing the older way, by hanging up the moment
the transcript is out, at the price of a microphone row with no run id;
`--drive-speak 0` keeps the run id, so C.3 and D use it.

### C.3, once

```
uv run python bench/10/mic_feed.py --drive-speak 0 --out bench/10/partC/c3 --label c3
uv run python bench/10/pi_summary.py --chain bench/10/partC/c3/chain.json \
    --ssh pollen@10.0.0.43 --journal-out bench/10/partC/c3/pi-journal.txt \
    --out bench/10/partC/c3/measure.md --label c3
```

`mic_feed.py` writes `feed.jsonl`, `run_ids.txt`, `summary.json`, a consistent
read-only `store-snapshot.sqlite` of the live store, `chain.json` / `chain.txt`
from `turn_chain.py --runs run_ids.txt` over that snapshot, and a journal-less
`measure.md`. The second command replaces `measure.md` with the joined version.
`measure.md` reports **end of speech -> first TTS request** and **-> first
audio sent**, p50 and p95, against task 09's 2.07 s and 5.03 s, plus TTFT.

Read the table knowing that end of speech and first audio are on **different
rows**: the microphone row is anchored on `speech_end`, the Pi's driven row on
`attach`, so `turn_chain.py`'s own `eos>audio` column for a driven row is
measured from attach. `pi_summary.py` does the cross-row arithmetic on
`anchor_ts` and is the number to quote.

Before the run: the Pi's own microphone is on the same session, so anything
said in the room becomes an extra turn. Mute it (the console mute switch) or
run when the room is quiet, and check `feed.jsonl`'s `final_text` against
`inputs.tsv`'s `reference`.

### D, the same ten inputs in both modes

`turn.decode_pacing` is `BRAIN_DECODE_PACING` in `~/.config/hexapod/brain.env`
(`brain/src/brain/turn/pacing.py`); it is read at process start, so each arm is
an edit plus a restart. **Ryan restarts the brain** — the unit is
`brain.service` and restarting it drops the robot's two sockets while it comes
back, so it is not something a measurement script does behind him.

```
# arm 1: continuous (today's default)
#   set BRAIN_DECODE_PACING=off in ~/.config/hexapod/brain.env, restart the brain
uv run python bench/10/mic_feed.py --drive-speak 0 --out bench/10/partD/off --label pacing-off
uv run python bench/10/pi_summary.py --chain bench/10/partD/off/chain.json \
    --ssh pollen@10.0.0.43 --journal-out bench/10/partD/off/pi-journal.txt \
    --out bench/10/partD/off/measure.md --label pacing-off

# arm 2: paced
#   set BRAIN_DECODE_PACING=paced, restart the brain
uv run python bench/10/mic_feed.py --drive-speak 0 --out bench/10/partD/paced --label pacing-paced
uv run python bench/10/pi_summary.py --chain bench/10/partD/paced/chain.json \
    --ssh pollen@10.0.0.43 --journal-out bench/10/partD/paced/pi-journal.txt \
    --out bench/10/partD/paced/measure.md --label pacing-paced
```

Confirm the arm actually engaged before trusting it: a paced run writes one
`ledger` row per run, `source='gateway'`, `json.event='decode_pacing'`, with
the burst count (`engine.py:_record_pacing`).

```sql
select json_extract(json,'$.run_id'), json_extract(json,'$.mode'),
       json_extract(json,'$.bursts')
  from ledger
 where source='gateway' and json_extract(json,'$.event')='decode_pacing'
 order by id desc limit 10;
```

No rows in the `paced` arm means the run took the continuous path, which is
what happens when no `SpeechProgress` is attached for the session at the moment
the run starts (`pacing.py`, "Degrading to continuous"). That is now a real
"nothing on this session will speak" answer rather than an artefact of socket
timing: the hook is attached for the **session** while any voice socket is open
(`gateway_voice/driven.py`, `RunObserver`), it is reset at every
`user_message_ack`, it is fed by whichever socket is actually speaking — the
Pi's driven socket takes it over from a `drive=1` socket that had it — and the
engine re-resolves it at **every burst boundary**, so a driven socket that
attaches after the run started is honoured from the next burst
(`docs/results/10-turn-latency-and-hardening.md`, Part C "Pre-measurement
fixes"). Read `bursts` as well as the row's presence: a paced run of a reply
worth pacing has `bursts` > 1. The harness socket is still opened before the
first utterance and kept open for all ten, but the pacing no longer depends on
it — with `--drive-speak 0` the speaker is the Pi, and turns 2 to 10 are paced
with no harness socket in the speech path at all.

The Pi's side of Part D is the `underrun_chunks` and `behind=<ms>` fields of
its `ws-speak summary` lines, in `measure.md`'s "The Pi's playback" table and
totalled underneath. Those two are the outcome variables the decision is made
on.

### The journal read

`pi_summary.py --ssh` runs exactly the read-only command task 09 used
(`bench/09/partD/05-rollback.txt:237`), with the window derived from the chain:

```
ssh pollen@10.0.0.43 "journalctl -u reachy-mini-daemon.service -o short-iso \
    --since '@<epoch>' --until '@<epoch>' --no-pager"
```

`@<epoch>` instead of a wall-clock string because the Pi is on Europe/London
and the GX10 on UTC; task 09 subtracted the hour by hand. Line timestamps are
converted per line from the offset `journalctl` itself prints.

### Validating the tooling without the robot

```
uv run python bench/10/mic_feed.py --dry-run          # the ten inputs + the plan
uv run python bench/10/mic_feed.py --check-chunker \
    /home/ryan/corpora/librispeech/wav/1089-134686-0037.wav
uv run python bench/10/pi_summary.py \
    --parse-file bench/09/partD/pi-journal-window-raw.txt \
    --reference bench/09/partD/06-pi-playback.txt
```

The last one is the parser's regression: it re-derives task 09's nine recorded
`ws-speak summary` rows, every field and the BST-to-UTC end time, out of the
raw journal window that produced them.

The whole socket path can be exercised with no brain, no STT, no TTS and no Pi
against `stub_gateway.py`, which serves `/v1/realtime` with the same 0.35 s VAD
hold, the same contract frames and the same `turn_marks` rows (built with the
brain's own `build_turn_marks_row`):

```
uv run python bench/10/stub_gateway.py /tmp/stub-store.sqlite 18899 stubtoken &
printf 'BRAIN_VOICE_TOKEN=stubtoken\n' > /tmp/stub.env
uv run python bench/10/mic_feed.py --url ws://127.0.0.1:18899/v1/realtime \
    --env-file /tmp/stub.env --store /tmp/stub-store.sqlite \
    --inputs /tmp/inputs3.tsv --count 3 --out /tmp/stubrun --label stub \
    --gap 2 --lead-silence 0.5 --turn-timeout 40 --driven-grace 5
```

`partC/00-tooling-validation.txt` is that transcript, run on 2026-09-06 before
any measurement.
