.mode list
with r as (select id, ts, json_extract(json,'$') j from ledger where source='gateway' and ts >= '2026-11-28T07:58:00Z' and json_extract(json_extract(json,'$'),'$.event')='tts_trace')
select j from r order by id;
