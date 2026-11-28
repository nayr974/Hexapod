.mode tabs
.headers on
with r as (select id, ts, json_extract(json,'$') j from ledger where source='gateway' and ts >= '2026-11-26T20:51:49Z' and json_extract(json_extract(json,'$'),'$.event')='tts_trace')
select id, ts, json_extract(j,'$.run_id') run_id, json_extract(j,'$.session_id') session_id, json_extract(j,'$.t0_ts') t0_ts,
 json_extract(j,'$.clauses[0].t_request_ms') req_ms, json_extract(j,'$.clauses[0].t_engine_first_byte_ms') fb_ms,
 json_extract(j,'$.clauses[0].chars') chars, json_extract(j,'$.clauses[0].error') err, json_extract(j,'$.reason') reason
from r where json_extract(j,'$.session_id')='reachy' order by id;
