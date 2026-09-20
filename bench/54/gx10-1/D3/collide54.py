#!/usr/bin/env python3
"""Task 54 Part D.3, gx10-1 -- THE COLLISION ARM WITH THE BEHAVIOUR ON.

THE QUESTION.  Results 53 F.3 priced a voice turn that arrives while a clip
describe is in flight: 1,767 ms median, 2,539.8 ms worst, against 511.5 ms of
clear air, every row over Ryan's one-second bound.  Task 54 shipped two levers
-- SEV holds a clip once he has begun to speak, and aborts a describe already
running.  This arm prices both, in F.3's shape, with the behaviour LIVE.

=====================================================================
THE PREDICTION, REGISTERED IN THIS SOURCE BEFORE THE RUN (see PREDICTION)
=====================================================================
  HOLD arm  -> CLEAR AIR.  The describe is never sent, so the probe meets an
               idle engine.  F.3's clear-air probe median was 511.5 ms (n=5).
  ABORT arm -> its WORST CASE lands at about THE FIRST CHUNK'S TIME.  That
               quantity is UNMEASURED and is what this arm prices.  What is
               known: the clip prefill is TWO CHUNKS, 1,600 + 696 tokens
               (bench/53/gx10-1/F3-chunk/), the whole vision encode rides in
               chunk 1, and the total pixel prefill measured 1,547.2 ms (53
               F.2).  An abort saves the SECOND chunk and the decode and NEVER
               a first chunk already executing (53 A.4 / 54 A.4: TCP
               disconnect -> with_cancellation -> AsyncLLM.abort ->
               finish_requests(FINISHED_ABORTED) at the STEP BOUNDARY).
  Compared against F.3's PIXEL arm -- worst 2,539.8 ms, median 1,767.0 ms --
  and against Ryan's ONE-SECOND bound.
  If the result contradicts the registration, the contradiction is reported.
  (On this task a prediction was once stated backwards and would have turned a
  confirming result into a refutation; hence the constant and the print.)

=====================================================================
WHAT THIS CHANGED FROM `bench/53/gx10-1/F3/collide.py`, WHICH IT REUSES
=====================================================================
KEPT VERBATIM: `mget` (exact-name metric matching), `parser_selftest`, the
quiet gate (`q`/`NEWEST`/`gate`/`intruded`, strftime only, non-zero controls),
`brain_turns`, `wait_idle`, `stream`, `probe_body` (task 49 Part D's probe
verbatim in shape: bench/46 prompt.json's 17,608-token stable prefix, a random
8-hex tag before a rotating tail, the nine real tool specs, PRIORITY 0,
thinking off, max_tokens 512, streaming with usage), the discarded prefix
warm-up, the `Poller` (identical in every arm so its scrape cost is a constant,
not a confound), the 0.30 s fixed lead, and the clear-air baseline.

CHANGED, each with its reason:
 1. THE ARMS.  `pixels` / `embeds` becomes `abort` / `hold`.  NO `video_embeds`
    request of any kind is built or sent here; the pixel front end only.
 2. THE LOAD IS SENT THROUGH SEV'S OWN CLIENT.  F.3 hand-built a streamed body;
    this arm calls `perception.sev.TierAClient.complete()` -- the production
    describe (PROMPT, priority 1, max_tokens 256, temperature 0.2, thinking
    off) through the object that carries Part B.3's cancel seam, because the
    thing being measured IS that seam.  Consequence, stated rather than
    discovered: `complete()` is NOT streamed, so the describe's own first-token
    offset does not exist on these rows and F.3's witness (a) -- probe send
    before the load's first token -- cannot be taken.  Witness (b), the
    poller's first `num_requests_running >= 1` sample, is kept.
 3. THE HOLD AND THE ABORT ARE SEV'S OWN CODE.  `BenchSev` BINDS
    `SevStage._onset_read`, `SevStage._hold`, `SevStage._aborted` and
    `SevStage._watch` -- the live methods, not copies -- over a real
    `SevCounters`, a real `perception.speech_onset.OnsetReader` on the LIVE
    state file, and a real `TierAClient`.  The send block replicates
    `sev.py:2470-2525` (the worker's pre-send read, `on_sent`, the
    `DescribeAborted` branch, the `aborts_unattributed` branch, `calls_failed`)
    because that block lives inside `_call`, which needs a camera.  Rows go to
    a list, NOT to the store socket: a bench must not write `sev_held` rows
    into the robot's ledger.
 4. THE BENCH IS THE GATEWAY'S WRITER.  `brain.speech_onset.OnsetWriter` --
    the live class, temp file plus `os.replace`, the real schema -- is pointed
    at the LIVE `/run/user/1000/hexapod/speech-onset.json`, because the gateway
    only writes on real speech and this arm must not speak to the robot.  The
    busy state is CLEARED at the end of every trial through the production
    path (`note_run_state` PENDING-bind then FINAL), so a trial cannot leave
    the robot's own describes held.  Its ceiling is 8 s, not the live 30 s:
    if this process dies mid-trial the state must not sit busy for half a
    minute, and 8 s is far longer than any abort this arm takes (~50 ms).
 5. THE CLIPS ARE COLD ON TIER A, AND MARKED SPENT BEFORE THE SEND.  A warm
    clip's prefill is served from the multimodal cache, its first chunk is
    cheap, and the abort arm would then price a chunk that is not the one Ryan
    waits behind.  `bench/53/clip-ledger.md`'s twelve at offsets 4..92 (4 mod
    8) are the one residue class no arm has touched on either engine; the six
    of set A are used here, and `mark_spent()` rewrites the ledger row BEFORE
    the POST leaves.  The HOLD arm re-uses the clip the paired abort trial has
    already spent: nothing is sent there, so no cold clip can be lost to a
    defect in the hold path.
 6. THE KEEP RULE.  F.3 required `_count` deltas of exactly 2 because two
    requests finished in its window.  Here the aborted describe finishes
    NOTHING: `bench/54/gx10-1/D-abort/counters.txt` measured a real abort on
    this container and found request_{queue,inference,prefill,decode}_time
    `_count`, `request_success_total` and `request_prompt_tokens_sum` all
    unmoved, while `prompt_tokens_total` (iteration-level) and
    `mm_cache_queries_total` both moved.  So a clean row here has q/i/p
    `_count` deltas of exactly 1 -- the probe -- and anything more is somebody
    else's request finishing inside the window.
 7. THE COLD CHECK IS THE FULL ONE.  On an abort (pixels) row
    `mm_cache_queries` must be 1 (positive control: 0 means no video reached
    multimodal preprocessing at all) and `mm_cache_hits` 0, AND `ptc_excess`
    -- the `prompt_tokens_cached_total` delta minus the PROBE's own usage
    cached_tokens -- must be 0, which is the part that says the describe's own
    prefix cached nothing.  `mm_cache_hits == 0` alone is not a cold test.
    On a HOLD row `mm_cache_queries` must be 0: that is the witness that the
    describe really never went out.
 8. THE FREE GAP COUNTER, `time_to_first_token_seconds_count` minus
    `request_queue_time_seconds_count`, is read before and after every trial
    and every arm.  It is a LOWER BOUND on aborts: it counts only aborts that
    landed AFTER a first token, and every abort this arm intends lands BEFORE
    one.  A gap that does not move is the expected reading and is the point.

AMENDED 2026-09-20T21:52Z, BETWEEN THE FIRST TWELVE TRIALS AND THE RE-RUNS,
and recorded here because the committed file is the one that runs.  Three of
the first six abort trials tripped a detector: row 4 on `_count` deltas of 2
with a `ptc_excess` of 15,200 and `max_running` 2 (a real second request), and
rows 2 and 10 on `mm_cache_queries` 2 -- which turned out to be the LIVE SEV's
own describe, admitted in the gap between this bench clearing the busy state
and its own POST, and then aborted by the live watcher when this bench wrote
the onset (the robot's ledger carries those `sev_aborted` rows).  The gap was
this file's: `counters_before`, `mget()` and `brain_turns()` all ran AFTER the
clear.  They now run BEFORE it, so the clear and the POST are milliseconds
apart and the exposure is the 0.30 s lead rather than half a second more.
Nothing else changed; the first twelve rows are kept as they were measured and
every dropped row is reported with the detector that dropped it.

=====================================================================
THE TWO ARMS, n=6 EACH, ON ONE CLOCK
=====================================================================
  ABORT   t=0.000  the describe POSTs (SEV's client, cold clip, pixels)
          t=0.300  the bench WRITES THE ONSET into the live state file, and
                   the probe is sent at the same instant
          t~0.35   SEV's watcher (50 ms period) reads busy and shuts the
                   describe's socket down; `sev_aborted` row with its regime
          then     the probe's delay is measured exactly as F.3 measured it
  HOLD    t=-0.300 the bench writes the onset
          t=0.000  the instant the describe WOULD have been POSTed: SEV's
                   pre-send read sees busy, writes `sev_held`, sends nothing
          t=0.300  the probe is sent -- the SAME position in the trial as the
                   abort arm's probe, which is why the two delays compare
  Both    the busy state is cleared, the counters settle, the row is written.

PRELUDE, AND IT IS A PERTURBATION THIS FILE OWNS: the live SEV is describing
~9.4 times a minute (tick_summary, 21:33Z), so before each trial the bench sets
the busy state, waits for the engine to read idle, and clears it milliseconds
before the trial starts.  That holds the robot's own clips out of the window
(Ryan's rule: event loss is acceptable) and is recorded per trial; the live
SEV's own held/dropped counters are read from `tick_summary` before and after
the run so the cost is a number and not a claim.

REFUSALS HONOURED HERE: pixels only, no `video_embeds` of any kind; nothing
started, stopped, restarted, recreated or reconfigured; no docker; no Pi; the
robot's live session is never spoken to; the quiet gate is read in the same
call as the first send; `strftime` never `datetime('now')`.
"""
import atexit, hashlib, importlib.util, json, os, random, sqlite3, sys
import threading, time
import urllib.request
from datetime import datetime, timezone

