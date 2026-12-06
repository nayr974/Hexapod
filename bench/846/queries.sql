-- ===== qa.sql =====
.mode list
.headers on
-- Q1: per note day (04:00-04:00 PST = 12:00Z-12:00Z), mood_history ticks
CREATE TEMP TABLE h AS
SELECT date(datetime(ts,'-12 hours')) d, ts,
       json_extract(json,'$.v') v, json_extract(json,'$.a') a,
       json_extract(json,'$.v_slow') vs, json_extract(json,'$.v_fast') vf,
       json_extract(json,'$.label') label
FROM ledger WHERE source='mood' AND ts>='2026-11-22T12:00:00Z'
  AND json_extract(json,'$.event')='mood_history';
CREATE TEMP TABLE rv AS SELECT d, v, row_number() OVER (PARTITION BY d ORDER BY v) rn, count(*) OVER (PARTITION BY d) n FROM h;
CREATE TEMP TABLE ra AS SELECT d, a, row_number() OVER (PARTITION BY d ORDER BY a) rn, count(*) OVER (PARTITION BY d) n FROM h;
SELECT 'Q1v' q, d, n, min(v) mn,
 max(CASE WHEN rn=(n*1+9)/10 THEN v END) p10, max(CASE WHEN rn=(n*2+9)/10 THEN v END) p20,
 max(CASE WHEN rn=(n*3+9)/10 THEN v END) p30, max(CASE WHEN rn=(n*4+9)/10 THEN v END) p40,
 max(CASE WHEN rn=(n*5+9)/10 THEN v END) p50, max(CASE WHEN rn=(n*6+9)/10 THEN v END) p60,
 max(CASE WHEN rn=(n*7+9)/10 THEN v END) p70, max(CASE WHEN rn=(n*8+9)/10 THEN v END) p80,
 max(CASE WHEN rn=(n*9+9)/10 THEN v END) p90, max(v) mx
FROM rv GROUP BY d ORDER BY d;
SELECT 'Q1a' q, d, n, min(a) mn,
 max(CASE WHEN rn=(n*1+9)/10 THEN a END) p10, max(CASE WHEN rn=(n*2+9)/10 THEN a END) p20,
 max(CASE WHEN rn=(n*3+9)/10 THEN a END) p30, max(CASE WHEN rn=(n*4+9)/10 THEN a END) p40,
 max(CASE WHEN rn=(n*5+9)/10 THEN a END) p50, max(CASE WHEN rn=(n*6+9)/10 THEN a END) p60,
 max(CASE WHEN rn=(n*7+9)/10 THEN a END) p70, max(CASE WHEN rn=(n*8+9)/10 THEN a END) p80,
 max(CASE WHEN rn=(n*9+9)/10 THEN a END) p90, max(a) mx
FROM ra GROUP BY d ORDER BY d;
SELECT 'Q1cap' q, d, count(*) n,
 round(avg(v>=0.95),3) v_top, round(avg(v<=-0.45),3) v_bot,
 round(avg(a>=0.95),3) a_top, round(avg(a<=0.05),3) a_bot,
 round(avg(vs>=0.95),3) vslow_top, round(avg(abs(vf)>=0.03),3) vfast_live,
 round(avg(v<0.28),3) v_below_rest, round(avg(v<0.15),3) v_below_warm
FROM h GROUP BY d ORDER BY d;
SELECT 'Q1all' q, count(*) n, round(avg(v>=0.95),3) v_top, round(avg(v<=-0.45),3) v_bot,
 round(avg(a>=0.95),3) a_top, round(avg(a<=0.05),3) a_bot, round(avg(vs>=0.95),3) vslow_top,
 round(avg(v<0.28),3) v_below_rest, round(avg(v<0.15),3) v_below_warm, round(avg(v),3) v_mean,
 round(avg(vs),3) vs_mean, round(avg(vf),4) vf_mean, round(max(vf),3) vf_max, round(min(vf),3) vf_min
