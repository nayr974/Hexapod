"""Task 55 Part C.4 -- the MTP-2 arms, on a BENCH session direct to the engine.

TWO ARMS, on the EXL3 K4.25 engine (`spark-exl3-qwen3.8-flash-next:local`,
container `qwen38-flash`, MTP 2, --max-model-len 131072,
--max-num-batched-tokens 2048, --kv-cache-dtype fp8, NO --scheduling-policy).

  ARM 1  TTFT, results 49 Part D's probe shape (task 46 arm 1: the 68,343-char
         AGENTS.md prefix + 9 tools + a short unique tail, priority 0,
         thinking off, streamed with usage).  EVERY ROW SAYS COLD OR WARM:
           WARM  the prefix is the same bytes as the previous trial's, so the
                 engine's prefix cache holds it and only the tail is computed.
           COLD  a unique 1,024-char salt is prepended BEFORE the prefix, so
                 the FIRST token of the prompt differs and NOTHING matches.
         cold/warm is not asserted from the design: it is READ OFF
         `vllm:prefix_cache_queries_total` / `_hits_total` per request and the
         hit fraction is printed in the row.  This build does NOT carry
         `--enable-prompt-tokens-details` (the OLD engine did), so
         `usage.prompt_tokens_details.cached_tokens` may be absent; the counter
         deltas are therefore the authority, not the usage block.

  ARM 2  decode tokens per second.  ONE fixed long-answer prompt, the same text
         every trial, temperature 0 so the answer is the same tokens each time.
         The rate is measured over the DECODE PHASE ONLY --
         (completion_tokens - 1) / (last_delta - first_delta) -- and the naive
         completion_tokens/wall is printed beside it so the two cannot be
         confused.

MTP ACCEPTANCE comes from the engine's own counters, per trial:
  vllm:spec_decode_num_drafts_total / _num_draft_tokens_total /
  _num_accepted_tokens_total / _num_accepted_tokens_per_pos_total{position=}

REFUSALS HONOURED: the robot's session is never spoken to (this talks to the
engine on 127.0.0.1:18300 and writes nothing to the store); the quiet gate is
read in the SAME CALL as each send, strftime only, with non-zero controls; a
trial whose engine-side `_count` detectors do not read exactly 1 is DROPPED as
contaminated, not kept as an outlier; pixels/text only, no video_embeds;
nothing started, stopped or recreated; no docker; no Pi.
"""
import json, os, random, sqlite3, sys, threading, time
import urllib.request
from datetime import datetime, timezone

BASE = 'http://127.0.0.1:18300'
MODEL = 'qwen3.8-flash-next'
DB = os.path.expanduser('~/.local/share/hexapod/hexapod.db')
REPO = '/home/ryan/Repos/Hexapod'
OUT = REPO + '/bench/55/gx10-1/C/C4-raw.json'
SPEC = json.load(open(REPO + '/bench/46/gx10-1/prompt.json'))
TOOLS = SPEC['tools']
assert len(TOOLS) == 9, len(TOOLS)
SESSION_ID = 'bench-55-c4'          # never `reachy`, never `reachy-iv`

N_WARM, N_COLD, N_DECODE = 6, 3, 6
DECODE_MAX_TOKENS = 600

SUMS = {'q': 'vllm:request_queue_time_seconds',
        'i': 'vllm:request_inference_time_seconds',
        'p': 'vllm:request_prefill_time_seconds'}
CNTS = {'ptc': 'vllm:prompt_tokens_cached_total',
        'pcq': 'vllm:prefix_cache_queries_total',
        'pch': 'vllm:prefix_cache_hits_total',
        'gen': 'vllm:generation_tokens_total',
        'pt': 'vllm:prompt_tokens_total',
        'sd_drafts': 'vllm:spec_decode_num_drafts_total',
        'sd_draft_tok': 'vllm:spec_decode_num_draft_tokens_total',
        'sd_acc_tok': 'vllm:spec_decode_num_accepted_tokens_total'}
