-- Brief 737: every read of gx10-1's store, run as
--   ssh ryan@192.168.88.1 'sqlite3 [-json|-separator TAB] "file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro"' < q.sql
-- Box clock at start: 2026-12-02T18:19:36Z (date -u, same call). No .backup copy was taken.
-- Window: the last seven robot days, ledger id 7350726..8295885 (ts 2026-11-25T18:19:39Z .. 2026-12-02T18:19:39Z).
select min(id) from ledger where id > 7000000 and ts >= '2026-11-25T18:19:39';           -- 7350726
select max(id) from ledger;                                                              -- 8295885
-- hist.tsv
select writer, source, json_extract(json,'$.event') e, count(*) from ledger where id between 7350726 and 8295885 group by 1,2,3 order by 4 desc;
-- cost.tsv (model_gateway json is a JSON string, unwrapped with $)
with m as (select json_extract(json,'$') j from ledger where id between 7350726 and 8295885 and source='model_gateway')
select json_extract(j,'$.tier'), json_extract(j,'$.tags.consumer'), json_extract(j,'$.tags.session'), count(*),
       round(sum(json_extract(j,'$.total_ms'))/1000.0,0), sum(json_extract(j,'$.prompt_tokens')),
       sum(json_extract(j,'$.completion_tokens')), sum(json_extract(j,'$.error') is not null) from m group by 1,2,3 order by 4 desc;
-- ledger.json (45 MB, not committed; the per-faculty extracts are outputs/*.jsonl)
select id, ts, writer, source, json from ledger where id between 7350726 and 8295885
  and source not in ('perception','model_gateway','scheduler') and writer not like 'brain.body%'
  and writer not in ('brain.gateway_voice','brain.turn','brain.turn.gates','brain.loop_watch','brain.context.history',
                     'brain.app','brain.tools.registry','brain.boot_probes','mind.taste');
-- turns.json (sessions present in the window: reachy, reachy-iv; no bench session exists, so none is excluded)
select id, ts, session_id, turn_seq, role, text, speaker, source, run_id, speech_outcome, source_proposal_run
  from turns where ts >= '2026-11-25T18:19:39' and ts <= '2026-12-02T18:19:40';
select session_id, source, count(*) from turns where ts >= '2026-11-25T18:19:39' group by 1,2;  -- his population: source IN ('voice','web') on 'reachy' = 992 + 9
-- state.json
select id, key, ts, updated_at, writer, json from state where key like 'curiosity.%' or key like 'mind.%' or key like 'fact.%';
-- beats.json / turns_old.json: ledger and turns rows cited as beat ids (m<id>/t<id>) outside the dump, by id list
-- select id, ts, writer, source, json from ledger where id in (...);   select id, ts, session_id, role, source, substr(text,1,300) text from turns where id in (...);
-- voice cancellation of inner-life runs
select json_extract(json,'$.session_id'), json_extract(json,'$.reason'), count(*) from ledger where id between 7350726 and 8295885
  and writer='brain.turn' and json like '%"event": "run_aborted"%' group by 1,2;
-- "Just noticed:" lines carried into his turns
select json_extract(json,'$.session_id'), count(*), sum(coalesce(json_extract(json,'$.noticed'),'')<>'') from ledger
  where id between 7350726 and 8295885 and writer='brain.turn' and json like '%"event": "turn_request"%' group by 1;   -- reachy 1632 requests, 645 carried
select count(distinct json_extract(json,'$.noticed.ledger_id')), count(distinct json_extract(json,'$.run_id')) from ledger
  where id between 7350726 and 8295885 and writer='brain.turn' and json like '%"event": "turn_request"%'
  and coalesce(json_extract(json,'$.noticed'),'')<>'';                                                              -- 436 thoughts, 451 runs
