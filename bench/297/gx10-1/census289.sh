#!/bin/bash
# 289 part 4 per-budget census, read-only, counts by PREFIX only.
DB='file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
echo "### 289 part 4 census, sample $1, at $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo "-- control: json_type over the curiosity range"
sqlite3 "$DB" "SELECT json_type(json) AS t, COUNT(*) FROM state WHERE key >= 'curiosity.' AND key < 'curiosity/' GROUP BY t;"
echo "-- unbounded total"
sqlite3 "$DB" "SELECT COUNT(*) FROM state WHERE key >= 'curiosity.' AND key < 'curiosity/';"
echo "-- AFTER picture (289's view.% line IN the reflective CASE): budget|prefix|n"
sqlite3 -box "$DB" "SELECT CASE WHEN json_extract(json,'\$.ephemeral') IN (1,'true') THEN 'ephemeral' WHEN substr(key,11) LIKE 'loom-%' OR substr(key,11) LIKE 'reverie-%' OR substr(key,11) LIKE 'preoccupation-%' OR substr(key,11) LIKE 'view.%' THEN 'reflective' ELSE 'durable' END AS budget, CASE WHEN substr(key,11) LIKE 'loom-%' THEN 'loom-' WHEN substr(key,11) LIKE 'reverie-%' THEN 'reverie-' WHEN substr(key,11) LIKE 'preoccupation-%' THEN 'preoccupation-' WHEN substr(key,11) LIKE 'view.object.%' THEN 'view.object.' WHEN substr(key,11) LIKE 'view.activity.%' THEN 'view.activity.' WHEN substr(key,11) LIKE 'view.%' THEN 'view.<other>' ELSE '(plain)' END AS prefix, COUNT(*) AS n FROM state WHERE key >= 'curiosity.' AND key < 'curiosity/' AND COALESCE(json_extract(json,'\$.status'),'open') NOT IN ('archived','abandoned','resolved') GROUP BY budget, prefix ORDER BY budget, prefix;"
echo "-- BEFORE picture (view.% line DROPPED from the CASE), same sample"
sqlite3 -box "$DB" "SELECT CASE WHEN json_extract(json,'\$.ephemeral') IN (1,'true') THEN 'ephemeral' WHEN substr(key,11) LIKE 'loom-%' OR substr(key,11) LIKE 'reverie-%' OR substr(key,11) LIKE 'preoccupation-%' THEN 'reflective' ELSE 'durable' END AS budget, COUNT(*) AS n FROM state WHERE key >= 'curiosity.' AND key < 'curiosity/' AND COALESCE(json_extract(json,'\$.status'),'open') NOT IN ('archived','abandoned','resolved') GROUP BY budget ORDER BY budget;"
