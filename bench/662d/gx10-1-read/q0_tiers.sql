.mode tabs
with r as (select ts, json_extract(json,'$') j from ledger where source='model_gateway' and ts >= '2026-11-26T20:51:49Z')
select json_extract(j,'$.tier') t, json_extract(j,'$.tags.consumer') c, count(*), round(avg(json_extract(j,'$.total_ms'))), min(ts), max(ts)
from r group by 1,2 order by 1,3 desc;
select count(*), min(ts), max(ts), typeof(json) from ledger where source='gateway' and ts >= '2026-11-26T20:51:49Z' and json_extract(json_extract(json,'$'),'$.event')='tts_trace';