BASE = 'http://127.0.0.1:18300'
MODEL = 'qwen3.8-flash-next'
DB = os.path.expanduser('~/.local/share/hexapod/hexapod.db')
REPO = '/home/ryan/Repos/Hexapod'
OUT = REPO + '/bench/54/gx10-1/D3/D3-raw.json'  # rebound below for --rerun
LEDGER = REPO + '/bench/53/clip-ledger.md'
CLIPDIR = '/var/tmp/t53-clips/'
P46 = REPO + '/bench/46/gx10-1/'
BRAIN_LOG = os.path.expanduser('~/.local/state/hexapod/log/brain.log')
LEAD_S = 0.30
#: `--rerun=52,60,68`: the reserve clips, one abort and one hold each, for
#: trials the detectors dropped. IT REBINDS `OUT` HERE, before anything is
#: written, and not beside the trial order where it first stood: the baseline
#: block runs before the order is built, so the first placement dumped a
#: re-run's preamble over the previous run's `D3-raw.json` at 21:55Z and cost
#: that run's twelve rows (the headline numbers survived in `D3-run.log`).
RERUN = [a for a in sys.argv if a.startswith('--rerun=')]
N_ARM = 6
N_BASE = 3
BENCH_CEILING_S = 8.0
SESSION_ID = 'bench-54-d3'
if RERUN:
    OUT = OUT.replace('D3-raw', 'D3-rerun-%s' % RERUN[0].split('=', 1)[1].replace(',', '_'))

# ---- THE REGISTERED PREDICTION -------------------------------------------
PREDICTION = {
    'registered_before_the_run': True,
    'hold_arm': 'CLEAR AIR: the describe is never sent, the probe meets an idle '
                'engine. F.3 clear-air probe median 511.5 ms (n=5).',
    'abort_arm_worst': "ABOUT THE FIRST CHUNK'S TIME. That quantity is UNMEASURED "
                       'and is what this arm prices. Known: the clip prefill is two '
                       'chunks, 1600+696 tokens; the whole vision encode rides in '
                       'chunk 1; total pixel prefill measured 1,547.2 ms. An abort '
                       'saves the second chunk and the decode and NEVER a first '
                       'chunk already executing.',
    'compared_against': {'F3_pixel_worst_ms': 2539.8, 'F3_pixel_median_ms': 1767.0,
                         'F3_clear_air_median_ms': 511.5, 'ryan_bound_ms': 1000.0},
    'refutation_rule': 'If the result contradicts this, the contradiction is '
                       'reported. No different prediction is discovered afterwards.',
}

sys.path.insert(0, REPO + '/perception/src')
sys.path.insert(0, REPO + '/brain/src')
from perception.sev import (ADMISSION_S, HOLD_AT_SEND, ONSET_WATCH_S,  # noqa: E402
                            Clip, DescribeAborted, MotionScore, SevCounters,
                            SevStage, TierAClient, clip_messages)
from perception.speech_onset import OnsetReader  # noqa: E402
from perception.speech_onset import default_state_path as read_path  # noqa: E402
from brain.speech_onset import END_FINAL, OnsetWriter  # noqa: E402
from brain.speech_onset import default_state_path as write_path  # noqa: E402

# `brain.turn.states` cannot be imported through its package (brain.turn pulls
# fastapi, which this interpreter does not have and must not install); the
# module itself is enum-only, so it is loaded by path. The REAL RunState is
# used so the clear path this bench drives is the production one.
_spec = importlib.util.spec_from_file_location(
    'bench_states', REPO + '/brain/src/brain/turn/states.py')
_states = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_states)
RunState = _states.RunState

