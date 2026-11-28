.mode tabs
.headers on
select id, ts, source, json_extract(json_extract(json,'$'),'$.event') ev, json_extract(json_extract(json,'$'),'$.run_id') run_id,
 json_extract(json_extract(json,'$'),'$.judged_ms') judged_ms, json_extract(json_extract(json,'$'),'$.judge_error') judge_error,
 json_extract(json_extract(json,'$'),'$.session_id') sid
from ledger where ts >= '2026-11-26T20:51:49Z' and json_extract(json_extract(json,'$'),'$.event') in ('late_context','afterthought') order by id;
