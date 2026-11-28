.mode tabs
with r as (select id, ts, json_extract(json,'$') j from ledger where source='gateway' and ts >= '2026-11-26T20:51:49Z' and json_extract(json_extract(json,'$'),'$.event')='tts_trace')
select json_extract(j,'$.session_id'), count(*) from r group by 1;
select ts, substr(json_extract(json,'$'),1,2500) from ledger where source='gateway' and json_extract(json_extract(json,'$'),'$.event')='tts_trace' order by id desc limit 1;