SPEC = json.load(open(P46 + 'prompt.json'))
TOOLS = SPEC['tools']
assert len(TOOLS) == 9, len(TOOLS)

SUMS = {'q': 'vllm:request_queue_time_seconds',
        'i': 'vllm:request_inference_time_seconds',
        'p': 'vllm:request_prefill_time_seconds'}
CNTS = {'mmh': 'vllm:mm_cache_hits_total', 'mmq': 'vllm:mm_cache_queries_total',
        'ptc': 'vllm:prompt_tokens_cached_total'}
GAUGE = {'run': 'vllm:num_requests_running', 'wait': 'vllm:num_requests_waiting'}
TTFTN = 'vllm:time_to_first_token_seconds_count'


def utc():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'


def mget():
    """Exact-name matching (F.3's, verbatim: a prefix match also takes the
    `_created` series and reads 0.0 on every row for a night)."""
    t = urllib.request.urlopen(BASE + '/metrics', timeout=10).read().decode()
    o, seen = {}, {}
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
                o[k] = o.get(k, 0.0) + float(val)
        for k, m in GAUGE.items():
            if nm == m:
                o[k] = float(val)
        if nm == TTFTN:
            o['ttft_n'] = float(val); seen['ttft_n'] = seen.get('ttft_n', 0) + 1
    return o, seen


def parser_selftest():
    """A check is seen to fail before it is trusted."""
    o, seen = mget()
    need = ['q_sum', 'q_cnt', 'i_sum', 'i_cnt', 'p_sum', 'p_cnt',
            'mmh', 'mmq', 'ptc', 'run', 'wait', 'ttft_n']
    missing = [k for k in need if k not in o]
    dup = {k: v for k, v in seen.items() if v != 1}
    txt = urllib.request.urlopen(BASE + '/metrics', timeout=10).read().decode()
    created = [l for l in txt.splitlines()
               if l.startswith('vllm:request_prefill_time_seconds_created')]
    bad = bool(created) and any(abs(o['p_sum'] - float(c.rpartition(' ')[2])) < 1e-9
                                for c in created)
    return ({'values': o, 'series_matched_once': seen, 'missing': missing,
             'duplicate_series': dup, 'created_series_present': len(created),
             'p_sum_equals_a_created_value_BAD': bad},
            (not missing and not dup and not bad))


# ---------------- the quiet gate, F.3's, verbatim, strftime only ------------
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
             'max_turn_id': q("select coalesce(max(id),0) from turns")[0][0],
             'max_ledger_id': q("select coalesce(max(id),0) from ledger")[0][0]}
    ctl = {'now_iso': now, 'cut900_iso': cut900,
           'CONTROL_A_newest_FINAL_family_6h': len(c1),
           'CONTROL_B_raw_PENDING_STREAMING_24h': c2,
           'CONTROL_C_runs_rows_24h': c3,
           'GATE_live_PENDING_STREAMING_900s': live,
           'runs_rows_in_last_900s': len(recent)}
    return (not live and not recent), ctl, marks


def intruded(marks):
    t = q("select ts,session_id from turns where id > ?", (marks['max_turn_id'],))
    r = q("select ts,run_id,state from runs where id > ?", (marks['max_run_id'],))
    if t:
        return 'turn appeared: %r' % (t[0],)
    if r:
        return 'runs row appeared: %r' % (r[0],)
    return None


def live_sev_rows(marks):
    """`sev_held` / `sev_aborted` / `sev_event` rows the LIVE perception wrote
    since the mark. The live SEV is a second, independent witness that the busy
    state this bench published was read by the robot's own stage."""
    rows = q("select ts,json from ledger where id > ? and (json like '%sev_held%' "
             "or json like '%sev_aborted%' or json like '%sev_event%')",
             (marks['max_ledger_id'],))
    out = []
    for ts, blob in rows:
        try:
            o = json.loads(blob)
        except Exception:
            continue
        out.append({'ts': ts, 'event': o.get('event'), 'where': o.get('where'),
                    'regime': o.get('regime'),
                    'onset': (o.get('onset') or {}).get('busy')})
    return out


def live_sev_counters():
    """The live SEV's counters off the newest `tick_summary` row, with the
    query, so `aborts_unattributed` / `aborts_missed` / `calls_failed` on the
    ROBOT's stage are read before and after as well as on this bench's."""
    r = q("select ts,json from ledger where json like '%tick_summary%' "
          "order by id desc limit 1")
    if not r:
        return {'ts': None, 'sev': None}
    o = json.loads(r[0][1])
    return {'ts': r[0][0], 'sev': (o.get('stage_counters') or {}).get('sev')}


def brain_turns():
    size = os.path.getsize(BRAIN_LOG)
    with open(BRAIN_LOG, 'rb') as f:
        f.seek(max(0, size - (1 << 20)))
        blob = f.read().decode('utf-8', 'replace')
    return sum(1 for l in blob.split('\n') if 'yield: ambient jobs held (first token' in l)


def wait_idle(limit=120.0):
    t0 = time.monotonic()
    while time.monotonic() - t0 < limit:
        m, _ = mget()
        if m.get('run', 1) == 0 and m.get('wait', 1) == 0:
            return True, m
        time.sleep(0.25)
    m, _ = mget()
    return False, m


# ---------------- one streamed call (F.3's `stream`, verbatim) --------------
def stream(body, t_ref, timeout=300.0):
    d = json.dumps(body).encode()
    r = urllib.request.Request(BASE + '/v1/chat/completions', data=d,
                               headers={'Content-Type': 'application/json'})
    t_send = time.monotonic()
    out = {'send_off': t_send - t_ref, 'req_bytes': len(d), 'ttft_s': None,
           'usage': None, 'text': '', 'err': None, 'status': None,
           'first_off': None, 'done_off': None}
    try:
        resp = urllib.request.urlopen(r, timeout=timeout)
        out['status'] = resp.status
        out['headers_s'] = time.monotonic() - t_send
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
                dd = ch.get('delta') or {}
                if dd.get('content') or dd.get('reasoning_content') or dd.get('tool_calls'):
                    if out['ttft_s'] is None:
                        out['ttft_s'] = off
                        out['first_off'] = out['send_off'] + off
                    out['text'] += dd.get('content') or ''
        out['usage'] = last
        resp.close()
    except urllib.error.HTTPError as e:
        out['status'] = e.code
        out['err'] = 'HTTP %s' % e.code
        out['error_body'] = e.read().decode('utf-8', 'replace')[:1500]
    except Exception as e:
        out['err'] = '%s: %s' % (type(e).__name__, e)
    out['done_off'] = (t_send - t_ref) + (time.monotonic() - t_send)
    return out


def probe_body(tail):
    """Task 49 Part D's probe, verbatim in shape. PRIORITY 0."""
    return {'model': MODEL,
            'messages': [{'role': 'system', 'content': SPEC['prefix']},
                         {'role': 'user', 'content': tail}],
            'priority': 0, 'chat_template_kwargs': {'enable_thinking': False},
            'max_tokens': 512, 'thinking_token_budget': 21, 'tools': TOOLS,
            'stream': True,
            'stream_options': {'include_usage': True, 'continuous_usage_stats': True}}


