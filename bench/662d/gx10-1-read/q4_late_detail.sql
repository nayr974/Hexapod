.mode tabs
.headers on
select id, ts, json_extract(json_extract(json,'$'),'$.run_id') run_id, json_extract(json_extract(json,'$'),'$.folds') folds,
 json_extract(json_extract(json,'$'),'$.wanted_web') ww, json_extract(json_extract(json,'$'),'$.wanted_memory') wm,
 json_extract(json_extract(json,'$'),'$.lookups') lookups, json_extract(json_extract(json,'$'),'$.calls_answered') ca
from ledger where ts >= '2026-11-26T20:51:49Z' and source='gateway' and json_extract(json_extract(json,'$'),'$.event')='late_context' order by id;
