.mode tabs
.headers on
with r as (select id, ts, json_extract(json,'$') j from ledger where source='model_gateway' and ts >= '2026-11-26T20:00:00Z')
select id, json_extract(j,'$.ts') end_ts, json_extract(j,'$.total_ms') total_ms, json_extract(j,'$.tags.consumer') consumer,
 json_extract(j,'$.tags.for_run') for_run, json_extract(j,'$.tags.run_id') run_id, json_extract(j,'$.method') method, json_extract(j,'$.error') err,
 json_extract(j,'$.completion_tokens') ctok
from r where json_extract(j,'$.tier')='b' order by id;
