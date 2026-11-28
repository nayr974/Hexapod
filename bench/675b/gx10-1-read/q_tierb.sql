.mode tabs
.headers on
with r as (select id, ts, json_extract(json,'$') j from ledger where source='model_gateway' and ts >= '2026-11-28T07:58:00Z')
select id, json_extract(j,'$.ts') end_ts, json_extract(j,'$.total_ms') total_ms, json_extract(j,'$.ttft_ms') ttft_ms, json_extract(j,'$.tier') tier, json_extract(j,'$.tags.consumer') consumer,
 json_extract(j,'$.tags.for_run') for_run, json_extract(j,'$.tags.run_id') run_id, json_extract(j,'$.method') method, json_extract(j,'$.error') err,
 json_extract(j,'$.completion_tokens') ctok, json_extract(j,'$.prompt_tokens') ptok
from r where json_extract(j,'$.tier')<>'a' or json_extract(j,'$.tags.consumer')<>'warm' order by id;
