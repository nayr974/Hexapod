-- run read-only on gx10-1: sqlite3 'file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro' < blind_tally.sql
-- his newest answer per pair (yardstick.pair, source console), the arm beside A0, his label for the clip
with last as (select json_extract(json,'$.pair') p, max(id) id from ledger where source='console' and json_extract(json,'$.event')='yardstick.pair' group by 1),
r as (select l.json j from ledger l join last on l.id=last.id),
lab as (select json_extract(json,'$.clip') clip, json_extract(json,'$.interruptible') intr, json_extract(json,'$.doing') doing, max(id) from ledger where source='console' and json_extract(json,'$.event')='yardstick.label' group by 1)
select case when json_extract(j,'$.left_arm')='A0' then json_extract(j,'$.right_arm') else json_extract(j,'$.left_arm') end other,
 coalesce(lab.intr,'?') intr, coalesce(lab.doing,'?') doing,
 coalesce(json_extract(j,'$.better_arm'), json_extract(j,'$.answer')) verdict, count(*)
from r left join lab on lab.clip=json_extract(j,'$.clip') group by 1,2,3,4 order by 1,2,3,4;
