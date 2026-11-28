.mode tabs
.headers on
with r as (select id, json_extract(json,'$') j from ledger where source='gateway' and ts >= '2026-11-26T20:51:49Z' and json_extract(json_extract(json,'$'),'$.event')='tts_trace')
select json_extract(j,'$.run_id') run_id, json_extract(j,'$.t0_ts') t0_ts, json_extract(j,'$.totals.t_last_sent_ms') last_ms, json_extract(j,'$.totals.audio_seconds') audio_s from r;