class Poller(threading.Thread):
    """F.3's, verbatim. Identical in both arms and in the baseline."""
    def __init__(self, t_ref):
        super().__init__(daemon=True)
        self.t_ref = t_ref
        self.samples = []
        self.stop = threading.Event()
        self.first_run_off = None

    def run(self):
        while not self.stop.is_set():
            try:
                m, _ = mget()
                off = time.monotonic() - self.t_ref
                self.samples.append((round(off, 4), m.get('run'), m.get('wait')))
                if m.get('run', 0) >= 1 and self.first_run_off is None:
                    self.first_run_off = off
            except Exception:
                pass
            self.stop.wait(0.01)

    def max_running(self):
        return max((s[1] for s in self.samples if s[1] is not None), default=None)


# =====================================================================
# THE CLIP LEDGER: marked at SEND TIME, never afterwards
# =====================================================================
def ledger_state(sha):
    """(tier_a, tier_b) as the ledger reads them right now, for this digest."""
    for line in open(LEDGER, encoding='utf-8'):
        if sha in line and line.startswith('|'):
            f = line.split('|')
            return f[7].strip(), f[8].strip()
    return None, None


def mark_spent(sha, note, *, dry=False):
    """Rewrite this clip's Tier A column to SPENT, then return. CALLED BEFORE
    THE SEND. The rule is the ledger's own: "A row is marked spent when a
    request is sent, by whoever sends it -- not afterwards from memory. Mark
    the row, then send." It refuses if the row does not read UNSPENT, because
    then the clip is not cold and the arm would price the wrong chunk."""
    text = open(LEDGER, encoding='utf-8').read()
    hit = [l for l in text.split('\n') if sha in l and l.startswith('|')]
    if len(hit) != 1:
        raise RuntimeError('ledger: %d rows for %s' % (len(hit), sha[:12]))
    f = hit[0].split('|')
    if f[7].strip() != 'UNSPENT':
        raise RuntimeError('ledger: %s is not UNSPENT on Tier A (%r) -- NOT COLD'
                           % (sha[:12], f[7].strip()))
    f[7] = ' **SPENT** '
    f[9] = ' ' + (f[9].strip() + ' ' if f[9].strip() else '') + note + ' '
    if dry:
        return '|'.join(f)
    text = text.replace(hit[0], '|'.join(f), 1)
    tmp = LEDGER + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as h:
        h.write(text)
        h.flush()
        os.fsync(h.fileno())
    os.replace(tmp, LEDGER)
    return '|'.join(f)


def append_note(sha, note):
    """Append a note to a row that ALREADY reads SPENT on Tier A. Used only by
    `--preflight`, which deliberately re-sends a clip the record shows spent so
    that the mechanism is exercised without burning a cold one. It refuses a
    row that reads UNSPENT, because that row needs `mark_spent`, not a note."""
    text = open(LEDGER, encoding='utf-8').read()
    hit = [l for l in text.split('\n') if sha in l and l.startswith('|')]
    if len(hit) != 1:
        raise RuntimeError('ledger: %d rows for %s' % (len(hit), sha[:12]))
    f = hit[0].split('|')
    if f[7].strip() != '**SPENT**':
        raise RuntimeError('ledger: %s does not read SPENT on Tier A (%r)'
                           % (sha[:12], f[7].strip()))
    f[9] = ' ' + f[9].strip() + '; ' + note + ' '
    text = text.replace(hit[0], '|'.join(f), 1)
    tmp = LEDGER + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as h:
        h.write(text)
        h.flush()
        os.fsync(h.fileno())
    os.replace(tmp, LEDGER)
    return '|'.join(f)


# =====================================================================
# SEV'S OWN HOLD AND ABORT, BOUND (not copied) OVER A BENCH BODY
# =====================================================================
class BenchSev:
    """`SevStage`'s four live methods over a bench's counters and rows.

    Binding rather than copying is the point: `_watch` is the watcher that
    aborts, `_hold` and `_aborted` are the row builders whose `regime`,
    `elapsed_since_send_ms` and onset block Part D.3 must report, and
    `_onset_read` is the counted read. If any of them changes in `sev.py`,
    this bench changes with it.

    `_queue_row` goes to a LIST. The real one hands rows to the store socket;
    a bench must not write `sev_held` rows into the robot's ledger.
    """
    _onset_read = SevStage._onset_read
    _hold = SevStage._hold
    _aborted = SevStage._aborted
    _watch = SevStage._watch

    def __init__(self):
        self.counters = SevCounters()
        self.onset = OnsetReader(read_path())
        self._onset_lock = threading.Lock()
        self.onset_watch_s = ONSET_WATCH_S
        self.client = TierAClient(url=BASE, key='', model=MODEL)
        self._flight = None
        self._flight_lock = threading.Lock()
        self._watch_wake = threading.Event()
        self._stopping = False
        self.last_drop = None
        self.rows = []
        self._thread = threading.Thread(target=self._watch, daemon=True,
                                        name='bench-sev-onset-watch')

    def start(self):
        self._thread.start()

    def stop(self):
        self._stopping = True
        self._watch_wake.set()
        self._thread.join(timeout=3)

    def _wall(self):
        return time.time()

    def _queue_row(self, row):
        self.rows.append(row)

    def send(self, clip, job, score, trial):
        """`sev.py:2470-2525`, the worker's send block, replicated because it
        lives inside `_call` and `_call` needs a camera. Every branch is the
        original's: the pre-send read and its hold, `on_sent` for send
        completion, `DescribeAborted` as its own row and its own counter, and
        the `aborts_unattributed` / `calls_failed` branch for an abort that
        raised something else."""
        c = self.counters
        messages = clip_messages(clip.mp4)
        state = self._onset_read()
        trial['pre_send_read'] = state.as_row()
        if state.busy:
            c.held_send += 1
            self._hold(HOLD_AT_SEND, state, fire_at=job['fire_at'],
                       trigger=job['trigger'], at=self._wall(), score=score,
                       clip=clip, frames=len(clip.frames))
            trial['held'] = True
            trial['hold_mono'] = time.monotonic()
            return
        if trial['expect'] == 'hold':
            # The hold arm read NOT BUSY where the whole arm says it must read
            # busy. That is a defect to report, not a send to make: sending
            # here would spend a clip the abort arm has already spent and put
            # a warm prefill on a row. Refused, recorded, nothing sent.
            trial['HOLD_PATH_DEFECT_not_busy'] = state.as_row()
            return
        # THE SEND. The ledger row is marked here, in the same motion, before
        # the bytes leave: the clip is cold exactly once.
        try:
            trial['ledger_row_after_mark'] = (
                mark_spent(clip.sha, trial['ledger_note']) if trial.get('spend', True)
                else append_note(clip.sha, trial['ledger_note']))
            trial['ledger_marked_utc'] = utc()
        except Exception as exc:  # noqa: BLE001 -- a refusal, never a failed call
            trial['ledger_refusal'] = '%s: %s' % (type(exc).__name__, exc)
            return
        started = self._wall()
        t0 = time.perf_counter()
        sent = []
        flight = {'t0': t0, 'onset': None}
        with self._flight_lock:
            self._flight = flight
        self._watch_wake.set()
        trial['post_mono'] = time.monotonic()
        trial['post_off_s'] = round(trial['post_mono'] - trial['t_ref'], 4)
        try:
            text, usage = self.client.complete(
                messages, on_sent=lambda: sent.append(time.perf_counter()))
            trial['describe_ok'] = True
            trial['describe_usage'] = usage
            trial['describe_text_head'] = (text or '')[:110]
        except DescribeAborted as exc:
            with self._flight_lock:
                self._flight = None
            onset = flight['onset'] or self._onset_read()
            self._aborted(onset, job, clip, score, started=t0, posted=started,
                          sent_at=(sent[0] if sent else None),
                          error='%s: %s' % (type(exc).__name__, exc))
            trial['aborted'] = True
        except Exception as exc:  # noqa: BLE001
            if flight['onset'] is not None:
                c.aborts_unattributed += 1
            c.calls_failed += 1
            trial['call_failed'] = '%s: %s' % (type(exc).__name__, exc)
        finally:
            with self._flight_lock:
                self._flight = None
            if sent:
                trial['send_complete_off_s'] = round(
                    trial['post_off_s'] + (sent[0] - t0), 4)
            trial['call_ms'] = round((time.perf_counter() - t0) * 1000.0, 1)

    def counter_block(self):
        c = self.counters
        return {'held_send': c.held_send, 'held_assemble': c.held_assemble,
                'aborted': c.aborted, 'aborts_missed': c.aborts_missed,
                'aborts_unattributed': c.aborts_unattributed,
                'calls_failed': c.calls_failed, 'clips_dropped': c.clips_dropped,
                'onset_reads': c.onset_reads, 'onset_busy': c.onset_busy,
                'onset_errors': c.onset_errors,
                'onset_watch_reads': c.onset_watch_reads,
                'client_aborts': self.client.aborts,
                'client_aborts_missed': self.client.aborts_missed,
                'by_drop': dict(c.by_drop)}


