#!/usr/bin/env bash
# 249 step 0: the premises, read against the live store. READ-ONLY.
# Every query carries its all-time control; PRESENCE is json_type, never a value.
set -u
DB='file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
q() { echo "--- $1"; echo "    $2"; sqlite3 "$DB" "$2"; }
date -u +'census taken %Y-%m-%dT%H:%M:%SZ on gx10-1 (Etc/UTC)'
q "C1 all-time control: nightly:% legs by last_status" \
  "select last_status, count(*) from jobs where key like 'nightly:%' group by 1 order by 2 desc;"
q "C2 denominators" \
  "select (select count(*) from jobs where key like 'nightly:%') as nightly_legs, (select count(*) from jobs) as all_jobs_rows;"
q "C3 the two legs, named LITERALLY" \
  "select key, last_status, ts, updated_at, writer from jobs where key in ('nightly:becoming@2026-09-28','nightly:people@2026-09-12');"
q "C4 attempts PRESENCE on becoming legs (json_type, not a value read)" \
  "select case when json_type(after_guards,'\$.attempts') is null then 'ABSENT' else json_type(after_guards,'\$.attempts') end, count(*) from jobs where key like 'nightly:becoming@%' group by 1 order by 2 desc;"
q "C5 attempts PRESENCE across every nightly leg" \
  "select case when json_type(after_guards,'\$.attempts') is null then 'ABSENT' else json_type(after_guards,'\$.attempts') end, count(*) from jobs where key like 'nightly:%' group by 1 order by 2 desc;"
q "C6 MAX attempts ever written, and which legs reached 2" \
  "select max(json_extract(after_guards,'\$.attempts')) from jobs where key like 'nightly:%';"
q "C7 the retried legs" \
  "select key, last_status, json_extract(after_guards,'\$.attempts') from jobs where key like 'nightly:%' and json_extract(after_guards,'\$.attempts') >= 2 order by key;"
q "C8 has the abandon path EVER fired? (control is C2's nightly_legs)" \
  "select coalesce(last_status,'NULL'), count(*) from jobs where key like 'nightly:%' and last_status in ('deferred','abandoned') group by 1;"
echo "    (no rows under C8 = zero, read against C2's denominator)"