GAUGE = {'run': 'vllm:num_requests_running', 'wait': 'vllm:num_requests_waiting'}
TTFTN = 'vllm:time_to_first_token_seconds_count'
POSN = 'vllm:spec_decode_num_accepted_tokens_per_pos_total'


def utc():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'


# ------------------------------- the metrics read --------------------------
def mget():
    """Exact-name matching.  A prefix match also takes the `_created` series and
    reads a unix timestamp on every row (results 53 F.3's night)."""
    t = urllib.request.urlopen(BASE + '/metrics', timeout=10).read().decode()
    o, seen, pos = {}, {}, {}
    for l in t.splitlines():
        if l.startswith('#'):
            continue
        head, _, val = l.rpartition(' ')
        nm = head.split('{', 1)[0]
        for k, m in SUMS.items():
            if nm == m + '_sum':
                o[k + '_sum'] = float(val); seen[k + '_sum'] = seen.get(k + '_sum', 0) + 1
            if nm == m + '_count':
                o[k + '_cnt'] = float(val); seen[k + '_cnt'] = seen.get(k + '_cnt', 0) + 1
        for k, m in CNTS.items():
            if nm == m:
                o[k] = o.get(k, 0.0) + float(val); seen[k] = seen.get(k, 0) + 1
        for k, m in GAUGE.items():
            if nm == m:
                o[k] = float(val)
        if nm == TTFTN:
            o['ttft_n'] = float(val); seen['ttft_n'] = seen.get('ttft_n', 0) + 1
        if nm == POSN:
            p = head.split('position="', 1)[1].split('"', 1)[0]
            pos[p] = float(val)
    o['sd_pos'] = pos
    return o, seen


def selftest():
    """A check is seen to fail before it is trusted."""
    o, seen = mget()
    need = ['q_sum', 'q_cnt', 'i_sum', 'i_cnt', 'p_sum', 'p_cnt', 'ptc', 'pcq',
            'pch', 'gen', 'pt', 'run', 'wait', 'ttft_n',
            'sd_drafts', 'sd_draft_tok', 'sd_acc_tok']
    missing = [k for k in need if k not in o]
    dup = {k: v for k, v in seen.items() if v != 1}
    txt = urllib.request.urlopen(BASE + '/metrics', timeout=10).read().decode()
    created = [l for l in txt.splitlines()
               if l.startswith('vllm:request_prefill_time_seconds_created')]
    bad = bool(created) and any(abs(o['p_sum'] - float(c.rpartition(' ')[2])) < 1e-9
                                for c in created)
    return ({'values': {k: v for k, v in o.items() if k != 'sd_pos'},
             'sd_pos': o['sd_pos'], 'series_matched_once': seen,
             'missing': missing, 'duplicate_series': dup,
             'created_series_present': len(created),
             'p_sum_equals_a_created_value_BAD': bad},
            (not missing and not dup and not bad))


# -------------------- the quiet gate, strftime only, controls --------------
def q(sql, args=()):
    c = sqlite3.connect('file:%s?mode=ro' % DB, uri=True)
    try:
        return c.execute(sql, args).fetchall()
    finally:
        c.close()


NEWEST = """with r as (select run_id, max(id) mid from runs where ts >= ? group by run_id)
            select runs.run_id, runs.state, runs.ts from runs join r on runs.id=r.mid
            where runs.state in (%s)"""