# =====================================================================
# the clips
# =====================================================================
CLIPS = json.load(open(CLIPDIR + 'clips.json'))['clips']
BY_OFF = {int(c['offset_s']): c for c in CLIPS}
SET_A = [4, 12, 20, 28, 36, 44]          # the abort arm spends these
RESERVE = [52, 60, 68, 76, 84, 92]       # spares for a dropped trial only


def load_clip_file(path, sha_expected, offset_s, first_frame_t, span_s):
    raw = open(path, 'rb').read()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != sha_expected:
        raise SystemExit('clip %s: sha mismatch' % path)
    clip = Clip(frames=[(first_frame_t + i / 2.0, b'') for i in range(8)],
                fps=2.0, onset=first_frame_t, end=first_frame_t + span_s,
                mp4=raw, width=960, height=540, mux_ms=0.0)
    clip.sha = sha
    clip.offset_s = offset_s
    clip.file = os.path.basename(path)
    return clip


def load_clip(off):
    meta = BY_OFF[off]
    raw = open(CLIPDIR + meta['file'], 'rb').read()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != meta['sha256']:
        raise SystemExit('clip %s: sha mismatch' % meta['file'])
    clip = Clip(frames=[(meta['first_frame_t'] + i / 2.0, b'') for i in range(8)],
                fps=2.0, onset=meta['first_frame_t'],
                end=meta['first_frame_t'] + meta['window_span_s'],
                mp4=raw, width=960, height=540, mux_ms=0.0)
    clip.sha = sha
    clip.offset_s = off
    clip.file = meta['file']
    return clip


# =====================================================================
# the onset writer -- the live class, on the live file
# =====================================================================
WRITER = OnsetWriter(write_path(), enabled=True, ceiling_s=BENCH_CEILING_S,
                     end_point=END_FINAL, pid=os.getpid())


def read_state_file():
    try:
        return json.load(open(write_path(), encoding='utf-8'))
    except Exception as exc:  # noqa: BLE001
        return {'read_error': '%s: %s' % (type(exc).__name__, exc)}


def set_busy(session=SESSION_ID):
    """The onset, the way the gateway writes it: `note_onset` -> temp file ->
    `os.replace`, the real schema, both wall stamps taken at the moment."""
    now = time.time()
    WRITER.note_onset(first_voiced_wall=now, open_wall=now, session_id=session)
    return now


def clear_busy(run_id):
    """The production clear path: bind a voice run's PENDING row to the onset,
    then its terminal clears the state. Never a hand-written file."""
    WRITER.note_run_state(run_id=run_id, session_id=SESSION_ID, trigger='voice',
                          state=RunState.PENDING)
    WRITER.note_run_state(run_id=run_id, session_id=SESSION_ID, trigger='voice',
                          state=RunState.FINAL)
    st = read_state_file()
    return st


def _safety_clear():
    """A trial must never leave the robot's own describes held. Belt (this),
    braces (the 8 s ceiling in the object, enforced on the read side)."""
    try:
        st = read_state_file()
        if st.get('busy') and st.get('pid') == WRITER.pid:
            clear_busy('bench-54-d3-atexit')
            print('SAFETY: busy state cleared at exit', flush=True)
    except Exception as exc:  # noqa: BLE001
        print('SAFETY CLEAR FAILED: %s' % exc, flush=True)


atexit.register(_safety_clear)


# =====================================================================
# the run
# =====================================================================
rng = random.Random(5403)
TAILS = SPEC['tails']
tail_i = 0


def next_tail():
    global tail_i
    t = '%08x\n' % rng.getrandbits(32) + TAILS[tail_i % len(TAILS)]
    tail_i += 1
    return t


out = {'task': '54 Part D.3 gx10-1: the collision arm with the behaviour ON -- '
                'the abort arm and the hold arm, F.3 shape, bench standing in '
                'for the gateway writer',
       'PREDICTION': PREDICTION,
       'started': utc(), 'endpoint': BASE + '/v1/chat/completions', 'model': MODEL,
       'lead_s': LEAD_S, 'bench_ceiling_s': BENCH_CEILING_S,
       'onset_state_path': write_path(), 'onset_watch_s': ONSET_WATCH_S,
       'admission_s': ADMISSION_S,
       'definitions': {
           'probe_delay_ms': 'probe POST -> first content/tool delta of its stream '
                             "(the voice turn's first token; Ryan's bound is on this)",
           'abort_arm': 'describe POSTed at t=0; onset written and probe sent at '
                        't=+0.30 s; SEV watcher aborts',
           'hold_arm': 'onset written at t=-0.30 s; the describe would have been '
                       'POSTed at t=0 and SEV holds it; probe at t=+0.30 s, the '
                       "same position in the trial as the abort arm's probe",
           'ptc_excess': "prompt_tokens_cached delta MINUS the probe's own usage "
                         'cached_tokens; must be 0',
           'free_gap': 'time_to_first_token_seconds_count minus '
                       'request_queue_time_seconds_count: a LOWER BOUND on aborts, '
                       'blind to any abort landing before a first token'},
       'clips_dir': CLIPDIR, 'rows': [], 'baseline': []}

