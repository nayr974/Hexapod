.mode tabs
with r as (select id, ts, json_extract(json,'$') j from ledger where source='gateway' and ts >= '2026-09-01T00:00:00Z' and ts < '2026-10-01T00:00:00Z' and json_extract(json_extract(json,'$'),'$.event')='tts_trace')
select r.id, r.ts, json_extract(c.value,'$.index'), json_extract(c.value,'$.head_trim_ms'), json_extract(c.value,'$.head_trim_bounded'), json_extract(c.value,'$.onset_ms'), json_extract(c.value,'$.head_max_db'), json_extract(c.value,'$.chars')
from r, json_each(json_extract(r.j,'$.clauses')) c where json_extract(c.value,'$.head_trim_ms') > 990 order by r.id;