FROM h;
-- Q2: grid label share by day (the console series' label)
SELECT 'Q2label' q, d, label, count(*) n, round(1.0*count(*)/(SELECT count(*) FROM h h2 WHERE h2.d=h.d),3) share FROM h GROUP BY d, label ORDER BY d, n DESC;
SELECT 'Q2label_all' q, label, count(*) n, round(1.0*count(*)/(SELECT count(*) FROM h),3) share FROM h GROUP BY label ORDER BY n DESC;
-- Q2b: feel_words' valence word step k = round((v-0.28)/0.1), as the prompt line's "underneath"
SELECT 'Q2k_all' q, CAST(round((v-0.28)/0.1) AS INT) k, (a>=0.5) bright_active, count(*) n, round(1.0*count(*)/(SELECT count(*) FROM h),3) share FROM h GROUP BY k, bright_active ORDER BY k, bright_active;
SELECT 'Q2k_day' q, d, sum(round((v-0.28)/0.1)>=7) k7plus, sum(round((v-0.28)/0.1) BETWEEN 3 AND 6) k3to6, sum(round((v-0.28)/0.1) BETWEEN 0 AND 2) k0to2, sum(round((v-0.28)/0.1)<0) kneg, count(*) n FROM h GROUP BY d ORDER BY d;
-- ===== qb.sql =====
.mode list
.headers on
CREATE TEMP TABLE x AS SELECT id, ts, date(datetime(ts,'-12 hours')) d, json_extract(json,'$.outcome') outcome, json_extract(json,'$.landed') landed, json_extract(json,'$.strength') s, json_extract(json,'$.feeling') feeling, json_extract(json,'$.dv') dv, json_extract(json,'$.da') da, json_extract(json,'$.trace') tr, json_extract(json,'$.pushed') pushed, substr(json_extract(json,'$.cause'), instr(json_extract(json,'$.cause'),':')+1) what, json_extract(json,'$.covers') covers FROM ledger WHERE source='mood' AND ts>='2026-11-22T12:00:00Z' AND json_extract(json,'$.event')='mood.exchange';
SELECT 'Q3x_landed' q, coalesce(landed, outcome) k, count(*) n, round(avg(s),2) mean_strength, round(avg(dv),4) mean_dv_applied, round(min(dv),4) min_dv, round(max(dv),4) max_dv, sum(dv=0) dv_zero, sum(covers) exchanges_covered FROM x GROUP BY k ORDER BY n DESC;
SELECT 'Q3x_strength' q, landed, s, count(*) n FROM x WHERE landed IN ('liked','disliked') GROUP BY landed, s;
SELECT 'Q3x_feeling' q, landed, feeling, count(*) n FROM x WHERE outcome='appraised' GROUP BY landed, feeling ORDER BY landed, n DESC;
SELECT 'Q3x_top_liked' q, what, count(*) n, round(avg(dv),4) mean_dv FROM x WHERE landed='liked' GROUP BY what ORDER BY n DESC LIMIT 10;
SELECT 'Q3x_top_disliked' q, what, count(*) n, round(avg(dv),4) mean_dv FROM x WHERE landed='disliked' GROUP BY what ORDER BY n DESC LIMIT 10;
-- subconscious feelings
CREATE TEMP TABLE t AS SELECT id, ts, json_extract(json,'$.feeling') f, json_extract(json,'$.strength') s, json_extract(json,'$.effect.feel') ef, json_extract(json,'$.filed') filed FROM ledger WHERE source='appraiser' AND ts>='2026-11-22T12:00:00Z' AND json_extract(json,'$.event')='subconscious.thought' AND json_extract(json,'$.feeling')!='';
SELECT 'Q3sub' q, f, count(*) n, round(avg(0.2+0.04*s),3) mean_intensity, sum(ef=1) pushed, sum(ef='refreshed') refreshed, sum(ef=0) not_taken FROM t GROUP BY f ORDER BY n DESC;
SELECT 'Q3sub_all' q, count(*) feelings, (SELECT count(*) FROM ledger WHERE source='appraiser' AND ts>='2026-11-22T12:00:00Z' AND json_extract(json,'$.event')='subconscious.thought') thoughts FROM t;
-- inner life FEEL effects (tag not recorded)
SELECT 'Q3il' q, count(*) passes, sum(coalesce(json_extract(json,'$.effects.FEEL'),0)) feel_effects FROM ledger WHERE source='route' AND ts>='2026-11-22T12:00:00Z' AND json_extract(json,'$.event')='mind.inner_life';
-- engagement moves the mood hears
SELECT 'Q3eng' q, json_extract(json,'$.move') mv, sum(json_extract(json,'$.level')>=0.5) at_or_over_lively, count(*) n FROM ledger WHERE source='social' AND ts>='2026-11-22T12:00:00Z' AND json_extract(json,'$.event')='social.engagement' AND json_extract(json,'$.move') IN ('rise','miss') GROUP BY mv;
-- ===== qc.sql =====
.mode list
.headers on
CREATE TEMP TABLE x AS SELECT id, ts, date(datetime(ts,'-12 hours')) d, json_extract(json,'$.outcome') outcome, json_extract(json,'$.landed') landed, json_extract(json,'$.dv') dv FROM ledger WHERE source='mood' AND ts>='2026-11-22T12:00:00Z' AND json_extract(json,'$.event')='mood.exchange';
SELECT 'Q3x_day' q, d, sum(landed='liked') n_liked, sum(landed='disliked') n_disliked, sum(landed='nothing') n_nothing, sum(outcome='failed') n_failed, round(sum(CASE WHEN dv>0 THEN dv END),3) pos_dv, round(sum(CASE WHEN dv<0 THEN dv END),3) neg_dv FROM x GROUP BY d ORDER BY d;
CREATE TEMP TABLE h AS SELECT id, ts, json_extract(json,'$.v') v, json_extract(json,'$.v_fast') vf, json_extract(json,'$.label') label FROM ledger WHERE source='mood' AND ts>='2026-11-22T12:00:00Z' AND json_extract(json,'$.event')='mood_history';
CREATE TEMP TABLE neg AS
 SELECT id, ts, 'exchange:disliked' src, dv FROM x WHERE landed='disliked' AND dv<0
 UNION ALL
 SELECT id, ts, 'subconscious:'||json_extract(json,'$.feeling'), NULL FROM ledger WHERE source='appraiser' AND ts>='2026-11-22T12:00:00Z' AND json_extract(json,'$.event')='subconscious.thought' AND json_extract(json,'$.feeling') IN ('sad','angry','confused') AND json_extract(json,'$.effect.feel')=1;
SELECT 'Q4neg' q, n.id, n.ts, n.src, round(n.dv,4) dv,
 (SELECT round(v,3) FROM h WHERE h.id<n.id ORDER BY id DESC LIMIT 1) v_before,
 (SELECT round(v,3) FROM h WHERE h.id>n.id ORDER BY id LIMIT 1) v_after1,
 (SELECT round(vf,3) FROM h WHERE h.id>n.id ORDER BY id LIMIT 1) vf_after1,
 (SELECT round(v,3) FROM h WHERE h.id>n.id ORDER BY id LIMIT 1 OFFSET 1) v_after2,
 (SELECT label FROM h WHERE h.id<n.id ORDER BY id DESC LIMIT 1) label_before,
 (SELECT label FROM h WHERE h.id>n.id ORDER BY id LIMIT 1) label_after1,
 (SELECT round((julianday(h.ts)-julianday(n.ts))*1440,1) FROM h WHERE h.id>n.id AND h.v >= (SELECT v FROM h h2 WHERE h2.id<n.id ORDER BY id DESC LIMIT 1) ORDER BY id LIMIT 1) min_to_recover
FROM neg n ORDER BY n.id DESC LIMIT 5;
SELECT 'Q4neg_last5_exchange' q, n.id, n.ts, round(n.dv,4) dv,
 (SELECT round(v,3) FROM h WHERE h.id<n.id ORDER BY id DESC LIMIT 1) v_before,
 (SELECT round(v,3) FROM h WHERE h.id>n.id ORDER BY id LIMIT 1) v_after1,
 (SELECT round(v,3) FROM h WHERE h.id>n.id ORDER BY id LIMIT 1 OFFSET 1) v_after2,
 (SELECT round((julianday(h.ts)-julianday(n.ts))*1440,1) FROM h WHERE h.id>n.id AND h.v >= (SELECT v FROM h h2 WHERE h2.id<n.id ORDER BY id DESC LIMIT 1) ORDER BY id LIMIT 1) min_to_recover
FROM neg n WHERE src='exchange:disliked' ORDER BY n.id DESC LIMIT 5;
-- ===== qd.sql =====
.mode list
.headers on
SELECT 'Q3x_tot' q, count(*) n, sum(json_extract(json,'$.landed')='liked') liked, sum(json_extract(json,'$.landed')='disliked') disliked, round(sum(CASE WHEN json_extract(json,'$.dv')>0 THEN json_extract(json,'$.dv') END),3) pos_dv, round(sum(CASE WHEN json_extract(json,'$.dv')<0 THEN json_extract(json,'$.dv') END),3) neg_dv, round(sum(CASE WHEN json_extract(json,'$.landed')='liked' THEN 0.06*json_extract(json,'$.strength') END),3) liked_nominal, round(sum(CASE WHEN json_extract(json,'$.landed')='disliked' THEN -0.06*json_extract(json,'$.strength') END),3) disliked_nominal FROM ledger WHERE source='mood' AND ts>='2026-11-22T12:00:00Z' AND json_extract(json,'$.event')='mood.exchange';
SELECT 'Q3sub_nominal' q, round(sum(CASE f WHEN 'happy' THEN 1.0 WHEN 'excited' THEN 0.8 WHEN 'affectionate' THEN 1.0 WHEN 'curious' THEN 0.4 WHEN 'surprised' THEN 0.1 WHEN 'focused' THEN 0.2 ELSE 0 END * 0.15*(0.2+0.04*s)),3) pos_nominal_dv, round(sum(CASE f WHEN 'confused' THEN -0.5 WHEN 'sad' THEN -1.0 WHEN 'angry' THEN -1.0 ELSE 0 END * 0.15*(0.2+0.04*s)),3) neg_nominal_dv FROM (SELECT json_extract(json,'$.feeling') f, json_extract(json,'$.strength') s FROM ledger WHERE source='appraiser' AND ts>='2026-11-22T12:00:00Z' AND json_extract(json,'$.event')='subconscious.thought' AND json_extract(json,'$.effect.feel')=1);
SELECT 'Q4excess' q, count(*) n, sum(json_extract(json,'$.v_slow')+json_extract(json,'$.v_fast')>1.0) over_cap, round(avg(CASE WHEN json_extract(json,'$.v_slow')+json_extract(json,'$.v_fast')>1.0 THEN json_extract(json,'$.v_slow')+json_extract(json,'$.v_fast')-1.0 END),3) mean_excess, round(max(json_extract(json,'$.v_slow')+json_extract(json,'$.v_fast')-1.0),3) max_excess, sum(json_extract(json,'$.v')>=0.999) at_cap FROM ledger WHERE source='mood' AND ts>='2026-11-22T12:00:00Z' AND json_extract(json,'$.event')='mood_history' AND json_extract(json,'$.v_slow') IS NOT NULL;
-- emotion tags in the robot's replies
CREATE TEMP TABLE tr AS SELECT date(datetime(ts,'-12 hours')) d, text FROM turns WHERE ts>='2026-11-22T12:00:00Z' AND role='assistant';
SELECT 'Q5turns' q, count(*) n, sum(instr(text,'[EMOTION:')>0) with_tag FROM tr;
WITH tags(tag) AS (VALUES ('happy'),('sad'),('surprised'),('curious'),('thinking'),('confused'),('excited'),('affectionate'),('sleepy'),('focused'),('angry'))
SELECT 'Q5tag' q, tag, sum((length(text)-length(replace(lower(text),'[emotion:'||tag||']','')))/length('[emotion:'||tag||']')) n FROM tr, tags GROUP BY tag ORDER BY n DESC;
WITH tags(tag) AS (VALUES ('happy'),('sad'),('confused'),('angry'),('affectionate'),('curious'))
SELECT 'Q5tag_day' q, d, tag, sum((length(text)-length(replace(lower(text),'[emotion:'||tag||']','')))/length('[emotion:'||tag||']')) n FROM tr, tags GROUP BY d, tag ORDER BY d, tag;
-- ===== q6.sql =====
.mode list
.headers on
SELECT 'cur_res_day' q, date(datetime(json_extract(json,'$.resolved_at'),'-12 hours')) d, count(*) n FROM state WHERE json_type(json,'$.resolved_at')='text' AND key LIKE 'curiosity.%' AND json_extract(json,'$.resolved_at')>='2026-11-22T12:00:00' GROUP BY d ORDER BY d;
SELECT 'goals_closed_day' q, date(datetime(ts,'-12 hours')) d, count(*) FROM ledger WHERE source='becoming' AND ts>='2026-11-22T12:00:00Z' AND json_extract(json,'$.event')='goals.closed' GROUP BY d;
-- slow-layer steps between consecutive ticks
CREATE TEMP TABLE h AS SELECT id, date(datetime(ts,'-12 hours')) d, json_extract(json,'$.v_slow') vs, json_extract(json,'$.v') v, json_extract(json,'$.v_fast') vf FROM ledger WHERE source='mood' AND ts>='2026-11-24T12:00:00Z' AND json_extract(json,'$.event')='mood_history' AND json_extract(json,'$.v_slow') IS NOT NULL;
CREATE TEMP TABLE s AS SELECT d, vs - lag(vs) OVER (ORDER BY id) dvs, vs FROM h;
SELECT 'slow_steps' q, d, count(*) n, sum(dvs>0.005) up_ticks, round(sum(CASE WHEN dvs>0 THEN dvs END),3) up_sum, sum(dvs<-0.02) down_big, round(sum(CASE WHEN dvs<0 THEN dvs END),3) down_sum, round(min(vs),3) vs_min, round(avg(vs),3) vs_mean, round(max(vs),3) vs_max FROM s GROUP BY d ORDER BY d;
SELECT 'fast' q, d, round(avg(vf),3) vf_mean, round(max(vf),3) vf_max, round(min(vf),3) vf_min, sum(vf< -0.03) neg_ticks, sum(vf>0.03) pos_ticks, count(*) n FROM h GROUP BY d ORDER BY d;
-- ===== q7.sql =====
.mode list
.headers on
SELECT 'cur_res_path' q, date(datetime(json_extract(json,'$.resolved_at'),'-12 hours')) d,
 sum(json_type(json,'$.not_his') IS NULL AND json_type(json,'$.told') IS NULL) via_resolve,
 sum(json_type(json,'$.not_his') IS NOT NULL OR json_type(json,'$.told') IS NOT NULL) other_path,
 sum(json_extract(json,'$.resolved_frivolous')=1) frivolous
FROM state WHERE json_type(json,'$.resolved_at')='text' AND key LIKE 'curiosity.%' AND json_extract(json,'$.resolved_at')>='2026-11-22T12:00:00' GROUP BY d ORDER BY d;
-- ===== q8.sql =====
.mode list
.headers on
SELECT 'res_hour_pst' q, CAST(strftime('%H', datetime(json_extract(json,'$.resolved_at'),'-8 hours')) AS INT) h, count(*) n FROM state WHERE json_type(json,'$.resolved_at')='text' AND key LIKE 'curiosity.%' AND json_extract(json,'$.resolved_at')>='2026-11-24T12:00:00' AND json_type(json,'$.not_his') IS NULL AND json_type(json,'$.told') IS NULL GROUP BY h;
SELECT 'v_by_hour_pst' q, CAST(strftime('%H', datetime(ts,'-8 hours')) AS INT) h, count(*) n, round(avg(json_extract(json,'$.v')),3) v, round(avg(json_extract(json,'$.v_slow')),3) vs, round(avg(json_extract(json,'$.v_fast')),3) vf, round(avg(json_extract(json,'$.v')>=0.95),3) top FROM ledger WHERE source='mood' AND ts>='2026-11-25T12:00:00Z' AND json_extract(json,'$.event')='mood_history' GROUP BY h;
-- ===== qe.sql =====
.mode list
.headers on
CREATE TEMP TABLE h AS SELECT id, ts, json_extract(json,'$.v_slow') vs FROM ledger WHERE source='mood' AND ts>='2026-11-25T12:00:00Z' AND json_extract(json,'$.event')='mood_history';
CREATE TEMP TABLE s AS SELECT ts, vs - lag(vs) OVER (ORDER BY id) dvs FROM h;
SELECT 'slow_up_by_hour' q, CAST(strftime('%H', datetime(ts,'-8 hours')) AS INT) hr, sum(dvs>0.005) up_ticks, round(sum(CASE WHEN dvs>0 THEN dvs END),3) up_sum, count(*) n FROM s GROUP BY hr;
SELECT 'res_via' q, json_extract(json,'$.resolve_via') via, CAST(strftime('%H', datetime(json_extract(json,'$.resolved_at'),'-8 hours')) AS INT) hr, count(*) FROM state WHERE json_type(json,'$.resolved_at')='text' AND key LIKE 'curiosity.%' AND json_extract(json,'$.resolved_at')>='2026-11-25T12:00:00' GROUP BY via, hr HAVING count(*)>=15 ORDER BY 4 DESC;
SELECT 'res_via_all' q, json_extract(json,'$.resolve_via') via, count(*) FROM state WHERE json_type(json,'$.resolved_at')='text' AND key LIKE 'curiosity.%' AND json_extract(json,'$.resolved_at')>='2026-11-22T12:00:00' GROUP BY via ORDER BY 3 DESC;
-- ===== qf.sql =====
.mode list
.headers on
SELECT 'Q5bands' q, CASE WHEN ts<'2026-11-25T12:00:00Z' THEN 'pre(11-22..11-24)' ELSE 'post(11-25..12-05)' END w, count(*) n,
 round(avg(v>=0.34),3) warm_stance, round(avg(v>=0.455),3) voice_on, round(avg(v>=0.58),3) approach_full, round(avg(v>=0.78),3) voice_full, round(avg(v>=0.95),3) near_cap, round(avg(v<0.28),3) below_rest, round(avg(v<0.15),3) below_warm_band
FROM (SELECT ts, json_extract(json,'$.v') v FROM ledger WHERE source='mood' AND ts>='2026-11-22T12:00:00Z' AND json_extract(json,'$.event')='mood_history') GROUP BY w;
-- ===== q5.sql =====
.mode list
.headers on
SELECT 'dayoff' q, ts, json_extract(json,'$.v') v, json_extract(json,'$.a') a, json_extract(json,'$.dv') dv, json_extract(json,'$.day_offset_v') dov FROM ledger WHERE source='becoming' AND ts>='2026-11-22T12:00:00Z' AND json_extract(json,'$.event')='mood_day_offset';
SELECT 'dayoff_keys' q, group_concat(j.key) FROM (SELECT json FROM ledger WHERE source='becoming' AND json_extract(json,'$.event')='mood_day_offset' ORDER BY id DESC LIMIT 1) r, json_each(r.json) j;
SELECT 'cur_res' q, json_type(json,'$.resolved_at') t, typeof(json_extract(json,'$.resolved_at')) ty, count(*) FROM state WHERE json_type(json,'$.resolved_at') IS NOT NULL AND key LIKE 'curiosity.%' GROUP BY t, ty;
-- ===== qs.sql =====
.mode list
SELECT 'state_ts', ts, updated_at FROM state WHERE key='mind.mood';
SELECT 'nums', json_extract(json,'$.valence'), json_extract(json,'$.slow_valence'), json_extract(json,'$.fast_valence'), json_extract(json,'$.valence_baseline'), json_extract(json,'$.valence_baseline_offset'), json_extract(json,'$.day_offset_v'), json_extract(json,'$.arousal'), json_extract(json,'$.label'), json_extract(json,'$.suggested_emotion'), json_extract(json,'$.bored'), json_extract(json,'$.frustration') FROM state WHERE key='mind.mood';
SELECT 'line', json_extract(json,'$.mood_line') FROM state WHERE key='mind.mood';
SELECT 'stance', json_extract(json,'$.stance.line') FROM state WHERE key='mind.mood';
SELECT 'ep', j.key, json_extract(j.value,'$.intensity'), json_extract(j.value,'$.source') FROM state, json_each(state.json,'$.episodes') j WHERE state.key='mind.mood';
SELECT 'nudge', datetime(json_extract(j.value,'$.at'),'unixepoch'), json_extract(j.value,'$.dv'), json_extract(j.value,'$.da'), json_extract(j.value,'$.source') FROM state, json_each(state.json,'$.recent_nudges') j WHERE state.key='mind.mood';
SELECT 'trace', substr(j.key, instr(j.key,':')+1), round(json_extract(j.value,'$.t'),3) FROM state, json_each(state.json,'$.traces') j WHERE state.key='mind.mood';
SELECT 'dayfelt', j.key, j.value FROM state, json_each(state.json,'$.day_felt') j WHERE state.key='mind.mood';