st, st_ok = parser_selftest()
out['parser_selftest'] = st
print('=' * 72)
print('REGISTERED PREDICTION (written into this source before the run):')
for k, v in PREDICTION.items():
    print('  %-24s %s' % (k, v))
print('=' * 72)
print('PARSER SELFTEST', 'OK' if st_ok else 'FAILED',
      json.dumps({k: v for k, v in st.items() if k != 'values'}), flush=True)
if not st_ok:
    json.dump(out, open(OUT, 'w'), indent=1)
    sys.exit('parser selftest failed')

ok, ctl, marks = gate()
out['gate_before'] = ctl
out['live_sev_counters_before'] = live_sev_counters()
print('GATE', json.dumps(ctl), flush=True)
print('LIVE SEV BEFORE', json.dumps(out['live_sev_counters_before']), flush=True)
print('STATE FILE NOW', json.dumps(read_state_file()), flush=True)

if '--dry-run' in sys.argv:
    print('DRY RUN: gate_open=%s parser_ok=%s lead=%.3f s' % (ok, st_ok, LEAD_S))
    pb = json.dumps(probe_body('%08x\n' % rng.getrandbits(32) + TAILS[0])).encode()
    print('  probe body %d B  priority 0  tools %d  max_tokens 512' % (len(pb), len(TOOLS)))
    print('  onset state path (write) %s' % write_path())
    print('  onset state path (read)  %s' % read_path())
    print('  writer pid %d  ceiling %.1f s  end_point %s'
          % (WRITER.pid, WRITER.ceiling_s, WRITER.end_point))
    _dry = [a for a in sys.argv if a.startswith('--rerun=')]
    _offs = ([int(x) for x in _dry[0].split('=', 1)[1].split(',')] if _dry else SET_A)
    for off in _offs:
        c = load_clip(off)
        body = clip_messages(c.mp4)
        n = len(json.dumps({'model': MODEL, 'messages': body}).encode())
        ta, tb = ledger_state(c.sha)
        print('  off%03d %-14s %7d B mp4 -> %9d B body   ledger TierA=%s TierB=%s'
              % (off, c.file, len(c.mp4), n, ta, tb))
        try:
            print('        would mark: %s' % mark_spent(
                c.sha, '**54 D.3 abort arm, <utc> sent / ABORTED**', dry=True)[:150])
        except RuntimeError as exc:
            print('        WOULD REFUSE: %s' % exc)
    print('  ABORT arm spends %s; HOLD arm re-uses the same clip (never sent)'
          % _offs)
    print('  spares if a trial is dropped: %s' % RESERVE)
    print('  baseline probes (no clip, no onset): n=%d' % N_BASE)
    print('  NOTHING WAS SENT, NOTHING WRITTEN, LEDGER UNTOUCHED.')
    sys.exit(0)

if not ok:
    out['sent'] = False
    json.dump(out, open(OUT, 'w'), indent=1)
    sys.exit('GATE CLOSED -- NOTHING SENT')

sev = BenchSev()
sev.start()
out['sev_counters_before'] = sev.counter_block()

# --- the probe's stable prefix, warmed once and DISCARDED (F.3's) -----------
w = stream(probe_body(SPEC['warm_tail']), time.monotonic())
wu = w['usage'] or {}
out['probe_prefix_warmup_DISCARDED'] = {
    'ttft_ms': None if w['ttft_s'] is None else round(w['ttft_s'] * 1000, 1),
    'prompt_tokens': wu.get('prompt_tokens'),
    'cached_tokens': (wu.get('prompt_tokens_details') or {}).get('cached_tokens'),
    'err': w['err']}
print('# probe-prefix warm-up (DISCARDED):',
      json.dumps(out['probe_prefix_warmup_DISCARDED']), flush=True)
time.sleep(1.5)

# --- clear-air baseline: this box's own 511.5 ms, today ---------------------
N_BASE_RUN = 0 if '--preflight' in sys.argv else N_BASE
print('=== BASELINE: the probe alone, clear air, n=%d ===' % N_BASE_RUN, flush=True)
for i in range(N_BASE_RUN):
    g_ok, g_ctl, g_marks = gate()
    idle, m_idle = wait_idle()
    m0, _ = mget()
    t_ref = time.monotonic()
    pol = Poller(t_ref); pol.start()
    p = stream(probe_body(next_tail()), t_ref)
    pol.stop.set(); pol.join(timeout=2)
    m1, waited = None, 0.0
    t0 = time.monotonic()
    while time.monotonic() - t0 < 30.0:
        mm, _ = mget()
        if all(mm.get(k, 0) - m0.get(k, 0) >= 1 for k in ('q_cnt', 'i_cnt', 'p_cnt')):
            m1 = mm; waited = time.monotonic() - t0; break
        time.sleep(0.02)
    if m1 is None:
        m1, _ = mget(); waited = time.monotonic() - t0
    u = p['usage'] or {}
    det = u.get('prompt_tokens_details') or {}
    row = {'i': i, 'utc': utc(), 'gate_open': g_ok,
           'probe_delay_ms': None if p['ttft_s'] is None else round(p['ttft_s'] * 1000, 1),
           'prompt_tokens': u.get('prompt_tokens'),
           'cached_tokens': det.get('cached_tokens'),
           'completion_tokens': u.get('completion_tokens'),
           'count_deltas': {k: m1.get(k, 0) - m0.get(k, 0)
                            for k in ('q_cnt', 'i_cnt', 'p_cnt')},
           'ttft_n_delta': m1.get('ttft_n', 0) - m0.get('ttft_n', 0),
           'ptc_counter_delta': int(m1.get('ptc', 0) - m0.get('ptc', 0)),
           'ptc_excess': (None if det.get('cached_tokens') is None else
                          int(m1.get('ptc', 0) - m0.get('ptc', 0)) - det['cached_tokens']),
           'mm_cache_queries': int(m1.get('mmq', 0) - m0.get('mmq', 0)),
           'mm_cache_hits': int(m1.get('mmh', 0) - m0.get('mmh', 0)),
           'free_gap_before': m0.get('ttft_n', 0) - m0.get('q_cnt', 0),
           'free_gap_after': m1.get('ttft_n', 0) - m1.get('q_cnt', 0),
           'idle_before': idle, 'max_running': pol.max_running(),
           'settle_wait_ms': round(waited * 1000, 1),
           'intruding_turn': intruded(g_marks), 'err': p['err'], 'status': p['status']}
    out['baseline'].append(row)
    print('  base[%d] delay=%s prompt=%s cached=%s cnt=%s ptc_exc=%s mm=%d/%d intr=%s'
          % (i, row['probe_delay_ms'], row['prompt_tokens'], row['cached_tokens'],
             tuple(row['count_deltas'].values()), row['ptc_excess'],
             row['mm_cache_hits'], row['mm_cache_queries'], row['intruding_turn']),
          flush=True)
    json.dump(out, open(OUT, 'w'), indent=1)
    time.sleep(1.5)

