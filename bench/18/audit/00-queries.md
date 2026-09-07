# task 18 audit: what was run, 2026-09-07

Everything below is read-only. Nothing was sent to the engines, the brain or
the robot except the one read-only `journalctl` pull over ssh. No process was
started or stopped. No secret is in any file here (checked below).

## sources

| source | how it was opened |
|---|---|
| store | `sqlite3.connect("file:~/.local/share/hexapod/hexapod.db?mode=ro", uri=True)` |
| engine logs | `~/.local/state/hexapod/log/{tier-a-vllm,tier-b-vllm,tts-qwen3-vc,stt-nemo-speech}.log`, read |
| brain log | `~/.local/state/hexapod/log/brain.log`, read |
| brain restarts | `journalctl --user -u brain.service --since "2026-09-07 00:00" -o short-iso --no-pager` |
| Pi journal | `uv run python bench/10/pi_summary.py --ssh --since 2026-09-07T00:00:00Z --until 2026-09-07T04:30:00Z --journal-out ...` |

The engine units are `StandardOutput=append:` to those files, so
`journalctl --user -u tier-a-vllm.service` and the other three return
`-- No entries --`. The log files are the only record.

## the Pi journal and its masking

`bench/10/pi_summary.py` masks `token=` and friends *at capture*, before
anything is written to disk. Confirmed on the capture:

    $ grep -cP '(?i)[?&](token|access[-_]?token|api[-_]?key|apikey|key|secret|password|auth)=(?!<REDACTED>)' <file>
    0
    $ grep -c 'REDACTED' <file>
    8

The eight are `cortex STT WS connected (ws://.../v1/realtime?token=<REDACTED> ...)`
lines from the Pi's voice client.

The capture is 19.9 MB, over the 5 MB `bench/` limit in CLAUDE.md, so it lives at

    /home/ryan/bench-archive/18/20260907-pi-journal-masked.txt
    sha256 a0e3c8b57ccf2fb9af5501c619eee9922376af43bbe1cc1a14ef32ddbab31b6c

and only the derived extract `21-pi-ws-speak-summaries.txt` (255 `ws-speak
summary` lines) and the joined tables are kept here.

## the store queries

    -- Ryan's mic rows (there is no `turn_marks` TABLE; these are ledger rows)
    select ts, json from ledger
     where source='gateway'
       and json_extract(json,'$.event')='turn_marks'
       and json_extract(json,'$.session_id')='reachy'
       and ts >= '2026-09-07' and ts < '2026-09-08' order by id;
    -- kept: reason='final' and drive=false and driven=false and run_id is null

    -- his turns
    select ts, run_id, text from turns
     where session_id='reachy' and role='user'
       and ts >= '2026-09-07' and ts < '2026-09-08' order by id;

    -- run outcomes
    select run_id, state, ttft_ms, total_ms, gate from runs
     where session_id='reachy' and ts >= '2026-09-07' and ts < '2026-09-08' order by id;

    -- the brain's engine calls (NOTE: `json` is DOUBLE-ENCODED here; a single
    -- json.loads() returns a str, and json_extract() over it returns nothing)
    select ts, json from ledger where source='model_gateway'
     and ts >= '2026-09-07' and ts < '2026-09-08' order by id;

## the scripts, in order

| file | what it does |
|---|---|
| `10-engine_access.py` | first attempt: attribute access lines against the model_gateway ledger. **Superseded** -- 3x noisier than the httpx join. Kept because the results quote its numbers as the discarded alternative. |
| `30-sessions.py` | the extraction: Ryan's turns, the sessions, the Pi join, the external hits, the ambient straddles. Writes `31-sessions.txt`, `32-session-summary.json`. |
| `40-window-0259-0305.py` | the 02:59-03:05Z sub-window and the per-session table. Writes `41-window-and-tables.txt`. |
| `50-contrast.py` | underruns per 100 chunks split by what overlapped the reply. Writes `51-contrast.txt`. |
| `60-httpx_attrib.py` | the attribution itself, with its validation and the burst list. Writes `61-httpx-attribution.txt`, `62-external-hits.json`. |
| `70-turn-table.py` | the joined per-turn rows. Writes `71-turns.tsv`. |

Run them with `uv run python bench/18/audit/<name>.py`. Never system Python.