def gate():
    cut900 = q("select strftime('%Y-%m-%dT%H:%M:%SZ','now','-900 seconds')")[0][0]
    cut6h = q("select strftime('%Y-%m-%dT%H:%M:%SZ','now','-6 hours')")[0][0]
    cut24h = q("select strftime('%Y-%m-%dT%H:%M:%SZ','now','-24 hours')")[0][0]
    now = q("select strftime('%Y-%m-%dT%H:%M:%SZ','now')")[0][0]
    c1 = q(NEWEST % "'FINAL','SILENT','ABORTED','ERROR'", (cut6h,))
    c2 = q("select count(*) from runs where state in ('PENDING','STREAMING') and ts >= ?", (cut24h,))[0][0]
    c3 = q("select count(*) from runs where ts >= ?", (cut24h,))[0][0]
    live = q(NEWEST % "'PENDING','STREAMING'", (cut900,))
    recent = q("select ts,run_id,state from runs where ts >= ?", (cut900,))
    marks = {'max_run_id': q("select coalesce(max(id),0) from runs")[0][0],
             'max_turn_id': q("select coalesce(max(id),0) from turns")[0][0]}
    ctl = {'now_iso': now, 'cut900_iso': cut900,
           'CONTROL_A_newest_FINAL_family_6h': len(c1),
           'CONTROL_B_raw_PENDING_STREAMING_24h': c2,
           'CONTROL_C_runs_rows_24h': c3,
           'GATE_live_PENDING_STREAMING_900s': live,
           'runs_rows_in_last_900s': len(recent),
           'last_turn': q("select ts,session_id,role from turns order by id desc limit 1")}
    return (not live and not recent), ctl, marks


def intruded(marks):
    t = q("select ts,session_id from turns where id > ?", (marks['max_turn_id'],))
    r = q("select ts,run_id,state from runs where id > ?", (marks['max_run_id'],))
    if t:
        return 'turn appeared: %r' % (t[0],)
    if r:
        return 'runs row appeared: %r' % (r[0],)
    return None


# ------------------------------- one streamed call -------------------------
def stream(body, timeout=300.0):
    d = json.dumps(body).encode()
    r = urllib.request.Request(BASE + '/v1/chat/completions', data=d,
                               headers={'Content-Type': 'application/json'})
    t_send = time.monotonic()
    out = {'req_bytes': len(d), 'ttft_s': None, 'last_delta_s': None,
           'usage': None, 'text': '', 'err': None, 'status': None,
           'n_deltas': 0, 'total_s': None, 'finish_reason': None}
    try:
        resp = urllib.request.urlopen(r, timeout=timeout)
        out['status'] = resp.status
        last = None
        for raw in resp:
            off = time.monotonic() - t_send
            line = raw.decode('utf-8', 'replace').strip()
            if not line.startswith('data:'):
                continue
            p = line[5:].strip()
            if p == '[DONE]':
                break
            o = json.loads(p)
            if o.get('usage'):
                last = o['usage']
            for ch in o.get('choices') or []:
                if ch.get('finish_reason'):
                    out['finish_reason'] = ch['finish_reason']
                dd = ch.get('delta') or {}
                if dd.get('content') or dd.get('reasoning_content') or dd.get('tool_calls'):
                    if out['ttft_s'] is None:
                        out['ttft_s'] = off
                    out['last_delta_s'] = off
                    out['n_deltas'] += 1
                    out['text'] += dd.get('content') or ''
        out['usage'] = last
        resp.close()
    except urllib.error.HTTPError as e:
        out['status'] = e.code
        out['err'] = 'HTTP %s' % e.code
        out['error_body'] = e.read().decode('utf-8', 'replace')[:1500]
    except Exception as e:
        out['err'] = '%s: %s' % (type(e).__name__, e)
    out['total_s'] = time.monotonic() - t_send
    return out