# --- the trials -------------------------------------------------------------
if RERUN:
    ORDER = []
    for off in [int(x) for x in RERUN[0].split('=', 1)[1].split(',')]:
        ORDER.append(('abort', off))
        ORDER.append(('hold', off))
else:
    ORDER = []
    for k in range(N_ARM):
        ORDER.append(('abort', SET_A[k]))
        ORDER.append(('hold', SET_A[k]))

print('=== TRIALS: %d, alternating abort/hold, lead %.2f s ===' % (len(ORDER), LEAD_S),
      flush=True)
def run_trial(idx, arm, clip, *, spend=True):
    """ONE TRIAL, both arms, and the preflight runs this same function: the
    committed file is the one that runs, and a preflight that exercises a
    different code path from the arm is not a preflight."""
    off = clip.offset_s
    g_ok, g_ctl, g_marks = gate()
    if not g_ok:
        print('%2d GATE CLOSED, skipping' % idx, flush=True)
        return {'i': idx, 'arm': arm, 'clip_offset_s': off,
                'SKIPPED': 'gate closed', 'gate': g_ctl}

    ledger_a_before, ledger_b_before = ledger_state(clip.sha)
    run_id = 'bench-54-d3-%02d' % idx
    trial = {'t_ref': None, 'ledger_note': '', 'spend': spend}

    # --- the prelude: hold the robot's own clips out of the window ---------
    # The live SEV describes ~9.4/min; a describe of its own finishing inside
    # this window would move the `_count` detectors and cost a cold clip. So
    # the busy state is set, the engine is waited to idle, and the state is
    # cleared milliseconds before the trial starts. The onset is RE-ISSUED
    # each round of the wait because this writer's ceiling is 8 s: a state
    # whose deadline has passed reads not-busy, by design, on the read side.
    prelude_t0 = time.monotonic()
    idle, m_idle, prelude_onsets = False, {}, 0
    while time.monotonic() - prelude_t0 < 120.0:
        set_busy()
        prelude_onsets += 1
        idle, m_idle = wait_idle(limit=4.0)
        if idle:
            break
    pre_state = read_state_file()
    # EVERY READING IS TAKEN WHILE THE ROBOT IS STILL HELD, then the state is
    # cleared and the trial starts at once: `mget()` is an HTTP scrape and
    # `brain_turns()` reads a megabyte of log, and both of them used to sit in
    # the window during which the live SEV was free to send a describe.
    counters_before = sev.counter_block()
    n_rows_before = len(sev.rows)
    m0, _ = mget()
    b0 = brain_turns()
    clear_busy(run_id + '-prelude')
    cleared_state = read_state_file()

    t_ref = time.monotonic()
    trial['t_ref'] = t_ref
    pol = Poller(t_ref); pol.start()
    job = {'fire_at': time.time(), 'trigger': 'bench_d3'}
    trial['expect'] = arm
    score = MotionScore()
    onset_wall = None
    onset_off = None

    if arm == 'abort':
        trial['ledger_note'] = ('**54 D.3 abort arm, %s, pixel front end once, '
                                'ABORTED mid-prefill by SEV\'s own watcher** '
                                '(`bench/54/gx10-1/D3/collide54.py`) -- marked '
                                'before the send' % utc())
        th = threading.Thread(target=sev.send, args=(clip, job, score, trial),
                              daemon=True)
        th.start()
        # THE LEAD IS AGAINST THE POST, NOT AGAINST t_ref. The production send
        # path base64s the whole mp4 before the POST (`clip_messages`), so a
        # lead counted from t_ref would put the probe a few ms early into a
        # describe that had not started. The brief's "0.30 s later" is 0.30 s
        # after the describe is POSTed.
        while trial.get('post_mono') is None and time.monotonic() - t_ref < 30.0:
            time.sleep(0.001)
        base = trial.get('post_mono') or t_ref
        while time.monotonic() - base < LEAD_S:
            time.sleep(0.002)
        # THE ONSET AND THE PROBE, AT THE SAME INSTANT. The onset first: it is
        # one `os.replace` of a few hundred bytes and it starts the abort's
        # 50 ms watcher clock, while the probe's POST is going out.
        onset_wall = set_busy()
        onset_off = round(time.monotonic() - t_ref, 4)
        p = stream(probe_body(next_tail()), t_ref)
        th.join(timeout=300)
    else:
        # HOLD: the onset lands 0.30 s BEFORE the describe would be POSTed.
        onset_wall = set_busy()
        onset_off = round(time.monotonic() - t_ref, 4)
        while time.monotonic() - t_ref < LEAD_S:
            time.sleep(0.002)
        sev.send(clip, job, score, trial)        # the pre-send read holds it
        # The probe sits 0.30 s after the HOLD DECISION -- the instant the
        # describe would have been POSTed -- so it occupies the same position
        # in the trial as the abort arm's probe and the two delays compare.
        base = trial.get('hold_mono') or time.monotonic()
        while time.monotonic() - base < LEAD_S:
            time.sleep(0.002)
        p = stream(probe_body(next_tail()), t_ref)

    pol.stop.set(); pol.join(timeout=2)
    state_at_end = read_state_file()
    cleared = clear_busy(run_id)

    m1, waited = None, 0.0
    t0 = time.monotonic()
    while time.monotonic() - t0 < 60.0:
        mm, _ = mget()
        if all(mm.get(k, 0) - m0.get(k, 0) >= 1 for k in ('q_cnt', 'i_cnt', 'p_cnt')):
            m1 = mm; waited = time.monotonic() - t0; break
        time.sleep(0.02)
    if m1 is None:
        m1, _ = mget(); waited = time.monotonic() - t0

    pu = p['usage'] or {}
    pdet = pu.get('prompt_tokens_details') or {}
    ptc_d = int(m1.get('ptc', 0) - m0.get('ptc', 0))
    cnt = {k: m1.get(k, 0) - m0.get(k, 0) for k in ('q_cnt', 'i_cnt', 'p_cnt')}
    counters_after = sev.counter_block()
    row = {
        'i': idx, 'arm': arm, 'clip_offset_s': off, 'clip_file': clip.file,
        'clip_sha256': clip.sha, 'clip_bytes': len(clip.mp4),
        'ledger_tier_a_before': ledger_a_before, 'ledger_tier_b_before': ledger_b_before,
        'ledger_tier_a_after': ledger_state(clip.sha)[0],
        'ledger_marked_utc': trial.get('ledger_marked_utc'),
        'utc': utc(),
        # --- the headline -------------------------------------------------
        'probe_delay_ms': None if p['ttft_s'] is None else round(p['ttft_s'] * 1000, 1),
        'probe_send_off_s': round(p['send_off'], 4),
        'probe_prompt_tokens': pu.get('prompt_tokens'),
        'probe_cached_tokens': pdet.get('cached_tokens'),
        'probe_completion_tokens': pu.get('completion_tokens'),
        'probe_status': p['status'], 'probe_err': p['err'],
        # --- the describe ---------------------------------------------------
        'describe_post_off_s': trial.get('post_off_s'),
        'probe_lead_after_post_s': (None if trial.get('post_mono') is None else
                                    round(trial['t_ref'] + p['send_off']
                                          - trial['post_mono'], 4)),
        'describe_send_complete_off_s': trial.get('send_complete_off_s'),
        'describe_call_ms': trial.get('call_ms'),
        'describe_ok': trial.get('describe_ok', False),
        'describe_usage': trial.get('describe_usage'),
        'describe_aborted': trial.get('aborted', False),
        'describe_held': trial.get('held', False),
        'describe_call_failed': trial.get('call_failed'),
        # --- the onset ------------------------------------------------------
        'onset_write_off_s': onset_off,
        'onset_wall': onset_wall,
        'state_file_at_trial_end': state_at_end,
        'state_file_after_clear': cleared,
        'state_prelude': pre_state, 'state_after_prelude_clear': cleared_state,
        'writer_pid': WRITER.pid,
        'live_writer_overwrote_us': (state_at_end.get('pid') != WRITER.pid),
        # --- SEV's own rows and counters -------------------------------------
        'sev_rows_this_trial': sev.rows[n_rows_before:],
        'sev_counters_before': counters_before,
        'sev_counters_after': counters_after,
        # --- detectors --------------------------------------------------------
        'count_deltas': cnt,
        'ttft_n_delta': m1.get('ttft_n', 0) - m0.get('ttft_n', 0),
        'ptc_counter_delta': ptc_d,
        'ptc_excess': (None if pdet.get('cached_tokens') is None
                       else ptc_d - pdet['cached_tokens']),
        'mm_cache_queries': int(m1.get('mmq', 0) - m0.get('mmq', 0)),
        'mm_cache_hits': int(m1.get('mmh', 0) - m0.get('mmh', 0)),
        'free_gap_before': m0.get('ttft_n', 0) - m0.get('q_cnt', 0),
        'free_gap_after': m1.get('ttft_n', 0) - m1.get('q_cnt', 0),
        'pair_prefill_ms': round((m1.get('p_sum', 0) - m0.get('p_sum', 0)) * 1000, 3),
        'pair_queue_ms': round((m1.get('q_sum', 0) - m0.get('q_sum', 0)) * 1000, 3),
        'pair_inference_ms': round((m1.get('i_sum', 0) - m0.get('i_sum', 0)) * 1000, 3),
        'idle_before': idle, 'running_before': m_idle.get('run'),
        'waiting_before': m_idle.get('wait'), 'prelude_onsets': prelude_onsets,
        'pre_send_read': trial.get('pre_send_read'),
        'hold_path_defect': trial.get('HOLD_PATH_DEFECT_not_busy'),
        'ledger_refusal': trial.get('ledger_refusal'),
        'first_running_off_s': (None if pol.first_run_off is None
                                else round(pol.first_run_off, 4)),
        'witness_b_probe_before_running_ge_1': (pol.first_run_off is not None
                                                and p['send_off'] < pol.first_run_off),
        'max_running': pol.max_running(), 'poll_n': len(pol.samples),
        'settle_wait_ms': round(waited * 1000, 1),
        'brain_yield_delta': brain_turns() - b0,
        'intruding_turn': intruded(g_marks),
        'live_sev_rows_in_window': live_sev_rows(g_marks),
    }
    print('%2d %-5s off%03d probe=%s  post@%s sent@%s onset@%s call=%s ms '
          'abort=%s held=%s mm %d/%d ptc_exc=%s cnt=%s ttft_n=%s gap %s->%s intr=%s'
          % (idx, arm, off, row['probe_delay_ms'], row['describe_post_off_s'],
             row['describe_send_complete_off_s'], onset_off, row['describe_call_ms'],
             row['describe_aborted'], row['describe_held'], row['mm_cache_hits'],
             row['mm_cache_queries'], row['ptc_excess'],
             tuple(row['count_deltas'].values()), row['ttft_n_delta'],
             row['free_gap_before'], row['free_gap_after'], row['intruding_turn']),
          flush=True)
    if row['sev_rows_this_trial']:
        print('     sev row: %s' % json.dumps(row['sev_rows_this_trial'][-1])[:400],
              flush=True)
    return row


