# Arm 2 — Part D, `BRAIN_DECODE_PACING=paced`

**This arm did not complete. Read `BLOCK.md` first** — it is the verbatim record
of the deadlock that stopped it at turn 3 of ten, with the brain log, the Pi
journal, the store rows and the mechanism from the code.

## The knob, and the two restarts

`BRAIN_DECODE_PACING` was appended to `~/.config/hexapod/brain.env` as `paced`
(the file is 600 `ryan`; no other key was read, written or printed; the other
three pacing knobs were left unset, i.e. `BRAIN_PACING_BURST_TOKENS=40`,
`BRAIN_PACING_BUFFER_S=6.0`, `BRAIN_PACING_CHARS_PER_S=15`). `restart.txt` is the
restart that loaded it — 10:01:38Z, `/health` 200 at +1 s, both robot sockets back
at +8 s. `restart-restore.txt` is the second and last restart — 10:16:45Z, knob
back to `off`, `/health` 200 at +2 s, sockets back at +2 s — which also cleared
the hung run.

## The paced-engagement check: ROWS, with bursts > 1

```sql
select json_extract(json,'$.run_id'), json_extract(json,'$.mode'),
       json_extract(json,'$.bursts')
  from ledger
 where source='gateway' and json_extract(json,'$.event')='decode_pacing'
 order by id desc limit 10;
```

```
  run=r6e7fe784f159 mode=paced bursts=4   wait_s=44.42
  run=r7494ed22b522 mode=paced bursts=2   wait_s=6.73
  run=r53ddf690b874 mode=paced bursts=1   wait_s=0.00
```

**The fix engaged.** Every run that happened under `paced` wrote its row, and two
of the three burst more than once, which is the README's test for "a paced run of
a reply worth pacing". The one-burst run is a 30-token reply that finished inside
its first burst — correct behaviour, not a failure to engage. Contrast arm 1,
where the same query returns no rows at all.

## What is and is not in this directory

Present: `feed.jsonl` (the two utterances that completed plus the third's
transcript), `run_ids.txt`, `inputs.tsv` (`cmp`-identical to `bench/10/inputs.tsv`),
`store-snapshot.sqlite` (a read-only `.backup` of the live store taken at
10:15Z, before the restoring restart), `chain.json` / `chain.txt`, `measure.md`,
`arm-table.txt`, `ledger-audit.txt`, `pi-journal.txt` (masked: the Pi logs the
voice token in clear on its own reconnect line, which the brain restart caused;
the value was replaced with `<masked>` in the saved excerpt and appears nowhere
else under `bench/10/runs/`), `box-before.txt`, `box-after.txt`, `restart.txt`,
`restart-restore.txt`, `BLOCK.md`.

Absent, because the harness was interrupted rather than finishing: `summary.json`
and the harness's own copies of the chain. `chain.json`, `chain.txt` and
`measure.md` here were produced by hand from the snapshot with the same two
scripts the harness would have used.

## No human turns

Nobody spoke to the robot in this window either. Every transcript in the store
between 10:01 and 10:14Z is a phrase from one of the three WAVs the harness
streamed — including the two halves input 2 was split into — and the only run in
the window that is not one of them is `rdd727ec05094`, which is input 3, the one
that hung.
