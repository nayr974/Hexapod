#!/usr/bin/env bash
# Brief 301 reader. READ-ONLY on the live store (mode=ro); never Store.open.
# Every ledger query carries an explicit source=. One argument: the section.
set -euo pipefail
DB='file:/home/ryan/.local/share/hexapod/hexapod.db?mode=ro'
Q() { sqlite3 -header -column "$DB" "$1"; }
case "${1:-all}" in
turns)
  echo "# turns, his window 18:12:15.437Z .. ${2:-now}"
  Q "SELECT ts,turn_seq,role,COALESCE(source,'(null)') AS source,
      COALESCE(NULLIF(speaker,''),'(no tag -> console \"you\")') AS speaker,
      COALESCE(NULLIF(speaker_epoch,''),'(none)') AS epoch, length(text) AS chars
     FROM turns WHERE ts>='2026-10-29T18:12:15.437Z' ORDER BY ts;"
  echo; echo "# per-source breakdown (his are source IN ('voice','web'); overheard separate)"
  Q "SELECT COALESCE(source,'(null)') AS source, role, COUNT(*) AS n
     FROM turns WHERE ts>='2026-10-29T18:12:15.437Z' GROUP BY source, role ORDER BY n DESC;"
  ;;
marks)
  echo "# every final turn_marks row the 297 fields have ever carried"
  Q "SELECT ts,
      json_extract(json,'\$.second_pass_clip_s')  AS clip_s,
      json_extract(json,'\$.second_pass_lead_s')  AS lead_s,
      json_extract(json,'\$.second_pass_truncated') AS trunc,
      json_extract(json,'\$.streaming_chars')     AS str_ch,
      json_extract(json,'\$.second_pass_chars')   AS sp_ch,
      json_extract(json,'\$.texts_differ')        AS diff,
      json_extract(json,'\$.stt_source')          AS src,
      json_extract(json,'\$.mic.seconds')         AS mic_s
     FROM ledger WHERE source='gateway'
       AND json_extract(json,'\$.event')='turn_marks'
       AND json_extract(json,'\$.reason')='final'
       AND json_type(json,'\$.second_pass_clip_s') IS NOT NULL
     ORDER BY ts;"
  echo; echo "# all-time control: json_type of the field over every turn_marks row"
  Q "SELECT COALESCE(json_type(json,'\$.second_pass_clip_s'),'(key absent)') AS t, COUNT(*) AS n
     FROM ledger WHERE source='gateway' AND json_extract(json,'\$.event')='turn_marks'
     GROUP BY t ORDER BY n DESC;"
  ;;
cut)
  echo "# turn_cut VAD probability and RMS at the two 18:40 finals"
  Q "SELECT ts, json_extract(json,'\$.turn_marks_id') AS marks_id,
      json_extract(json,'\$.partial_chars') AS partial_chars,
      json_extract(json,'\$.vad') AS vad,
      json_extract(json,'\$.vad_threshold') AS thr,
      (SELECT MAX(CAST(p.value AS REAL)) FROM json_each(ledger.json,'\$.prob') p) AS prob_max,
      (SELECT MAX(CAST(r.value AS REAL)) FROM json_each(ledger.json,'\$.rms') r)  AS rms_max,
      json_extract(json,'\$.frames') AS frames
     FROM ledger WHERE source='gateway'
       AND json_extract(json,'\$.event')='turn_cut'
       AND ts>='2026-10-29T18:40:20' AND ts<='2026-10-29T18:40:30' ORDER BY ts;"
  ;;
label)
  echo "# turns.speaker is the ENGINE tag; the console renders (row.speaker || \"you\")"
  Q "SELECT COALESCE(NULLIF(speaker,''),'(no tag -> \"you\")') AS speaker, source, COUNT(*) AS n
     FROM turns WHERE role='user' AND source IN ('voice','web')
       AND ts>='2026-10-26T05:15:00Z' GROUP BY speaker, source ORDER BY n DESC;"
  echo; echo "# all-time control, same predicate, no time bound"
  Q "SELECT COALESCE(NULLIF(speaker,''),'(no tag)') AS speaker, COUNT(*) AS n
     FROM turns WHERE role='user' AND source IN ('voice','web') GROUP BY speaker ORDER BY n DESC;"
  echo; echo "# overheard, counted separately"
  Q "SELECT COALESCE(NULLIF(speaker,''),'(no tag)') AS speaker, COUNT(*) AS n
     FROM turns WHERE source='overheard' AND ts>='2026-10-26T05:15:00Z' GROUP BY speaker ORDER BY n DESC;"
  echo; echo "# the brain DID name him on the very turn the console called speaker_1"
  Q "SELECT key, name, face_id, confidence, bound_by FROM speaker_bindings
     WHERE key LIKE '7742a22d%' ORDER BY seq_floor;"
  ;;
mute)
  echo "# the console's own mute/volume actions either side of the event"
  Q "SELECT ts, json_extract(json,'\$.action') AS action,
      json_extract(json,'\$.muted') AS muted, json_extract(json,'\$.level') AS level
     FROM ledger WHERE source='console'
       AND json_extract(json,'\$.event')='robot_action'
       AND ts>='2026-10-29T18:15:00' AND ts<='2026-10-29T18:59:00' ORDER BY ts;"
  ;;
admit)
  echo "# turn_admitted: the phantom was admitted with no speaker at all"
  Q "SELECT ts, json_extract(json,'\$.turn_seq') AS seq,
      json_extract(json,'\$.trigger') AS trigger, json_extract(json,'\$.via') AS via,
      COALESCE(json_extract(json,'\$.speaker'),'(null)') AS speaker,
      COALESCE(json_extract(json,'\$.speaker_epoch'),'(null)') AS epoch,
      json_extract(json,'\$.n_present') AS n_present,
      json_extract(json,'\$.commit_to_admit_ms') AS commit_to_admit_ms
     FROM ledger WHERE source='gateway'
       AND json_extract(json,'\$.event')='turn_admitted'
       AND ts>='2026-10-29T18:40:20' AND ts<='2026-10-29T18:40:30' ORDER BY ts;"
  echo; echo "# stt_diarization: none in his whole window; all-time control"
  Q "SELECT COUNT(*) AS in_window FROM ledger WHERE source='gateway'
       AND json_extract(json,'\$.event')='stt_diarization' AND ts>='2026-10-29T18:12:00';"
  Q "SELECT COUNT(*) AS all_time FROM ledger WHERE source='gateway'
       AND json_extract(json,'\$.event')='stt_diarization';"
  ;;
music)
  echo "# what was playing, and since when"
  Q "SELECT ts, name, substr(COALESCE(result,''),1,120) AS result
     FROM tool_calls WHERE ts>='2026-10-29T18:15:00' AND ts<='2026-10-29T18:59:00'
       AND name LIKE 'roon%' ORDER BY ts;"
  ;;
all) for s in turns marks cut label mute admit music; do echo "===== $s"; "$0" "$s"; echo; done ;;
esac