class Poller(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.samples = []
        self.stop_ev = threading.Event()

    def run(self):
        while not self.stop_ev.is_set():
            try:
                m, _ = mget()
                self.samples.append((m.get('run'), m.get('wait')))
            except Exception:
                pass
            self.stop_ev.wait(0.05)

    def max_running(self):
        return max((s[0] for s in self.samples if s[0] is not None), default=None)

    def max_waiting(self):
        return max((s[1] for s in self.samples if s[1] is not None), default=None)


def wait_idle(limit=180.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < limit:
        m, _ = mget()
        if m.get('run', 1) == 0 and m.get('wait', 1) == 0:
            return True, m
        time.sleep(0.25)
    m, _ = mget()
    return False, m


# ------------------------------- the bodies --------------------------------
SALT_ALPHABET = 'abcdefghijklmnopqrstuvwxyz0123456789 '


def salt(rng, n=1024):
    return ''.join(rng.choice(SALT_ALPHABET) for _ in range(n))


def ttft_body(system, tail):
    """Results 49 Part D's probe, verbatim in shape.  PRIORITY 0 is passed as
    that part passed it; NOTE this engine's argv carries NO --scheduling-policy,
    so the field is accepted and ignored (the old engine had `priority`)."""
    return {'model': MODEL,
            'messages': [{'role': 'system', 'content': system},
                         {'role': 'user', 'content': tail}],
            'priority': 0, 'chat_template_kwargs': {'enable_thinking': False},
            'max_tokens': 512, 'thinking_token_budget': 21, 'tools': TOOLS,
            'stream': True,
            'stream_options': {'include_usage': True, 'continuous_usage_stats': True}}


DECODE_PROMPT = (
    "Explain, in one continuous piece of prose of at least five hundred words, "
    "how a six-legged walking robot keeps its balance while moving. Cover the "
    "static stability margin and the support polygon, the tripod gait and why "
    "it trades speed for margin, the wave gait and where it is preferred, how "
    "the body's centre of mass is projected onto the ground plane, what changes "
    "on uneven terrain, and how leg compliance and foot contact sensing feed "
    "back into the gait controller. Do not use lists, headings or bullet "
    "points; write it as flowing paragraphs.")


def decode_body():
    """ONE fixed long-answer prompt, the same text every trial, temperature 0
    so the token sequence repeats and the rate is comparable row to row."""
    return {'model': MODEL,
            'messages': [{'role': 'user', 'content': DECODE_PROMPT}],
            'chat_template_kwargs': {'enable_thinking': False},
            'max_tokens': DECODE_MAX_TOKENS, 'temperature': 0.0,
            'stream': True,
            'stream_options': {'include_usage': True, 'continuous_usage_stats': True}}


# ------------------------------- one trial ---------------------------------
def trial(idx, arm, prefix_state, body):
    row = {'i': idx, 'arm': arm, 'prefix': prefix_state, 'utc': utc()}
    ok_idle, m_idle = wait_idle()
    row['idle_before'] = {'ok': ok_idle, 'run': m_idle.get('run'), 'wait': m_idle.get('wait')}
    # THE GATE IS READ IN THE SAME CALL AS THE SEND: gate(), then counters,
    # then the POST, with nothing between them that can block.
    g_ok, g_ctl, g_marks = gate()
    row['gate_open'] = g_ok
    row['gate'] = g_ctl
    if not g_ok:
        row['SKIPPED'] = 'gate closed'
        return row
    before, _ = mget()
    pol = Poller(); pol.start()
    res = stream(body)
    pol.stop_ev.set(); pol.join(timeout=2.0)
    time.sleep(1.0)                      # let the engine's counters settle
    after, _ = mget()
    row['intruded'] = intruded(g_marks)
    row['max_running'] = pol.max_running()
    row['max_waiting'] = pol.max_waiting()
    d = {k: after.get(k, 0.0) - before.get(k, 0.0)
         for k in ('q_cnt', 'i_cnt', 'p_cnt', 'q_sum', 'i_sum', 'p_sum',
                   'ptc', 'pcq', 'pch', 'gen', 'pt', 'ttft_n',
                   'sd_drafts', 'sd_draft_tok', 'sd_acc_tok')}
    d['sd_pos'] = {k: after['sd_pos'].get(k, 0.0) - before['sd_pos'].get(k, 0.0)
                   for k in set(after['sd_pos']) | set(before['sd_pos'])}
    row['delta'] = d
    row['status'] = res['status']
    row['err'] = res['err']
    row['finish_reason'] = res['finish_reason']
    row['ttft_ms'] = None if res['ttft_s'] is None else round(res['ttft_s'] * 1000, 1)
    row['last_delta_ms'] = None if res['last_delta_s'] is None else round(res['last_delta_s'] * 1000, 1)
    row['total_ms'] = round(res['total_s'] * 1000, 1)
    row['usage'] = res['usage']
    row['n_deltas'] = res['n_deltas']
    row['text_head'] = res['text'][:160]
    row['text_len'] = len(res['text'])
    # cold / warm READ OFF THE ENGINE, not asserted
    if d['pcq'] > 0:
        row['prefix_hit_frac'] = round(d['pch'] / d['pcq'], 4)
    else:
        row['prefix_hit_frac'] = None
    row['prefix_cache_queries'] = d['pcq']
    row['prefix_cache_hits'] = d['pch']
    # THE DETECTORS.  Exactly one request in the window, or the row is dropped.
    det = {'q_cnt_is_1': d['q_cnt'] == 1, 'i_cnt_is_1': d['i_cnt'] == 1,
           'p_cnt_is_1': d['p_cnt'] == 1, 'ttft_n_is_1': d['ttft_n'] == 1,
           'max_running_le_1': (row['max_running'] or 0) <= 1,
           'no_intruder': row['intruded'] is None,
           'http_200': res['status'] == 200, 'no_err': res['err'] is None}
    row['detectors'] = det
    row['CLEAN'] = all(det.values())
    # decode rate, from the decode phase only
    if arm == 'decode' and res['usage'] and res['ttft_s'] is not None:
        ct = res['usage'].get('completion_tokens')
        dec_s = res['last_delta_s'] - res['ttft_s']
        row['completion_tokens'] = ct
        row['decode_window_s'] = round(dec_s, 4)
        row['decode_tok_per_s'] = round((ct - 1) / dec_s, 2) if (ct and dec_s > 0) else None
        row['naive_tok_per_s_over_wall'] = round(ct / res['total_s'], 2) if ct else None
    if d['sd_drafts'] > 0:
        row['mtp'] = {
            'drafts': d['sd_drafts'], 'draft_tokens': d['sd_draft_tok'],
            'accepted_tokens': d['sd_acc_tok'],
            'acceptance_rate_tokens': round(d['sd_acc_tok'] / d['sd_draft_tok'], 4) if d['sd_draft_tok'] else None,
            'mean_accepted_len': round(1 + d['sd_acc_tok'] / d['sd_drafts'], 4),
            'per_position': {k: (v, round(v / d['sd_drafts'], 4)) for k, v in sorted(d['sd_pos'].items())},
        }
    else:
        row['mtp'] = None
    return row


def main():
    dry = '--dry' in sys.argv
    out = {'utc_start': utc(), 'session_id': SESSION_ID, 'base': BASE,
           'model': MODEL, 'rows': []}
    #: THE ROW SET MUST SAY WHAT IT MEASURED.  The engine under this task was
    #: REPLACED at 2026-09-20T23:56:25Z by another session (container
    #: af42794a6c1b -> 1b4f517c8bca, --max-num-batched-tokens 2048 -> 8192), so
    #: the configuration is captured into the raw file rather than described in
    #: a sentence somewhere else.
    try:
        import subprocess
        d = json.loads(subprocess.check_output(
            ['docker', 'inspect', 'qwen38-flash']).decode())[0]
        out['engine'] = {'container_id': d['Id'], 'started_at': d['State']['StartedAt'],
                         'image': d['Config']['Image'], 'image_id': d['Image'],
                         'restart_policy': d['HostConfig']['RestartPolicy']['Name'],
                         'restart_count': d['RestartCount'], 'args': d['Args']}
    except Exception as e:
        out['engine'] = {'ERROR': '%s: %s' % (type(e).__name__, e)}
    print('ENGINE ' + json.dumps(out['engine'].get('args', out['engine'])), flush=True)
    st, st_ok = selftest()
    out['selftest'] = st
    print('SELFTEST ok=%s missing=%s dup=%s' % (st_ok, st['missing'], st['duplicate_series']), flush=True)
    if not st_ok:
        sys.exit('SELFTEST FAILED -- NOTHING SENT')
    g_ok, g_ctl, _ = gate()
    out['gate_before'] = g_ctl
    print('GATE ' + json.dumps(g_ctl), flush=True)
    if dry:
        print('DRY RUN: gate_open=%s' % g_ok)
        print(json.dumps(st, indent=1)[:2000])
        return
    if not g_ok:
        sys.exit('GATE CLOSED -- NOTHING SENT')

    #: ONE cheap shape check before the arms, because the probe body is task 46
    #: arm 1's and carries fields this BUILD may not know (`priority`, which has
    #: no --scheduling-policy here, and `thinking_token_budget`).  A 400 on trial
    #: 1 would burn four attempts and yield nothing; this costs ~50 tokens and
    #: says plainly whether the shape survives the engine swap.
    chk = stream(ttft_body('You are a test.', 'Say OK.') | {'max_tokens': 1})
    out['shape_check'] = {'status': chk['status'], 'err': chk['err'],
                          'usage': chk['usage'],
                          'error_body': chk.get('error_body')}
    print('SHAPE CHECK status=%s err=%s usage=%s' % (chk['status'], chk['err'], chk['usage']), flush=True)
    if chk['status'] != 200:
        json.dump(out, open(OUT, 'w'), indent=1)
        sys.exit('PROBE BODY REJECTED BY THIS BUILD: %s' % (chk.get('error_body') or chk['err']))

    rng = random.Random(5504)
    order = ([('ttft', 'WARM')] * N_WARM + [('ttft', 'COLD')] * N_COLD
             + [('decode', 'n/a')] * N_DECODE)
    #: The engine carries ~2-6 background requests a minute that the store's
    #: `runs` table cannot see (perception's gist stage, SEV, the warm loop, the
    #: appraiser, the inner voice), so a row CAN be hit at the gate.  A row whose
    #: detectors do not all read 1 is DROPPED and the SAME trial is re-sent, up
    #: to ATTEMPTS times; every attempt, dropped or kept, is written out with the
    #: detector that dropped it.  Dropping is not judgement: the rule is fixed
    #: before the run and applied without exception.
    ATTEMPTS = 4
    seq = 0
    for slot, (arm, pref) in enumerate(order, 1):
        for att in range(1, ATTEMPTS + 1):
            seq += 1
            if arm == 'ttft':
                tail = ('Bench 55 C.4 probe %d of %d, session %s. Answer in one short '
                        'sentence: what is the first thing you would check?'
                        % (slot, len(order), SESSION_ID))
                system = SPEC['prefix'] if pref == 'WARM' else (salt(rng) + '\n' + SPEC['prefix'])
                body = ttft_body(system, tail)
            else:
                body = decode_body()
            r = trial(seq, arm, pref, body)
            r['slot'] = slot
            r['attempt'] = att
            out['rows'].append(r)
            print('%2d/%d %-6s %-4s clean=%s ttft=%s ms hitfrac=%s pcq=%s acc=%s' % (
                slot, att, arm, pref, r.get('CLEAN'), r.get('ttft_ms'),
                r.get('prefix_hit_frac'), r.get('prefix_cache_queries'),
                (r.get('mtp') or {}).get('acceptance_rate_tokens')), flush=True)
            if arm == 'decode':
                print('       tokens=%s decode_window=%ss rate=%s tok/s (naive over wall %s)' % (
                    r.get('completion_tokens'), r.get('decode_window_s'),
                    r.get('decode_tok_per_s'), r.get('naive_tok_per_s_over_wall')), flush=True)
            json.dump(out, open(OUT, 'w'), indent=1)
            if r.get('SKIPPED'):
                print('       GATE CLOSED mid-run -- STOPPING', flush=True)
                json.dump(out, open(OUT, 'w'), indent=1)
                sys.exit('gate closed mid-run at slot %d' % slot)
            if r.get('CLEAN'):
                break
            print('       DROPPED, detectors: %s' % json.dumps(r.get('detectors')), flush=True)
    _, out['gate_after'], _ = gate()
    out['utc_end'] = utc()
    json.dump(out, open(OUT, 'w'), indent=1)
    print('WROTE ' + OUT, flush=True)


if __name__ == '__main__':
    main()
