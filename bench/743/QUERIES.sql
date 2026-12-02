-- Brief 743: every read of gx10-1's store, run as
--   ssh ryan@192.168.88.1 "sqlite3 [-json|-separator TAB] 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'" < q.sql
-- Clocks read in one call at the start: gx10-1 2026-12-02T20:39:37.942Z, gx10-2 2026-12-02T20:39:37Z (date -u).
-- Window: the last three days, ts 2026-11-29T20:39:37Z .. 2026-12-02T20:39:37Z = ledger id 7872293..8326666. No .backup copy.
select min(id) from ledger where id > 7600000 and ts >= '2026-11-29T20:39:37';     -- 7872293
select max(id) from ledger;                                                         -- 8326666
-- population (sessions present: reachy, reachy-iv; no bench session exists, so none is excluded)
select session_id, source, role, count(*) from turns where ts >= '2026-11-29T20:39:37' group by 1,2,3;   -- his: reachy voice 285 + web 7
-- hist.tsv
select writer, source, json_extract(json,'$.event') e, count(*) from ledger where id between 7872293 and 8326666 group by 1,2,3 order by 4 desc;
-- gateway.tsv (35,934 model_gateway rows; tags keep only run_id/for_run/burst/hold_exempt; request_id dropped for the 5 MB rule)
with m as (select id, json_extract(json,'$') j from ledger where id between 7872293 and 8326666 and source='model_gateway')
select id, json_extract(j,'$.ts') ts, json_extract(j,'$.method') method, json_extract(j,'$.tier') tier, json_extract(j,'$.priority') pri,
 json_extract(j,'$.tags.consumer') consumer, json_extract(j,'$.tags.session') session, json_extract(j,'$.tags.hold_exempt') hold_exempt,
 json_extract(j,'$.ttft_ms') ttft_ms, json_extract(j,'$.total_ms') total_ms, json_extract(j,'$.prompt_tokens') prompt, json_extract(j,'$.cached_tokens') cached,
 json_extract(j,'$.completion_tokens') completion, json_extract(j,'$.finish_reason') finish, json_extract(j,'$.error') error,
 substr(json_extract(j,'$.error_message'),1,80) errmsg, json_extract(j,'$.tags') tags from m;
-- ledger.json (18 MB, not committed; analyse.py reads it)
select id, ts, writer, source, json from ledger where id between 7872293 and 8326666
 and source <> 'model_gateway' and source <> 'perception' and writer not like 'brain.body%'
 and json_extract(json,'$.event') in ('turn_marks','tts_trace','turn_admitted','commit_to_submit','decode_pacing','late_context','run_aborted','recall',
 'afterthought','afterthought.settled','mind.inner_life.mull','mind.inner_life','mind.inner_life.armed','mood.exchange','curiosity.answered','subconscious.thought',
 'subconscious.look','page_cards.pass','speech_cancelled','speech_dropped','brain_started','reflective_pass','goals.step','goals.lookup','goals.proposed','intent_call',
 'history_summary','turn_merged','echo_suppressed','silent_answered','engine_boot_verified','social.afterthought','tool_loop','inner_life.detailed','stt_diarization',
 'mic_ingest','speech_outcome_set');
-- speaker.json
select id, ts, writer, source, json from ledger where id between 7872293 and 8326666 and writer='brain.body' and json_extract(json,'$.event')='body.speaker';
-- engagement.json (liveliness band per run)
select id, ts, json from ledger where id between 7872293 and 8326666 and writer='mind.engagement' and json_extract(json,'$.event')='social.engagement';
-- turns.json
select id, ts, session_id, turn_seq, role, substr(text,1,200) text, speaker, source, run_id, speech_outcome, spoken_ms, chunks
  from turns where ts >= '2026-11-29T20:39:37' and ts <= '2026-12-02T20:39:38';
-- Engines (bench/743/engines/), read-only:
--   gx10-1: docker inspect qwen38-flash (argv; Tier A port 18300); docker logs qwen38-flash | head -400 | grep (start lines, 11-11 boot);
--           curl 127.0.0.1:18300/metrics (cache_config_info, prefix_cache_*, num_preemptions_total).
--   gx10-2: docker inspect tier-b-qwen36-a3b qwen3-tts-vc; curl 192.168.88.3:8004/metrics; :8013/health; :18801/health.
--           Unit files are the repo's deploy/gx10-2/*.service (the installed units are symlinks into the checkout).
--   tts-log-window.txt: tts.accepted/cancelled/finished lines of ~/.local/state/hexapod/log/tts-qwen3-vc.log in the window (gx10-2 clock; counted, never differenced against gx10-1).
-- Analysis: DUMP=<dir> python3 -I bench/743/analyse.py  -> numbers.json, exchanges.json
