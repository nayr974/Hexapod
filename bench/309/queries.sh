#!/usr/bin/env bash
# Brief 309 raw commands, gx10-1, 2026-10-29. READ ONLY. Every figure in
# docs/results/309-*.md comes from one of these. Run from the repo root.
DB='file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
W="strftime('%Y-%m-%dT%H:%M:%SZ','now','-48 hours')"
Q(){ sqlite3 -header -column "$DB" "$1"; }

echo "== C1 turns role x source, all-time control beside the 48 h window"
Q "SELECT role, source, COUNT(*) n_all,
     SUM(CASE WHEN ts >= $W THEN 1 ELSE 0 END) n_48h
   FROM turns GROUP BY role, source ORDER BY n_all DESC;"

echo "== C2 the proposal path: source_proposal_run (deliver.py:1064 is its only writer)"
Q "SELECT CASE WHEN source_proposal_run IS NULL THEN 'null' ELSE 'set' END spr,
     speech_outcome, COUNT(*) n_all,
     SUM(CASE WHEN ts>=$W THEN 1 ELSE 0 END) n_48h
   FROM turns WHERE role='assistant' GROUP BY 1,2 ORDER BY n_all DESC;"
Q "SELECT MIN(ts),MAX(ts),COUNT(*) FROM turns WHERE source_proposal_run IS NOT NULL;"

echo "== C3 the spool's three rows (deliver.py row_key())"
Q "SELECT key, writer, ts, updated_at, length(json) len FROM state
   WHERE key LIKE 'mind.proposal%';"

echo "== C4 ledger source='social' events, all-time control beside 48 h"
Q "SELECT json_extract(json,'\$.event') ev, COUNT(*) n_all,
     SUM(CASE WHEN ts>=$W THEN 1 ELSE 0 END) n_48h
   FROM ledger WHERE source='social' GROUP BY 1 ORDER BY n_all DESC;"

echo "== C5 social.act remark rows by delivered x origin"
Q "SELECT json_extract(json,'\$.kind') kind, json_extract(json,'\$.delivered') deliv,
     json_extract(json,'\$.origin') origin, COUNT(*) n_all,
     SUM(CASE WHEN ts>=$W THEN 1 ELSE 0 END) n_48h
   FROM ledger WHERE source='social' AND json_extract(json,'\$.event')='social.act'
   GROUP BY 1,2,3 ORDER BY n_48h DESC, n_all DESC LIMIT 20;"

echo "== C6 agenda.raised per ref x origin, all-time control beside 48 h"
Q "SELECT json_extract(json,'\$.agenda_ref') ref, json_extract(json,'\$.origin') origin,
     COUNT(*) n_all, SUM(CASE WHEN ts>=$W THEN 1 ELSE 0 END) n_48h,
     MIN(ts) first_ts, MAX(ts) last_ts
   FROM ledger WHERE source='social' AND json_extract(json,'\$.event')='agenda.raised'
   GROUP BY 1,2 ORDER BY n_48h DESC, n_all DESC;"

echo "== C7 the same-day leak: raises per (ref, LOCAL day), America/Vancouver = UTC-7"
Q "SELECT n_per_day, COUNT(*) pairs FROM
     (SELECT json_extract(json,'\$.agenda_ref') r, date(ts,'-7 hours') d, COUNT(*) n_per_day
      FROM ledger WHERE source='social'
        AND json_extract(json,'\$.event')='agenda.raised' GROUP BY 1,2)
   GROUP BY 1 ORDER BY 1;"

echo "== C8 one ref's whole lifecycle: 1 created, 10 raised, 5 expired"
Q "SELECT ts, json_extract(json,'\$.event') ev, json_extract(json,'\$.origin') origin,
     json_extract(json,'\$.shelf_life_s') shelf
   FROM ledger WHERE source='social'
     AND json_extract(json,'\$.agenda_ref')='51808c733efbacc3' ORDER BY ts;"
Q "SELECT json_extract(json,'\$.agenda_ref') ref,
     SUM(json_extract(json,'\$.event')='agenda.created') cre,
     SUM(json_extract(json,'\$.event')='agenda.raised') rai,
     SUM(json_extract(json,'\$.event')='agenda.expired') exp
   FROM ledger WHERE source='social' AND json_extract(json,'\$.event') LIKE 'agenda.%'
   GROUP BY 1 HAVING rai>=2 ORDER BY rai DESC LIMIT 15;"

echo "== C9 the robot's unprompted spoken lines in the window, and the identical ones"
Q "WITH u AS (SELECT a.ts, a.text FROM turns u
     JOIN turns a ON a.session_id=u.session_id AND a.turn_seq=u.turn_seq+1
       AND a.role='assistant'
     WHERE u.role='user' AND u.source='social' AND a.speech_outcome='spoken')
   SELECT COUNT(*) lines_48h, COUNT(DISTINCT text) distinct_48h FROM u WHERE ts>=$W;"
Q "WITH u AS (SELECT a.ts, a.text FROM turns u
     JOIN turns a ON a.session_id=u.session_id AND a.turn_seq=u.turn_seq+1
       AND a.role='assistant'
     WHERE u.role='user' AND u.source='social' AND a.speech_outcome='spoken')
   SELECT COUNT(*) lines_all, COUNT(DISTINCT text) distinct_all FROM u;"
Q "WITH u AS (SELECT a.ts, a.text FROM turns u
     JOIN turns a ON a.session_id=u.session_id AND a.turn_seq=u.turn_seq+1
       AND a.role='assistant'
     WHERE u.role='user' AND u.source='social' AND a.speech_outcome='spoken'
       AND a.ts>=$W)
   SELECT COUNT(*) n, substr(text,1,70) FROM u GROUP BY text HAVING n>1;"

echo "== C10 the live arms behind every loom/reverie item (residents.live_arms' predicate)"
Q "SELECT key, ts, json_extract(json,'\$.expires_at') expires_at,
     json_extract(json,'\$.status') status,
     round(julianday(json_extract(json,'\$.expires_at'))-julianday(ts),2) life_days
   FROM state WHERE (key LIKE 'curiosity.loom-%' OR key LIKE 'curiosity.reverie-%')
     AND (json_extract(json,'\$.status') IS NULL
          OR json_extract(json,'\$.status') NOT IN ('archived','abandoned','resolved'))
   ORDER BY ts;"
Q "SELECT date(ts,'-7 hours') day, SUM(key LIKE 'curiosity.loom-%') loom,
     SUM(key LIKE 'curiosity.reverie-%') reverie
   FROM state WHERE key LIKE 'curiosity.loom-%' OR key LIKE 'curiosity.reverie-%'
   GROUP BY 1 ORDER BY 1 DESC LIMIT 12;"

echo "== C11 the ref -> curiosity key -> question resolution (ref_for is a sha, not an id)"
echo "see bench/309/resolve_refs.py and bench/309/48h-raises.txt"

echo "== C12 the live child's own counters"
echo "curl -s http://127.0.0.1:18792/health  -> .mind.proposals, .social.drained, .mind.reflective.phases"
