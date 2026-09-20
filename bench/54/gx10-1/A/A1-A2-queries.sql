-- Task 54 Part A, items A.1 and A.2. Read-only. gx10-1, 2026-09-20.
-- db: ~/.local/share/hexapod/hexapod.db
--
-- (0) DECODE CONTROLS. `ledger.json` is a JSON object for source='gateway'
--     and a JSON *string* (double-encoded) for source='model_gateway'.
--     Both controls below must return non-zero or the decode form is wrong.
select 'gateway single-decode (expect >0; 9614 at 2026-09-20T19:1xZ)' k, count(*) v from ledger
 where source='gateway' and json_extract(json,'$.event')='turn_marks'
union all
select 'model_gateway NAIVE (expect 0 -- the trap)', count(*) from ledger
 where source='model_gateway' and json_extract(json,'$.method') is not null
union all
select 'model_gateway DOUBLE (expect >0; 24048 at 2026-09-20T19:1xZ -- the store is LIVE, counts grow)', count(*) from ledger
 where source='model_gateway' and json_extract(json_extract(json,'$'),'$.method') is not null
union all
select 'encoding proof', count(*) from ledger
 where source='model_gateway' and json_type(json)='text'
   and json_type(json_extract(json,'$'))='object';

-- (1) A.1's NUMBER: does any row carry BOTH a first-voiced-frame stamp and an
--     `_on_vad`-entry stamp?  Exhaustive search for either.  ANSWER: none.
--     (a) any ledger row on any source mentioning an onset at all:
select source, json_extract(json,'$.event') e, count(*) from ledger
 where json like '%speech_start%' or json like '%onset%'
    or json like '%first_voiced%' or json like '%voiced%'
 group by 1,2 order by 3 desc;
--     -> perception/tick_summary, perception/sev_event, gateway/speech_dropped,
--        perception/tick_started.  The gateway hit is speech_dropped's
--        `barge_gate: "onset_during_playback"` -- a gate NAME, not a stamp.
--     (b) every timestamp-ish key on every gateway row:
select json_extract(l.json,'$.event') e, j.key, count(*) c
 from ledger l, json_each(l.json) j
 where l.source='gateway'
   and (j.key like '%ts%' or j.key like '%start%' or j.key like '%at%'
        or j.key like '%onset%')
 group by 1,2 order by 3 desc;
--     -> turn_marks.anchor_ts (speech_END-derived), turn_cut.first_at_s (AUDIO
--        clock, window start, 1.0 s pre-commit), turn_admitted.commit_ts,
--        mic_ingest.armed_ts.  No onset stamp exists on any row.

-- (2) A.2's SUPPORT: what the gateway's MIC socket can see of a turn.
--     n=2,882 mic-socket rows since 2026-09-13; run_id NULL on every one;
--     the latest mark is `final`.  No submit / first_delta / first_audio.
select has_run, k, count(*) from (
 select (json_extract(l.json,'$.run_id') is not null) as has_run, j.key k
  from ledger l, json_each(json_extract(l.json,'$.marks_ms')) j
  where l.source='gateway' and json_extract(l.json,'$.event')='turn_marks'
   and json_extract(l.json,'$.drive')=0 and json_extract(l.json,'$.driven')=0
   and strftime('%Y-%m-%dT%H:%M:%SZ', json_extract(l.json,'$.anchor_ts'))
       >= '2026-09-13T00:00:00Z'
) group by 1,2 order by 1,3 desc;

-- (3) The Pi's frame size, which fixes the onset arithmetic: 1024 B mono =
--     512 samples @16 kHz = 32 ms = exactly one Silero window per socket frame.
select distinct round(1.0*json_extract(json,'$.bytes')/json_extract(json,'$.frames'),4) bytes_per_frame,
       count(*) sockets
 from ledger where source='gateway' and json_extract(json,'$.event')='mic_ingest'
   and json_extract(json,'$.frames')>1000 group by 1 order by 2 desc;
-- -> 1024.0 | 27

-- NOTE on dates: these ISO-8601 strings are compared with
-- strftime('%Y-%m-%dT%H:%M:%SZ', <col>).  NEVER datetime('now') on this table.