# ---- the preflight: the whole mechanism on a clip the record shows SPENT ---
if '--preflight' in sys.argv:
    pre = load_clip_file('/var/tmp/t53-clips-gx10-1/off054-f8.mp4',
                         '8ef87ab91f8da5657c0b78c6e0e53d2ad407f546c60cc7d3b8199b10d1e9a7a0',
                         54.0, 54.1, 4.375)
    out['preflight'] = run_trial(-1, 'abort', pre, spend=False)
    sev.stop()
    out['sev_counters_after'] = sev.counter_block()
    out['sev_all_rows'] = sev.rows
    out['state_file_final'] = read_state_file()
    out['finished'] = utc()
    json.dump(out, open(OUT.replace('D3-raw', 'D3-preflight'), 'w'), indent=1)
    print('PREFLIGHT counters', json.dumps(sev.counter_block()), flush=True)
    print('PREFLIGHT state file', json.dumps(read_state_file()), flush=True)
    sys.exit(0)

for idx, (arm, off) in enumerate(ORDER):
    row = run_trial(idx, arm, load_clip(off))
    out['rows'].append(row)
    json.dump(out, open(OUT, 'w'), indent=1)
    time.sleep(2.0)

sev.stop()
out['sev_counters_after'] = sev.counter_block()
out['sev_all_rows'] = sev.rows
out['live_sev_counters_after'] = live_sev_counters()
_, out['gate_after'], _ = gate()
out['state_file_final'] = read_state_file()
out['finished'] = utc()
json.dump(out, open(OUT, 'w'), indent=1)
print('SEV COUNTERS AFTER', json.dumps(out['sev_counters_after']), flush=True)
print('STATE FILE FINAL', json.dumps(out['state_file_final']), flush=True)
print('wrote', OUT, flush=True)
