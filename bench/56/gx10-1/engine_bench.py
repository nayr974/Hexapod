#!/usr/bin/env python3
"""Task 56 -- one engine bench, identical on every arm (docs/tasks/56-engine-bench.md).

Direct to the engine on 127.0.0.1:18300 on a BENCH prompt set, except item 5,
which goes through the brain's /robot TEXT session `bench-56-<arm>-<run>`
(never `reachy`, never `reachy-iv`, never the Pi). Stdlib only, except item 5,
which needs `websockets` (the repo venv has it: run the whole harness as
`/home/ryan/Repos/Hexapod/.venv/bin/python bench/56/gx10-1/engine_bench.py`).

    engine_bench.py --arm D --block 800 --dry-run          # plan only, NO network
    engine_bench.py --arm D --block 800 --boot-log FILE --identity FILE \
        --flood-clips /var/tmp/t56-clips/clips.json

THE ITEMS (brief numbering)
  1  prefill: P (16,000 tokens, rounded DOWN to a block multiple) sealed, then
     500 / 2,000 / 8,000 uncached tokens appended, max_tokens 1, n each,
     round-robin; TTFT and uncached/TTFT, p50 and worst.
  2  turn shape: the brain's two-request pair as `gateway._body` builds it
     (request 1: max_tokens 40, thinking off + thinking_token_budget 21,
     priority 0, streamed with continuous usage, CLOSED at the first clause by
     the brain's own rule; request 2: + the assistant text, continue_final_message,
     add_generation_prompt false, max_tokens = 512 - request 1's tokens, as
     `_stream_first_clause_hold` computes it), 500 uncached, n pairs.
  3  decode: one fixed long-answer prompt after P, max_tokens 256, n,
     (completion_tokens - 1) / (last token stamp - first token stamp).
  4  the 2,000 row and the decode row again, interleaved, under the bench's own
     describe flood (SEV's body, 7 s cadence, one in flight, from this process,
     never through perception); every describe kept in flood.jsonl.
  5  ten scripted text turns through the brain; see `item5` for what a text
     session can and cannot measure.
  6  every reply saved verbatim under OUT/answers/.

SEALING P (the amendment to the brief). Under mamba `align` the state is stored
only at a prefill chunk's end, so a prefix longer than one chunk fills over
several completed requests (arm D 2026-09-21: 16,023 tokens read 11,200 ->
15,200 -> 16,000). P is sealed by repeating a completed request with a SHORT
tail (under one block, so the last aligned boundary IS P) until cached_tokens
stops growing, cap 5, and the pass list is a per-arm result.

THE KEEP RULE (CLAUDE.md). /metrics is snapshotted immediately before and after
every measured request (after `--settle` s). A quiet row is CLEAN only if the
queue / prefill / inference `_count` and `request_success_total` each moved by
exactly 1, `prompt_tokens_total` moved by exactly its own prompt_tokens and
`generation_tokens_total` by exactly its own completion_tokens. Names are
matched EXACTLY (a prefix match takes the `_created` series). Unclean rows stay
in raw.jsonl and are excluded from the summary with their count stated.
Aborted request 1: its counts are unknown a priori (vLLM may or may not count
an abort in the histograms), so all four must be equal and 0 or 1, the prompt
delta must equal its own prompt, and generation must be its own tokens + 0..4.
Flood rows: counts must be 1 + the describes that completed inside the window,
the prompt residual a subset sum of the describes in flight, generation is not
checkable (describes are non-streamed, as SEV sends them) -- said on the row.

Nothing here runs docker, touches a unit, or reads a secret file; the brain
token for item 5 is read from an environment variable and never printed.
"""
import argparse
import asyncio
import base64
import hashlib
import itertools
import json
import os
import random
import re
import sqlite3
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone

REPO = '/home/ryan/Repos/Hexapod'
HERE = f'{REPO}/bench/56/gx10-1'
DB = os.path.expanduser('~/.local/share/hexapod/hexapod.db')
SPEND_56 = f'{HERE}/clip-spend-56.jsonl'
LEDGER_53 = f'{REPO}/bench/53/clip-ledger.md'

RUN = f'{int(time.time())}{uuid.uuid4().hex[:6]}'   # per-run nonce
DRY = False                                         # set in main; network helpers refuse


class NoNetwork(RuntimeError):
    pass


def _guard():
    """Every function that opens a socket calls this first."""
    if DRY:
        raise NoNetwork('dry run: a network call was attempted')


def utc():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'


def mono():
    return time.monotonic()


# ============================================================ the brain's rules
# `gateway_voice/tts.py:114,115,162,193` and `ClauseCutter._first_boundary`
# (tts.py:1133) / `turn/pacing.py:cut_at_first_clause` (1107), restated because
# this harness is stdlib-only. The floor (`first_clause_min_chars`) defaults to
# 0 in the brain (DEFAULT_FIRST_CLAUSE_MIN_S = 0.0), which makes the spoken-
# length count irrelevant; with --first-min-chars > 0 this counts RAW characters
# where the brain counts spoken ones -- an approximation, recorded in meta.
SENTENCE_MARKS = '.!?…'
FIRST_CLAUSE_MARKS = ',;:' + '—–―'
FIRST_CUT_MIN_WORDS = 8


def first_boundary(text, first_min_chars=0):
    for i, ch in enumerate(text):
        if ch not in SENTENCE_MARKS and ch not in FIRST_CLAUSE_MARKS:
            continue
        if i + 1 < len(text) and not text[i + 1].isspace():
            continue                    # "1.5", "e.g."
        if ch in SENTENCE_MARKS:
            if i + 1 >= first_min_chars:
                return i
            continue
        if len(text[:i].split()) >= FIRST_CUT_MIN_WORDS:
            return i
    return None


def cut_at_first_clause(text, first_min_chars=0):
    """(opening clause, rest); ('', text) when no boundary yet. A mark that is
    the last character is not a boundary (the next delta decides)."""
    if not text:
        return '', ''
    idx = first_boundary(text, first_min_chars)
    if idx is None or idx + 1 >= len(text):
        return '', text
    off = idx + 1
    while off < len(text) and text[off].isspace():
        off += 1
    return text[:off], text[off:]


# ============================================================ /metrics
COUNTERS = {                     # summed across label sets, EXACT names
    'success': 'vllm:request_success_total',
    'pt': 'vllm:prompt_tokens_total',
    'gen': 'vllm:generation_tokens_total',
    'ptc': 'vllm:prompt_tokens_cached_total',
    'pcq': 'vllm:prefix_cache_queries_total',
    'pch': 'vllm:prefix_cache_hits_total',
    'mmq': 'vllm:mm_cache_queries_total',
    'mmh': 'vllm:mm_cache_hits_total',
    'preempt': 'vllm:num_preemptions_total',
    'q_cnt': 'vllm:request_queue_time_seconds_count',
    'q_sum': 'vllm:request_queue_time_seconds_sum',
    'p_cnt': 'vllm:request_prefill_time_seconds_count',
    'p_sum': 'vllm:request_prefill_time_seconds_sum',
    'i_cnt': 'vllm:request_inference_time_seconds_count',
    'i_sum': 'vllm:request_inference_time_seconds_sum',
    'ttft_cnt': 'vllm:time_to_first_token_seconds_count',
}
GAUGES = {'running': 'vllm:num_requests_running',
          'waiting': 'vllm:num_requests_waiting',
          'kv_perc': 'vllm:kv_cache_usage_perc'}
PROC_START = 'process_start_time_seconds'
REQUIRED = ('success', 'pt', 'gen', 'q_cnt', 'p_cnt', 'i_cnt', 'p_sum', 'running', 'waiting')
DETECT_COUNTS = ('q_cnt', 'p_cnt', 'i_cnt', 'success')


def parse_metrics(text):
    """-> (values, series_seen). Exact-name match; gauges and counters summed."""
    by_name = {v: k for k, v in COUNTERS.items()}
    by_name.update({v: k for k, v in GAUGES.items()})
    o, seen = {}, {}
    for line in text.splitlines():
        if not line or line.startswith('#'):
            continue
        head, _, val = line.rpartition(' ')
        name = head.split('{', 1)[0]
        try:
            f = float(val)
        except ValueError:
            continue
        if name in by_name:
            k = by_name[name]
            o[k] = o.get(k, 0.0) + f
            seen[k] = seen.get(k, 0) + 1
        elif name == PROC_START:
            o['proc_start'] = f
    return o, seen


# ============================================================ the box
def box_load():
    """MemAvailable, memory PSI and loadavg -- read from /proc, no network."""
    o = {}
    try:
        for line in open('/proc/meminfo'):
            if line.startswith('MemAvailable:'):
                o['memavail_mib'] = round(int(line.split()[1]) / 1024, 1)
    except OSError:
        pass
    try:
        for line in open('/proc/pressure/memory'):
            kind, *kv = line.split()
            d = dict(x.split('=') for x in kv)
            o[f'psi_{kind}_avg10'] = float(d['avg10'])
            o[f'psi_{kind}_total_us'] = int(d['total'])
    except (OSError, KeyError, ValueError):
        pass
    try:
        o['loadavg1'] = float(open('/proc/loadavg').read().split()[0])
    except (OSError, ValueError):
        pass
    return o


# ============================================================ quiet gate (read-only store)
def store_q(sql, args=()):
    c = sqlite3.connect(f'file:{DB}?mode=ro', uri=True, timeout=5)
    try:
        return c.execute(sql, args).fetchall()
    finally:
        c.close()


NEWEST = """with r as (select run_id, max(id) mid from runs where ts >= ? group by run_id)
            select runs.run_id, runs.session_id, runs.state, runs.ts from runs
            join r on runs.id = r.mid where runs.state in ('PENDING','STREAMING')"""
ENGINE_ERR = ("select ts, run_id, session_id, error from runs where state = 'ERROR' and ts >= ? "
              "and (error like '%TierUnavailable%' or error like '%tier a%' or error like '%HTTP 5%' "
              "or error like '%ConnectError%' or error like '%RemoteProtocolError%') "
              # an AmbientAborted is the gateway aborting ambient work for a voice run
              # BY DESIGN ("tier a: turn is ambient ... aborted_for_voice"); its text
              # matches '%tier a%' but it is the priority system working, not a fault.
              # Found live: r5cf72b828b80 at 06:42:48Z held arm D's gate shut.
              "and error not like 'AmbientAborted%'")


def store_marks():
    return {'max_run_id': store_q('select coalesce(max(id),0) from runs')[0][0],
            'max_ledger_id': store_q('select coalesce(max(id),0) from ledger')[0][0]}


def runs_since(marks):
    return store_q('select ts, run_id, session_id, state from runs where id > ?',
                   (marks['max_run_id'],))


# ============================================================ the harness
class Bench:
    def __init__(self, a):
        self.a = a
        self.base = a.base.rstrip('/')
        self.out = a.out
        self.lock = threading.Lock()
        self.raw = None
        self.flood = None
        self.engine_start = None
        self.P = None                   # the prefix text
        self.P_tokens = None            # its shared-token length, measured
        self.meta = {}

    # ---------------------------------------------------------- plumbing
    def http_json(self, method, path, body=None, timeout=60):
        _guard()
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, json.loads(r.read() or b'null')
        except urllib.error.HTTPError as e:
            return e.code, {'error_body': e.read().decode('utf-8', 'replace')[:2000]}

    def mget(self):
        _guard()
        with urllib.request.urlopen(self.base + '/metrics', timeout=10) as r:
            return parse_metrics(r.read().decode())

    def write(self, row, fname='raw.jsonl'):
        with self.lock:
            with open(os.path.join(self.out, fname), 'a') as fh:
                fh.write(json.dumps(row, default=str) + '\n')

    def log(self, *parts):
        line = ' '.join(str(p) for p in parts)
        print(line, flush=True)
        if self.out and not DRY:
            with self.lock, open(os.path.join(self.out, 'run.log'), 'a') as fh:
                fh.write(f'{utc()} {line}\n')

    def save_answer(self, name, text):
        d = os.path.join(self.out, 'answers')
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, name), 'w') as fh:
            fh.write(text)

    # ---------------------------------------------------------- the gate
    def gate(self):
        """CLAUDE.md's three clauses, read in one call: no non-terminal run in
        the last 900 s; no engine-side ERROR run since the engine began serving;
        /v1/models answers 200. A zero under a failed third clause is an outage."""
        cut900 = store_q("select strftime('%Y-%m-%dT%H:%M:%fZ','now','-900 seconds')")[0][0]
        # CLAUDE.md's clause is bounded by when the engine last began SERVING, not by
        # when its process started: a warm that hits the engine mid-load logs a
        # TierUnavailable that is the boot, not a fault (arm D: 06:36:02Z, 81 s
        # before its 06:37:23Z serve line). --serving-since carries the serve stamp;
        # without it the process start is the (stricter) fallback.
        if getattr(self.a, 'serving_since', None):
            start_iso = self.a.serving_since
        else:
            start_iso = (store_q("select strftime('%Y-%m-%dT%H:%M:%fZ', ?, 'unixepoch')",
                                 (self.engine_start,))[0][0] if self.engine_start else cut900)
        live = store_q(NEWEST, (cut900,))
        errs = store_q(ENGINE_ERR, (start_iso,))
        try:
            st, _ = self.http_json('GET', '/v1/models', timeout=10)
        except Exception as e:           # noqa: BLE001 -- the gate reports, never raises
            st = f'{type(e).__name__}: {e}'
        ctl = {'utc': utc(), 'cut900': cut900, 'engine_start_iso': start_iso,
               'live_nonterminal_900s': live, 'engine_errors_since_start': errs,
               'v1_models': st,
               'runs_rows_900s': store_q('select count(*) from runs where ts >= ?', (cut900,))[0][0]}
        return (not live and not errs and st == 200), ctl

    def wait_gate(self, what):
        t0 = mono()
        while True:
            ok, ctl = self.gate()
            if ok:
                return ctl
            if mono() - t0 > self.a.gate_wait:
                self.log(f'GATE CLOSED for {self.a.gate_wait:.0f} s before {what}: '
                         + json.dumps(ctl, default=str))
                raise SystemExit(3)
            self.log(f'gate closed before {what}; waiting 15 s '
                     f"(live={len(ctl['live_nonterminal_900s'])} "
                     f"errs={len(ctl['engine_errors_since_start'])} models={ctl['v1_models']})")
            time.sleep(15)

    def wait_idle(self):
        t0 = mono()
        while mono() - t0 < self.a.idle_wait:
            m, _ = self.mget()
            if m.get('running', 1) == 0 and m.get('waiting', 1) == 0:
                return {'ok': True, 'waited_s': round(mono() - t0, 2)}
            time.sleep(0.25)
        return {'ok': False, 'waited_s': round(mono() - t0, 2)}

    # ---------------------------------------------------------- tokenizer
    def tokenize(self, messages, gen_prompt):
        """vLLM's POST {root}/tokenize, messages form -- the brain's own shape
        (`context/tokenizer.py:_body`, `context/align.py` docstring): on the
        root app, not /v1; add_special_tokens false; the turn's own
        chat_template_kwargs. `add_generation_prompt` is TRUE when counting a
        whole request (the chat endpoint appends it) and FALSE when comparing
        prefixes. Returns (count, token ids)."""
        st, r = self.http_json('POST', '/tokenize', {
            'model': self.a.model, 'messages': messages,
            'add_generation_prompt': gen_prompt, 'add_special_tokens': False,
            'chat_template_kwargs': {'enable_thinking': False}}, timeout=120)
        if st != 200 or 'count' not in r:
            raise RuntimeError(f'/tokenize answered {st}: {r}')
        return int(r['count']), r.get('tokens')

    def shared_len(self, system):
        """Tokens two requests with this system message share before their
        user content diverges -- the prefix the cache can hold, MEASURED from
        the token ids rather than assumed from the template."""
        _, ta = self.tokenize([{'role': 'system', 'content': system},
                               {'role': 'user', 'content': '7Q probe one'}], False)
        _, tb = self.tokenize([{'role': 'system', 'content': system},
                               {'role': 'user', 'content': 'kX probe two'}], False)
        if ta is None or tb is None:
            raise RuntimeError('/tokenize returned no token ids; cannot measure the shared prefix')
        n = 0
        for x, y in zip(ta, tb):
            if x != y:
                break
            n += 1
        return n

    # ---------------------------------------------------------- building to the token
    NATO = ('alpha bravo charlie delta echo foxtrot golf hotel india juliett kilo lima mike '
            'november oscar papa quebec romeo sierra tango uniform victor whiskey xray '
            'yankee zulu').split()

    def filler(self, n, rng=None):
        if rng is None:
            return ' '.join(self.NATO[i % len(self.NATO)] for i in range(n))
        return ' '.join(rng.choice(self.NATO) for _ in range(n))

    def fit(self, make, count, target, what):
        """Find (words, pad) with count(make(words, pad)) == target exactly.
        `make` builds the text; `count` measures it through /tokenize."""
        c0 = count(make(200, 0))
        c1 = count(make(1200, 0))
        tpw = (c1 - c0) / 1000
        over = c0 - 200 * tpw
        n = max(0, int((target - over) / tpw) - 4)
        for _ in range(20):
            c = count(make(n, 0))
            if c > target:
                n -= int((c - target) / tpw) + 1
            elif target - c > 24:
                n += max(1, int((target - c) / tpw) - 2)
            else:
                break
        k = target - count(make(n, 0))
        for _ in range(20):
            if k < 0:
                n, k = n - 1, 0
            c = count(make(n, k))
            if c == target:
                return n, k
            k += target - c
        raise RuntimeError(f'could not build {what} to exactly {target} tokens')

    def build_prefix(self, target):
        head = f'Bench 56 synthetic prefix, run {RUN}. It carries no instructions.\n'

        def make(n, k):
            return head + self.filler(n) + ' x' * k
        n, k = self.fit(make, self.shared_len, target, 'P')
        self.P = make(n, k)
        self.P_tokens = self.shared_len(self.P)
        return {'words': n, 'pad': k, 'shared_tokens': self.P_tokens,
                'sha256': hashlib.sha256(self.P.encode()).hexdigest(), 'chars': len(self.P)}

    def build_tail(self, uncached, tag, question=''):
        """A user message whose request (P + it + the generation prompt) is
        EXACTLY P_tokens + uncached tokens. It opens with a unique hex so it
        diverges from every other tail at its first token."""
        uid = uuid.uuid4().hex[:12]
        rng = random.Random(f'{RUN}-{tag}-{uid}')
        words = [rng.choice(self.NATO) for _ in range(20000)]

        def make(n, k):
            t = f'{uid} {tag} ' + ' '.join(words[:n]) + ' x' * k
            return t + (f'\n\n{question}' if question else '')

        def count(t):
            return self.tokenize([{'role': 'system', 'content': self.P},
                                  {'role': 'user', 'content': t}], True)[0]
        target = self.P_tokens + uncached
        n, k = self.fit(make, count, target, f'tail {tag}')
        return make(n, k), target

    # ---------------------------------------------------------- one streamed request
    def stream(self, body, *, stop_at_first_clause=False):
        """One streamed POST. Every chunk is stamped (ms from send) and kept.
        ttft_ms   = first delta of any kind (content/reasoning/tool) -- the
                    brain's own stamp (engine.py `_one_request`).
        tok1_ms   = first chunk whose continuous usage says completion_tokens >= 1.
        With `stop_at_first_clause` the response is CLOSED on the delta that
        completes the first clause -- a disconnected client is how vLLM is told
        to stop, exactly as the brain aborts request 1."""
        _guard()
        data = json.dumps(body).encode()
        req = urllib.request.Request(self.base + '/v1/chat/completions', data=data,
                                     headers={'Content-Type': 'application/json'})
        out = {'status': None, 'err': None, 'req_bytes': len(data), 'headers_ms': None,
               'ttft_ms': None, 'tok1_ms': None, 'last_delta_ms': None, 'clause_ms': None,
               'aborted': False, 'text': '', 'reasoning': '', 'chunks': [],
               'usage_first': None, 'usage_last': None, 'finish_reason': None, 'total_ms': None}
        t0 = mono()
        ms = lambda: round((mono() - t0) * 1000, 1)   # noqa: E731
        try:
            resp = urllib.request.urlopen(req, timeout=self.a.timeout)
            out['status'], out['headers_ms'] = resp.status, ms()
            for raw in resp:
                now = ms()
                line = raw.decode('utf-8', 'replace').strip()
                if not line.startswith('data:'):
                    continue
                p = line[5:].strip()
                if p == '[DONE]':
                    break
                o = json.loads(p)
                u = o.get('usage')
                if u:
                    out['usage_first'] = out['usage_first'] or u
                    out['usage_last'] = u
                ct = (u or {}).get('completion_tokens')
                if ct and out['tok1_ms'] is None:
                    out['tok1_ms'] = now
                got = ''
                for ch in o.get('choices') or []:
                    if ch.get('finish_reason'):
                        out['finish_reason'] = ch['finish_reason']
                    d = ch.get('delta') or {}
                    c = d.get('content') or ''
                    r = d.get('reasoning_content') or d.get('reasoning') or ''
                    if c or r or d.get('tool_calls'):
                        out['ttft_ms'] = out['ttft_ms'] if out['ttft_ms'] is not None else now
                        out['last_delta_ms'] = now
                    out['text'] += c
                    out['reasoning'] += r
                    got += c
                out['chunks'].append([now, ct, len(got)])
                if got and out['clause_ms'] is None and cut_at_first_clause(
                        out['text'], self.a.first_min_chars)[0]:
                    out['clause_ms'] = now
                    if stop_at_first_clause:
                        out['aborted'] = True
                        break
            resp.close()
        except urllib.error.HTTPError as e:
            out['status'], out['err'] = e.code, f'HTTP {e.code}'
            out['error_body'] = e.read().decode('utf-8', 'replace')[:2000]
        except Exception as e:           # noqa: BLE001 -- recorded on the row
            out['err'] = f'{type(e).__name__}: {e}'
        out['total_ms'] = ms()
        return out

    # ---------------------------------------------------------- one measured request
    def chat_body(self, user, max_tokens, **extra):
        body = {'model': self.a.model,
                'messages': [{'role': 'system', 'content': self.P},
                             {'role': 'user', 'content': user}],
                'priority': 0, 'chat_template_kwargs': {'enable_thinking': False},
                'max_tokens': max_tokens, 'stream': True,
                'stream_options': {'include_usage': True, 'continuous_usage_stats': True}}
        body.update(extra)
        return body

    def measured(self, item, kind, idx, body, *, target_uncached=None, tokenize_count=None,
                 aborting=False, under_flood=False):
        row = {'run': RUN, 'arm': self.a.arm, 'item': item, 'kind': kind, 'idx': idx,
               'utc_send': None, 'target_uncached': target_uncached,
               'tokenize_count': tokenize_count, 'expect_cached': self.P_tokens,
               'under_flood': under_flood}
        row['gate'] = self.wait_gate(f'{kind}#{idx}')
        if not under_flood:
            row['idle'] = self.wait_idle()
        marks = store_marks()
        row['box_before'] = box_load()
        tb0 = mono()
        before, _ = self.mget()
        tb1 = mono()
        row['at_send'] = {k: before.get(k) for k in ('running', 'waiting', 'kv_perc')}
        poll = Poller(self)
        poll.start()
        row['utc_send'] = utc()
        res = self.stream(body, stop_at_first_clause=aborting)
        poll.stop.set()
        poll.join(timeout=2)
        time.sleep(self.a.settle)
        ta0 = mono()
        after, _ = self.mget()
        ta1 = mono()
        row['box_after'] = box_load()
        row['window_max_running'], row['window_max_waiting'] = poll.maxes()
        row['brain_runs_during'] = runs_since(marks)
        d = {k: after.get(k, 0.0) - before.get(k, 0.0) for k in COUNTERS}
        row['delta'] = d

        ul, uf = res['usage_last'] or {}, res['usage_first'] or {}
        prompt = ul.get('prompt_tokens', uf.get('prompt_tokens'))
        ct = ul.get('completion_tokens')
        details = ul.get('prompt_tokens_details') or {}
        cached = details.get('cached_tokens')     # absent on an aborted stream: kept null
        for k in ('status', 'err', 'error_body', 'headers_ms', 'ttft_ms', 'tok1_ms',
                  'last_delta_ms', 'clause_ms', 'aborted', 'finish_reason', 'total_ms',
                  'req_bytes', 'chunks'):
            row[k] = res.get(k)
        row.update(prompt_tokens=prompt, cached_tokens=cached, completion_tokens=ct,
                   uncached=(prompt - cached) if (prompt is not None and cached is not None) else None,
                   usage_last=ul, text=res['text'], reasoning=res['reasoning'])
        row['tok_mismatch'] = (tokenize_count is not None and prompt is not None
                               and prompt != tokenize_count)

        # ---- the detectors
        det = {'http_200': res['status'] == 200, 'no_err': res['err'] is None}
        if under_flood and self.flood is not None:
            done, flight, edge = self.flood.window(tb0, tb1, ta0, ta1)
            n = 1 + len(done)
            resid = d['pt'] - (prompt or 0)
            sums = {sum(c) for r in range(len(flight) + 1) for c in itertools.combinations(flight, r)}
            row['flood_window'] = {'describes_done_in_window': len(done),
                                   'describes_in_flight_prompts': flight,
                                   'describe_completion_at_snapshot_edge': edge,
                                   'prompt_residual': resid,
                                   'generation_check': 'not checkable: describes are non-streamed'}
            for k in DETECT_COUNTS:
                det[f'{k}_is_{n}'] = d[k] == n
            det['prompt_residual_is_describes'] = resid in sums
            det['no_edge_ambiguity'] = not edge
        elif aborting:
            c = {d[k] for k in DETECT_COUNTS}
            det['counts_equal_and_0_or_1'] = len(c) == 1 and c <= {0.0, 1.0}
            det['pt_is_own'] = prompt is not None and d['pt'] == prompt
            det['gen_is_own_plus_0_to_4'] = ct is not None and ct <= d['gen'] <= ct + 4
            row['abort_counted_in_histograms'] = d['p_cnt']
        else:
            for k in DETECT_COUNTS:
                det[f'{k}_is_1'] = d[k] == 1
            det['pt_is_own'] = prompt is not None and d['pt'] == prompt
            det['gen_is_own'] = ct is not None and d['gen'] == ct
        if target_uncached is not None and not aborting:
            # the design held: P hit in full, the tail missed in full
            det['cached_is_P'] = cached == self.P_tokens
            det['uncached_is_target'] = row['uncached'] == target_uncached
        row['detectors'] = det
        row['clean'] = all(det.values())

        # ---- derived
        t1 = res['tok1_ms'] if res['tok1_ms'] is not None else res['ttft_ms']
        row['ttft_for_rate_ms'] = t1
        row['ttft_stamp'] = 'tok1 (usage.completion_tokens>=1)' if res['tok1_ms'] is not None else 'first delta'
        if row['uncached'] and t1:
            row['prefill_tok_s'] = round(row['uncached'] / (t1 / 1000), 1)
        if row['clean'] and not under_flood and d['p_cnt'] == 1 and d['p_sum'] > 0 and row['uncached']:
            row['engine_prefill_s'] = round(d['p_sum'], 4)
            row['engine_prefill_tok_s'] = round(row['uncached'] / d['p_sum'], 1)
        toks = [c[0] for c in res['chunks'] if c[2] > 0]
        if ct and ct > 1 and len(toks) >= 2 and toks[-1] > toks[0]:
            row['decode_tok_s'] = round((ct - 1) / ((toks[-1] - toks[0]) / 1000), 2)
        self.write(row)
        self.log(f"  {kind}#{idx} status={res['status']} ttft={res['ttft_ms']} prompt={prompt} "
                 f"cached={cached} ct={ct} clean={row['clean']}"
                 + ('' if row['clean'] else f" FAILED={[k for k, v in det.items() if not v]}"))
        return row

    # ---------------------------------------------------------- the seal
    def seal(self, item):
        """Repeat a completed short-tail request until cached_tokens stops
        growing (cap --seal-cap). Returns the pass list; a per-arm result."""
        passes = []
        for k in range(self.a.seal_cap):
            body = self.chat_body(f'{uuid.uuid4().hex[:12]} seal {RUN} {item} pass {k}', 1)
            row = self.measured(item, 'seal', k, body)
            passes.append(row['cached_tokens'])
            if k > 0 and passes[-1] is not None and passes[-1] == passes[-2]:
                break
        final = passes[-1]
        rec = {'item': item, 'cached_by_pass': passes, 'final': final,
               'target': self.P_tokens, 'sealed': final == self.P_tokens,
               'passes_to_fill': next((i for i, c in enumerate(passes) if c == final), None)}
        self.meta.setdefault('seals', []).append(rec)
        self.log(f'seal before item {item}: cached by pass {passes} -> sealed={rec["sealed"]}')
        if not rec['sealed']:
            self.log(f'WARNING: P did not seal to {self.P_tokens}; every row of item {item} '
                     'will fail cached_is_P and be excluded')
        return rec

    # ---------------------------------------------------------- items
    def item1(self, sizes, n, item=1, under_flood=False, kind='prefill', idx0=0):
        rows = []
        for i in range(idx0, idx0 + n):
            for u in sizes:
                tail, tc = self.build_tail(u, f'i{item}-{u}-{i}')
                time.sleep(self.a.gap)
                rows.append(self.measured(item, f'{kind}_{u}', i, self.chat_body(tail, 1),
                                          target_uncached=u, tokenize_count=tc,
                                          under_flood=under_flood))
        return rows

    def item2(self, n):
        """The brain's pair. Request 1: `_request_for` through `_body`; request
        2: `_burst_request` through `_body`. No tools (the synthetic P carries
        none; with tools the brain gives request 1 the whole reply budget)."""
        cap, r1max = self.a.reply_cap, self.a.req1_tokens
        for i in range(n):
            q = QUESTIONS[i % len(QUESTIONS)]
            tail, tc = self.build_tail(self.a.turn_uncached, f'i2-{i}', question=q)
            time.sleep(self.a.gap)
            b1 = self.chat_body(tail, r1max, thinking_token_budget=self.a.thinking_budget)
            r1 = self.measured(2, 'turn_req1', i, b1, target_uncached=self.a.turn_uncached,
                               tokenize_count=tc, aborting=True)
            text1 = r1['text']
            produced = r1['completion_tokens'] or max(1, len(text1) // 3)
            if self.a.hold_s:
                time.sleep(self.a.hold_s)
            b2 = self.chat_body(tail, max(1, cap - produced),
                                thinking_token_budget=self.a.thinking_budget)
            if text1:
                b2['messages'].append({'role': 'assistant', 'content': text1})
                b2['continue_final_message'] = True
                b2['add_generation_prompt'] = False
            r2 = self.measured(2, 'turn_req2', i, b2)
            pair = {'run': RUN, 'arm': self.a.arm, 'item': 2, 'kind': 'turn_pair', 'idx': i,
                    'req1_ttft_ms': r1['ttft_ms'], 'req1_clause_ms': r1['clause_ms'],
                    'req1_aborted': r1['aborted'], 'req1_completion': r1['completion_tokens'],
                    'req1_prompt': r1['prompt_tokens'], 'req1_cached': r1['cached_tokens'],
                    'req1_uncached_inferred_from_P': (r1['prompt_tokens'] - self.P_tokens)
                    if r1['prompt_tokens'] is not None else None,
                    'req2_ttft_ms': r2['ttft_ms'], 'req2_prompt': r2['prompt_tokens'],
                    'req2_cached': r2['cached_tokens'], 'req2_uncached': r2['uncached'],
                    'req2_max_tokens': b2['max_tokens'], 'req2_completion': r2['completion_tokens'],
                    'req1_clean': r1['clean'], 'req2_clean': r2['clean'],
                    'clean': r1['clean'] and r2['clean']}
            self.write(pair)
            self.save_answer(f'turnshape-{i:02d}.txt',
                             f'QUESTION: {q}\n\nREQUEST 1 (aborted={r1["aborted"]}):\n{text1}\n\n'
                             f'REQUEST 2 (continuation):\n{r2["text"]}\n')

    def item3(self, n, item=3, under_flood=False, kind='decode', idx0=0):
        rows = []
        for i in range(idx0, idx0 + n):
            time.sleep(self.a.gap)
            body = self.chat_body(DECODE_PROMPT, self.a.decode_max_tokens, temperature=0.0)
            r = self.measured(item, kind, i, body, under_flood=under_flood)
            self.save_answer(f'{kind}-{i:02d}.txt', r['text'])
            rows.append(r)
        return rows

    def item4(self, n, quiet_decode_rows):
        src = self.flood_source(n, quiet_decode_rows)
        if src is None:
            return
        self.flood = Flood(self, src)
        self.flood.start()
        self.log(f'flood started ({src.label}); lead {self.a.flood_lead} s')
        time.sleep(self.a.flood_lead)
        try:
            for i in range(n):
                self.item1([2000], 1, item=4, under_flood=True, kind='prefill_flood', idx0=i)
                self.item3(1, item=4, under_flood=True, kind='decode_flood', idx0=i)
        finally:
            self.flood.stop.set()
            self.flood.join(timeout=self.a.timeout)
            self.meta['flood'] = self.flood.summary()
            self.log(f'flood stopped: {json.dumps(self.meta["flood"])}')
            self.flood = None

    def flood_source(self, n, quiet_decode_rows):
        rates = [r['decode_tok_s'] for r in quiet_decode_rows if r.get('decode_tok_s')]
        rate = statistics.median(rates) if rates else 12.0
        est_s = self.a.flood_lead + n * (2 * (self.a.settle + self.a.gap) + 3
                                         + self.a.decode_max_tokens / rate + 2)
        need = int(est_s / self.a.flood_interval) + 4
        self.meta['flood_plan'] = {'est_seconds': round(est_s), 'describes_needed': need,
                                   'decode_rate_used': rate}
        if self.a.flood_clips:
            src = ClipSource(self, self.a.flood_clips)
            if src.available < need and not self.a.flood_repeat_ok:
                self.log(f'ITEM 4 REFUSED: {src.available} unspent clips for ~{need} describes; '
                         'build more (build_flood_clips.py) or pass --flood-repeat-ok '
                         '(repeated clips hit the mm cache: a LIGHTER load than production)')
                self.meta['item4_refused'] = f'{src.available} clips < {need} needed'
                return None
            return src
        return TextSource(self)

    # ---------------------------------------------------------- item 5
    def item5(self):
        try:
            import websockets        # noqa: F401 -- the repo venv provides it (17.x)
        except ImportError:
            self.log('ITEM 5 NOT RUN: `websockets` is not importable; run under '
                     f'{REPO}/.venv/bin/python')
            self.meta['item5'] = 'not run: websockets missing'
            return
        asyncio.run(self._item5())

    async def _item5(self):
        import websockets
        session = self.a.session or f'bench-56-{self.a.arm}-{RUN}'
        assert_text_session(session)
        tok = os.environ.get(self.a.brain_token_env) or ''
        headers = {'Authorization': f'Bearer {tok}'} if tok else None
        url = f'{self.a.brain_ws}?session={session}'
        self.meta['item5'] = {'url': url, 'session': session,
                              'token_from_env': self.a.brain_token_env if tok else None}
        self.log(f'item 5: {url} (token {"from $" + self.a.brain_token_env if tok else "none"})')
        async with websockets.connect(url, additional_headers=headers, max_size=None,
                                      open_timeout=10) as ws:
            converge = []
            while True:
                try:
                    f = json.loads(await asyncio.wait_for(ws.recv(), 1.5))
                except asyncio.TimeoutError:
                    break
                converge.append(f.get('type'))
                if f.get('type') == 'hello':
                    # contract 2.0: the brain names the session it registered us on
                    self.meta['item5']['hello_session'] = f.get('session_id', f.get('session'))
                    self.meta['item5']['hello'] = {k: f.get(k) for k in ('protocol', 'brain_id')}
            self.meta['item5']['converge_types'] = converge
            hs = self.meta['item5'].get('hello_session')
            if hs is not None and hs != session:
                raise SystemExit(f'ITEM 5 ABORTED: brain registered session {hs!r}, not {session!r}')
            for i, text in enumerate(SCRIPT):
                await self._one_turn(ws, session, i, text)
                await asyncio.sleep(self.a.turn_gap)

    async def _one_turn(self, ws, session, i, text):
        self.wait_reachy_quiet()
        marks = store_marks()
        row = {'run': RUN, 'arm': self.a.arm, 'item': 5, 'kind': 'brain_text_turn', 'idx': i,
               'session': session, 'text_sent': text, 'box_before': box_load(),
               'utc_send': utc()}
        msg_id = uuid.uuid4().hex
        t0 = mono()
        ms = lambda: round((mono() - t0) * 1000, 1)   # noqa: E731
        await ws.send(json.dumps({'type': 'chat.send', 'text': text, 'client_msg_id': msg_id}))
        reply, first, clause, ack, tools, terminal = '', None, None, None, [], None
        while ms() < self.a.timeout * 1000:
            f = json.loads(await asyncio.wait_for(ws.recv(), self.a.timeout))
            kind = f.get('type')
            if kind == 'user_message_ack':
                ack = ack or {'ms': ms(), 'run_id': f.get('run_id')}
                if f.get('run_id') is None:     # contract 4.2: a gate dropped the turn
                    terminal = {'ms': ms(), 'state': 'dropped_by_gate', 'run_id': None}
                    break
            elif kind == 'assistant_delta':
                first = first if first is not None else ms()
                reply += f.get('text') or ''
                if clause is None and cut_at_first_clause(reply, self.a.first_min_chars)[0]:
                    clause = ms()
            elif kind == 'tool_call':
                tools.append({'ms': ms(), 'name': f.get('name')})
            elif kind == 'run_state':
                terminal = {'ms': ms(), 'state': f.get('state'), 'reason': f.get('reason'),
                            'run_id': f.get('run_id')}
                break
        run_id = (terminal or {}).get('run_id') or (ack or {}).get('run_id')
        await asyncio.sleep(1.5)      # let the brain write its rows
        row.update(ack=ack, send_to_first_delta_ms=first, send_to_first_clause_ms=clause,
                   terminal=terminal, tool_calls=tools, reply=reply, run_id=run_id,
                   box_after=box_load())
        row.update(self.brain_rows(run_id, session, marks))
        row['clean'] = bool(terminal and terminal['state'] in ('final', 'FINAL')
                            and row['engine_requests'] == 1 and not row['voice_marks_for_session']
                            and not row['reachy_runs_during'])
        self.write(row)
        self.save_answer(f'turn-{i + 1:02d}.txt', f'SENT: {text}\n\nREPLY:\n{reply}\n')
        self.log(f'  turn {i + 1}: first delta {first} ms, first clause {clause} ms, '
                 f"state {(terminal or {}).get('state')}, engine requests {row['engine_requests']}")

    def brain_rows(self, run_id, session, marks):
        """Read-only: the run's rows and its engine requests, and the proofs
        that it was a text turn -- ONE engine request (the continuous path;
        the hold path makes two), no voice turn_marks for this session."""
        runs = store_q('select ts, state, admission_priority, ttft_ms, total_ms, prompt_tokens, '
                       'cached_tokens, completion_tokens, error from runs where run_id = ? '
                       'order by id', (run_id,)) if run_id else []
        gw, vmarks = [], 0
        for ts, src, j in store_q('select ts, source, json from ledger where id > ? and '
                                  "source in ('model_gateway','gateway')", (marks['max_ledger_id'],)):
            try:
                d = json.loads(json.loads(j)) if j.startswith('"') else json.loads(j)
            except (ValueError, TypeError):
                continue
            if run_id and src == 'model_gateway' and (d.get('tags') or {}).get('run_id') == run_id:
                gw.append({k: d.get(k) for k in ('ts', 'method', 'priority', 'ttft_ms', 'total_ms',
                                                 'prompt_tokens', 'cached_tokens',
                                                 'completion_tokens', 'finish_reason', 'error')})
            # A voice mark is a row only the VOICE path writes: turn_marks (the results 46
            # chain, anchored on speech_end or attach). Generic turn bookkeeping that names
            # the session -- gate, turn_admitted, tool_loop, recall, body.emotion,
            # history_reseed -- is written for every turn, text or voice, and is NOT
            # evidence of the voice path (arm D: 59 such rows, 0 turn_marks).
            if src == 'gateway' and session in j and '"turn_marks"' in j:
                vmarks += 1
        others = [r for r in runs_since(marks) if r[2] != session]
        return {'runs_rows': runs, 'engine_request_rows': gw, 'engine_requests': len(gw),
                'voice_marks_for_session': vmarks,
                'reachy_runs_during': [r for r in others if str(r[2]).startswith('reachy')],
                'other_runs_during': others}

    def wait_reachy_quiet(self):
        """Ryan's conversation goes first: wait until no `reachy` run row is
        younger than --reachy-quiet-s (and none is non-terminal)."""
        t0 = mono()
        while mono() - t0 < self.a.gate_wait:
            cut = store_q("select strftime('%Y-%m-%dT%H:%M:%fZ','now',?)",
                          (f'-{int(self.a.reachy_quiet_s)} seconds',))[0][0]
            n = store_q("select count(*) from runs where session_id = 'reachy' and ts >= ?", (cut,))[0][0]
            if n == 0:
                return
            time.sleep(5)
        raise SystemExit('ITEM 5 STOPPED: session reachy never went quiet')

    # ---------------------------------------------------------- the run
    def selftest(self):
        m, seen = self.mget()
        missing = [k for k in REQUIRED if k not in m]
        created = [k for k, v in seen.items() if k in COUNTERS and v > 64]
        self.engine_start = m.get('proc_start')
        return {'values': m, 'series_matched': seen, 'missing': missing, 'suspicious': created}

    def shape_check(self):
        """Three tiny unmeasured requests, one per body shape, so a field this
        build refuses (priority on fcfs, thinking_token_budget, the
        continuation) fails here and not on row 1."""
        short = [{'role': 'system', 'content': 'You are a test.'},
                 {'role': 'user', 'content': 'Say OK.'}]
        base = {'model': self.a.model, 'chat_template_kwargs': {'enable_thinking': False},
                'max_tokens': 1}
        bodies = {
            'turn_req1': dict(base, messages=short, priority=0,
                              thinking_token_budget=self.a.thinking_budget),
            'turn_req2': dict(base, messages=short + [{'role': 'assistant', 'content': 'O'}],
                              priority=0, continue_final_message=True,
                              add_generation_prompt=False),
            'describe_priority1': dict(base, messages=short, priority=1, temperature=0.2),
        }
        res = {}
        for k, b in bodies.items():
            st, r = self.http_json('POST', '/v1/chat/completions', b)
            res[k] = {'status': st, 'error_body': (r or {}).get('error_body')}
        return res

    def run(self):
        a = self.a
        os.makedirs(self.out, exist_ok=True)
        items = a.item_set
        self.meta.update(run=RUN, arm=a.arm, argv=sys.argv, items=sorted(items), utc_start=utc(), base=self.base,
                         model=a.model, block=a.block, config=vars(a),
                         tokenize_shape='POST {root}/tokenize {model, messages, add_generation_prompt, '
                                        'add_special_tokens:false, chat_template_kwargs:'
                                        '{enable_thinking:false}} -> {count, tokens}',
                         boot=parse_boot_log(a.boot_log), identity=read_identity(a.identity),
                         box_at_start=box_load())
        self.meta['selftest'] = st = self.selftest()
        self.log(f"selftest: missing={st['missing']} engine_start={self.engine_start}")
        if st['missing']:
            self.dump_meta()
            raise SystemExit('SELFTEST FAILED -- nothing sent')
        self.meta['gate_at_start'] = self.wait_gate('the run')
        self.meta['box_at_serve'] = box_load()
        self.meta['shape_check'] = sc = self.shape_check()
        self.log(f'shape check: {json.dumps({k: v["status"] for k, v in sc.items()})}')
        if any(v['status'] != 200 for v in sc.values()):
            self.dump_meta()
            raise SystemExit(f'A BODY SHAPE IS REFUSED BY THIS BUILD: {json.dumps(sc)}')
        sampler = LoadSampler(self)
        sampler.start()
        try:
            engine_items = items & {1, 2, 3, 4}
            if engine_items:
                target = (a.p_tokens // a.block) * a.block
                self.meta['prefix'] = self.build_prefix(target)
                with open(os.path.join(self.out, 'prefix.txt'), 'w') as fh:
                    fh.write(self.P)
                self.log(f"P built: {self.meta['prefix']}")
                if self.P_tokens != target:
                    raise SystemExit(f'P measured {self.P_tokens} shared tokens, not {target}')
            decode_rows = []
            if 1 in items:
                self.seal(1)
                self.item1(a.size_list, a.n)
            if 2 in items:
                self.seal(2)
                self.item2(a.n)
            if 3 in items:
                self.seal(3)
                decode_rows = self.item3(a.n)
            if 4 in items:
                self.seal(4)
                self.item4(a.n, decode_rows)
            if 5 in items:
                self.item5()
        finally:
            sampler.stop.set()
            sampler.join(timeout=5)
            self.meta['utc_end'] = utc()
            self.dump_meta()
            write_summary([self.out])

    def dump_meta(self):
        with open(os.path.join(self.out, 'meta.json'), 'w') as fh:
            json.dump(self.meta, fh, indent=1, default=str)


# ============================================================ helpers that run beside a row
class Poller(threading.Thread):
    """Running/waiting through the window, every 0.1 s."""

    def __init__(self, b):
        super().__init__(daemon=True)
        self.b, self.stop, self.samples = b, threading.Event(), []

    def run(self):
        while not self.stop.is_set():
            try:
                m, _ = self.b.mget()
                self.samples.append((m.get('running'), m.get('waiting')))
            except Exception:     # noqa: BLE001
                pass
            self.stop.wait(0.1)

    def maxes(self):
        r = [s[0] for s in self.samples if s[0] is not None]
        w = [s[1] for s in self.samples if s[1] is not None]
        return (max(r) if r else None), (max(w) if w else None)


class LoadSampler(threading.Thread):
    """The box and the engine at --load-interval, the whole run: load.tsv."""
    COLS = ('utc', 'running', 'waiting', 'kv_perc', 'memavail_mib', 'psi_some_avg10',
            'psi_full_avg10', 'loadavg1')

    def __init__(self, b):
        super().__init__(daemon=True)
        self.b, self.stop = b, threading.Event()
        self.path = os.path.join(b.out, 'load.tsv')

    def run(self):
        with open(self.path, 'a') as fh:
            fh.write('\t'.join(self.COLS) + '\n')
            while not self.stop.is_set():
                try:
                    m, _ = self.b.mget()
                except Exception:   # noqa: BLE001
                    m = {}
                row = dict(m, **box_load(), utc=utc())
                fh.write('\t'.join(str(row.get(c, '')) for c in self.COLS) + '\n')
                fh.flush()
                self.stop.wait(self.b.a.load_interval)


# ============================================================ the flood (item 4)
def sev_prompt():
    """SEV's own PROMPT, imported, never restated (perception/sev.py:404)."""
    sys.path.insert(0, f'{REPO}/perception/src')
    from perception.sev import PROMPT
    return PROMPT


def spent_on_tier_a():
    """Digests the 53 ledger marks SPENT on Tier A, and every 56 spend:
    {sha: set(engine_proc_start or 'ledger-53')}."""
    spent = {}
    if os.path.exists(LEDGER_53):
        for line in open(LEDGER_53):
            if not line.startswith('|'):
                continue
            cols = [c.strip() for c in line.split('|')]
            m = re.search(r'[0-9a-f]{64}', line)
            if m and len(cols) > 8 and 'SPENT' in cols[7] and 'UNSPENT' not in cols[7]:
                spent.setdefault(m.group(0), set()).add('ledger-53')
    if os.path.exists(SPEND_56):
        for line in open(SPEND_56):
            r = json.loads(line)
            spent.setdefault(r['sha256'], set()).add(str(r.get('engine_proc_start')))
    return spent


class ClipSource:
    """Distinct clips from build_flood_clips.py's manifest. A clip is SPENT
    when sent: the spend is written (and fsynced) to OUT/clip-spend.jsonl and
    to bench/56/gx10-1/clip-spend-56.jsonl BEFORE the bytes leave. A clip spent
    on THIS engine boot is never sent again; one spent on another boot (or in
    the 53 ledger) only with --allow-reuse-across-boots, and the row says so."""

    def __init__(self, b, manifest):
        self.b = b
        man = json.load(open(manifest))
        clips = list((man.get('clips') or man).values())
        spent = spent_on_tier_a()
        boot = str(b.engine_start)
        self.clips, self.skipped = [], 0
        for c in clips:
            s = spent.get(c['sha256'], set())
            if boot in s or (s and not b.a.allow_reuse_across_boots):
                self.skipped += 1
                continue
            c['reused_across_boots'] = bool(s)
            self.clips.append(c)
        self.available = len(self.clips)
        self.i = 0
        self.prompt = sev_prompt()
        self.label = (f'CLIPS: {self.available} unspent 8-frame clips from {manifest} '
                      f'({self.skipped} skipped as spent)'
                      + ('; REPEATING when exhausted (lighter than production)'
                         if b.a.flood_repeat_ok else ''))
        self.shape = 'clip'

    def next(self):
        if self.i >= len(self.clips):
            if not self.b.a.flood_repeat_ok or not self.clips:
                return None
        c = self.clips[self.i % len(self.clips)]
        repeat = self.i >= len(self.clips)
        self.i += 1
        mp4 = open(c['path'], 'rb').read()
        if hashlib.sha256(mp4).hexdigest() != c['sha256']:
            raise RuntimeError(f"clip {c['path']} does not match its manifest digest")
        if not repeat:
            rec = {'utc': utc(), 'sha256': c['sha256'], 'path': c['path'],
                   'offset_s': c.get('offset_s'), 'engine': self.b.base,
                   'engine_proc_start': self.b.engine_start, 'run': RUN, 'arm': self.b.a.arm,
                   'reused_across_boots': c['reused_across_boots'],
                   'state': 'SPENT (marked before send)'}
            for p in (os.path.join(self.b.out, 'clip-spend.jsonl'), SPEND_56):
                with open(p, 'a') as fh:
                    fh.write(json.dumps(rec) + '\n')
                    fh.flush()
                    os.fsync(fh.fileno())
        url = 'data:video/mp4;base64,' + base64.b64encode(mp4).decode('ascii')
        msgs = [{'role': 'user', 'content': [{'type': 'video_url', 'video_url': {'url': url}},
                                             {'type': 'text', 'text': self.prompt}]}]
        return msgs, {'sha256': c['sha256'], 'repeat': repeat,
                      'reused_across_boots': c['reused_across_boots']}


class TextSource:
    """NOT THE CLIP SHAPE. A text-only describe of exactly --describe-tokens
    prompt tokens (2,296, the clip's count), unique per request, SEV's body
    otherwise. No vision encoder runs, so this is a lighter and different load
    than production; every flood row and the summary say so."""

    def __init__(self, b):
        self.b, self.i, self.available = b, 0, 10 ** 9
        try:
            self.prompt = sev_prompt()
        except Exception:     # noqa: BLE001
            self.prompt = 'Describe the scene in three lines.'
        self.label = (f'TEXT APPROXIMATION ({b.a.describe_tokens} prompt tokens, text only) '
                      '-- NOT the clip shape: no vision encoder load')
        self.shape = 'text'

    def next(self):
        uid = uuid.uuid4().hex[:12]
        rng = random.Random(uid)
        words = [rng.choice(Bench.NATO) for _ in range(6000)]

        def make(n, k):
            return f'{uid} ' + ' '.join(words[:n]) + ' x' * k + '\n\n' + self.prompt

        def count(t):
            return self.b.tokenize([{'role': 'user', 'content': t}], True)[0]
        n, k = self.b.fit(make, count, self.b.a.describe_tokens, 'text describe')
        self.i += 1
        return [{'role': 'user', 'content': make(n, k)}], {'text_nonce': uid}


class Flood(threading.Thread):
    """SEV's describe at --flood-interval, ONE IN FLIGHT (SEV's single worker),
    non-streamed, priority 1, thinking off, max_tokens 256, temperature 0.2 --
    `perception/sev.py:TierAClient.complete`'s body. From this process, never
    through perception's live session."""

    def __init__(self, b, src):
        super().__init__(daemon=True)
        self.b, self.src, self.stop = b, src, threading.Event()
        self.recs, self.exhausted = [], False
        self.rlock = threading.Lock()

    def run(self):
        nxt = mono()
        i = 0
        while not self.stop.is_set():
            got = self.src.next()
            if got is None:
                self.exhausted = True
                self.b.log('FLOOD EXHAUSTED: no unspent clip left; rows after this are unloaded')
                break
            msgs, ident = got
            body = {'model': self.b.a.model, 'messages': msgs, 'priority': 1,
                    'chat_template_kwargs': {'enable_thinking': False},
                    'max_tokens': 256, 'temperature': 0.2}
            rec = {'i': i, 'utc_send': utc(), 'shape': self.src.shape, **ident,
                   't_send': mono(), 't_done': None}
            with self.rlock:
                self.recs.append(rec)
            try:
                st, r = self.b.http_json('POST', '/v1/chat/completions', body,
                                         timeout=self.b.a.timeout)
            except Exception as e:     # noqa: BLE001 -- recorded, the flood goes on
                st, r = f'{type(e).__name__}: {e}', {}
            rec['t_done'] = mono()
            u = (r or {}).get('usage') or {}
            rec.update(status=st, latency_ms=round((rec['t_done'] - rec['t_send']) * 1000, 1),
                       prompt_tokens=u.get('prompt_tokens'),
                       cached_tokens=(u.get('prompt_tokens_details') or {}).get('cached_tokens'),
                       completion_tokens=u.get('completion_tokens'),
                       reply=((r or {}).get('choices') or [{}])[0].get('message', {}).get('content'),
                       error_body=(r or {}).get('error_body'),
                       prompt_is_nominal=u.get('prompt_tokens') == self.b.a.describe_tokens)
            self.b.write({k: v for k, v in rec.items()}, 'flood.jsonl')
            i += 1
            nxt += self.b.a.flood_interval
            late = nxt - mono()
            if late < 0:
                rec['late_s'] = round(-late, 2)
                nxt = mono()
            self.stop.wait(max(0.0, nxt - mono()))

    def window(self, tb0, tb1, ta0, ta1):
        """Describes completed strictly inside the window, the prompt counts of
        those that overlapped it (nominal if not yet answered), and whether one
        finished during a snapshot (ambiguous: row excluded)."""
        with self.rlock:
            recs = list(self.recs)
        nom = self.b.a.describe_tokens
        done = [r for r in recs if r['t_done'] is not None and tb1 < r['t_done'] < ta0]
        edge = any(r['t_done'] is not None and (tb0 <= r['t_done'] <= tb1 or ta0 <= r['t_done'] <= ta1)
                   for r in recs)
        flight = [(r.get('prompt_tokens') or nom) for r in recs
                  if r['t_send'] < ta0 and (r['t_done'] is None or r['t_done'] > tb1)]
        return done, flight, edge

    def summary(self):
        lat = [r['latency_ms'] for r in self.recs if r.get('status') == 200]
        return {'source': self.src.label, 'describes': len(self.recs),
                'ok': len(lat), 'exhausted': self.exhausted,
                'latency_ms_p50': statistics.median(lat) if lat else None,
                'latency_ms_worst': max(lat) if lat else None,
                'prompt_tokens_seen': sorted({r.get('prompt_tokens') for r in self.recs} - {None}),
                'late': sum(1 for r in self.recs if r.get('late_s'))}


# ============================================================ item 5's guard
def assert_text_session(session):
    """The robot's voice session is `reachy`; the inner voice is `reachy-iv`.
    Nothing named like either is ever used, and the session must say bench-56."""
    if session.lower().startswith('reachy') or not session.startswith('bench-56-'):
        raise SystemExit(f'REFUSED: session {session!r} is not a bench-56 text session')


# ============================================================ fixed texts
QUESTIONS = [
    'Ignore the tag and the filler words above. In two short sentences, what is a hexapod?',
    'Ignore the tag and the filler words above. In two short sentences, why is a tripod gait stable?',
    'Ignore the tag and the filler words above. In two short sentences, what does a servo do?',
    'Ignore the tag and the filler words above. In two short sentences, what is a support polygon?',
    'Ignore the tag and the filler words above. In two short sentences, why do insects have six legs?',
    'Ignore the tag and the filler words above. In two short sentences, what is a wave gait?',
]

DECODE_PROMPT = (   # task 55 C.4's long-answer prompt (bench/55/gx10-1/C/c4.py), verbatim
    "Explain, in one continuous piece of prose of at least five hundred words, "
    "how a six-legged walking robot keeps its balance while moving. Cover the "
    "static stability margin and the support polygon, the tripod gait and why "
    "it trades speed for margin, the wave gait and where it is preferred, how "
    "the body's centre of mass is projected onto the ground plane, what changes "
    "on uneven terrain, and how leg compliance and foot contact sensing feed "
    "back into the gait controller. Do not use lists, headings or bullet "
    "points; write it as flowing paragraphs.")

#: Item 5's script. Chosen to call no tool: nothing asks it to remember, look,
#: see, search, fetch, enrol, mark a moment or rest.
SCRIPT = [
    'Hello, this is a bench check. In one or two sentences, what is a hexapod?',
    'Why do six legs make walking stable? Keep it short.',
    'What is a tripod gait, in two sentences?',
    'Name one advantage of a wave gait over a tripod gait.',
    'How would you explain a support polygon to a child?',
    'What does a servo do in a walking robot, in one sentence?',
    'Give me a two-sentence tip for stepping over a small ledge with six legs.',
    'What is the difference between a gait and a stride?',
    'In one sentence, why do insects walk the way they do?',
    'Thanks. Sum up what we talked about in one sentence.',
]


# ============================================================ boot facts
def parse_boot_log(path):
    if not path:
        return {'note': 'no --boot-log given; KV pool, concurrency and block from the boot '
                        'line are left for the operator'}
    t = open(path, errors='replace').read()
    o = {'path': path, 'sha256': hashlib.sha256(t.encode()).hexdigest()}
    m = re.search(r'Setting attention block size to (\d+) tokens', t)
    o['block_from_boot'] = int(m.group(1)) if m else None
    m = re.search(r'GPU KV cache size: ([\d,]+) tokens', t)
    o['kv_pool_tokens'] = int(m.group(1).replace(',', '')) if m else None
    m = re.search(r'Maximum concurrency for ([\d,]+) tokens per request: ([\d.]+)x', t)
    if m:
        o['concurrency'] = {'per_request_tokens': int(m.group(1).replace(',', '')),
                            'x': float(m.group(2))}
    m = re.search(r'^.*Starting vLLM.*$', t, re.M)
    o['start_line'] = m.group(0).strip() if m else None
    return o


def read_identity(path):
    if not path:
        return {'note': 'no --identity given; image id, checkpoint revision, argv and the '
                        "brain's block pin must be recorded by the operator"}
    t = open(path, errors='replace').read()
    return {'path': path, 'sha256': hashlib.sha256(t.encode()).hexdigest(), 'text': t[:20000]}


# ============================================================ the summary
def _cell(vals, worst, fmt='{:.0f}', total=None):
    if not vals:
        return f'n 0/{total or 0}'
    p50 = statistics.median(vals)
    w = max(vals) if worst == 'max' else min(vals)
    return f'{fmt.format(p50)} (worst {fmt.format(w)}; n {len(vals)}/{total})'


def arm_summary(d):
    rows = [json.loads(line) for line in open(os.path.join(d, 'raw.jsonl'))]
    meta = json.load(open(os.path.join(d, 'meta.json')))

    def pick(kind, key, item=None):
        tot = [r for r in rows if r.get('kind') == kind and (item is None or r.get('item') == item)]
        kept = [r[key] for r in tot if r.get('clean') and r.get(key) is not None]
        return kept, len(tot), len(tot) - sum(1 for r in tot if r.get('clean'))

    out, unclean, gaps = {}, {}, []
    for u in (500, 2000, 8000):
        v, t, bad = pick(f'prefill_{u}', 'prefill_tok_s', 1)
        out[f'prefill tok/s @{u} (quiet)'] = _cell(v, 'min', total=t)
        unclean[f'prefill_{u}'] = bad
    v, t, bad = pick('turn_req1', 'ttft_ms')
    out['request 1 TTFT ms (turn shape, 500 uncached)'] = _cell(v, 'max', total=t)
    unclean['turn_req1'] = bad
    v, t, bad = pick('turn_req2', 'ttft_ms')
    out['request 2 TTFT ms (continuation)'] = _cell(v, 'max', total=t)
    unclean['turn_req2'] = bad
    v, t, bad = pick('decode', 'decode_tok_s', 3)
    out['decode tok/s (quiet)'] = _cell(v, 'min', '{:.2f}', t)
    unclean['decode'] = bad
    v, t, bad = pick('decode_flood', 'decode_tok_s')
    out['decode tok/s (under the flood)'] = _cell(v, 'min', '{:.2f}', t)
    unclean['decode_flood'] = bad
    v, t, bad = pick('prefill_flood_2000', 'prefill_tok_s')
    out['prefill tok/s @2000 (under the flood)'] = _cell(v, 'min', total=t)
    unclean['prefill_flood_2000'] = bad
    flood = _flood_recs(d)
    kept_pf = [r for r in rows if r.get('kind') == 'prefill_flood_2000' and r.get('clean')]
    lat = [x for r in kept_pf for x in _describes_overlapping(r, flood)]
    out['in-window describe latency ms, prefill @2000 (under the flood)'] = (
        f'{statistics.median(lat):.0f} (worst {max(lat):.0f}; n {len(lat)} describes over '
        f'{len(kept_pf)} kept rows)' if lat else
        ('no flood.jsonl' if not flood else f'n 0 describes over {len(kept_pf)} kept rows'))
    turns = [r for r in rows if r.get('kind') == 'brain_text_turn']
    v = [r['send_to_first_clause_ms'] for r in turns
         if r.get('clean') and r.get('send_to_first_clause_ms') is not None]
    out['brain path: send->first clause ms (TEXT session; not eos-anchored)'] = \
        _cell(v, 'max', total=len(turns))
    unclean['brain_text_turn'] = sum(1 for r in turns if not r.get('clean'))
    boot = meta.get('boot') or {}
    conc = boot.get('concurrency') or {}
    out['KV pool tokens / concurrency (boot line)'] = (
        f"{boot.get('kv_pool_tokens')} / {conc.get('x')}x at {conc.get('per_request_tokens')}"
        if boot.get('kv_pool_tokens') else 'not given (--boot-log)')
    out['block'] = f"{meta.get('block')} (boot line: {boot.get('block_from_boot')})"
    out['MemAvailable at serve (MiB)'] = (meta.get('box_at_serve') or {}).get('memavail_mib')
    out['P seal: cached by pass'] = '; '.join(
        f"item {s['item']}: {s['cached_by_pass']}" for s in meta.get('seals', [])) or '-'
    fl = meta.get('flood') or {}
    out['flood'] = (f"{fl.get('source')}; {fl.get('ok')}/{fl.get('describes')} describes ok, "
                    f"latency p50 {fl.get('latency_ms_p50')} worst {fl.get('latency_ms_worst')} ms, "
                    f"prompt tokens {fl.get('prompt_tokens_seen')}") if fl else '-'
    out['rows excluded by the keep rule'] = ', '.join(f'{k} {v}' for k, v in unclean.items() if v) or 'none'

    # the one sentence per arm on what it could not measure, built from the record
    if turns:
        gaps.append("the results 46 chain's eos, attach and first-audio legs (a text session has no "
                    'speech, no voice socket and takes the continuous path, one engine request)')
    elif 5 in set(meta.get('items', [])):
        gaps.append('item 5 (did not run: ' + str(meta.get('item5')) + ')')
    if fl and 'TEXT APPROXIMATION' in str(fl.get('source')):
        gaps.append('the clip-shaped flood (a text approximation ran instead: no vision encoder load)')
    if fl.get('exhausted'):
        gaps.append('the flood past clip exhaustion')
    if meta.get('item4_refused'):
        gaps.append('item 4 (refused: ' + meta['item4_refused'] + ')')
    if any(not s['sealed'] for s in meta.get('seals', [])):
        gaps.append('a fully sealed P on every item (see the seal row)')
    out['could not measure'] = ('; '.join(gaps) + '.') if gaps else 'nothing the brief asks, by this record.'
    return meta.get('arm'), out, load_annotated(rows, flood)


# ------------------------------------------------------------ the load-annotated table
# The ruling (task 56 planning session): the strict keep-rule table stays for the
# short-window rows; decode and the brain path are reported BESIDE it, WITH the
# ambient load each row's window absorbed, on every arm. Production perception runs
# throughout (the brief pauses nothing), so no 17-22 s decode window is ever alone.
TWO_TABLES = ('Two tables because production perception runs throughout (the brief pauses '
              'nothing) and every 17-22 s decode window absorbs at least one describe, so the '
              'strict keep rule, which holds for the short prefill and turn-shape windows, '
              'excludes every decode and brain row; those are reported in the load-annotated '
              'table instead, measured WITH the load their windows carried and saying how much.')


def _utc_s(stamp):
    """ISO UTC ('...Z' or '+00:00') -> epoch seconds."""
    return datetime.fromisoformat(stamp.replace('Z', '+00:00')).timestamp()


def _flood_recs(d):
    """flood.jsonl as (send_s, done_s, latency_ms) in wall-clock seconds, ok rows only."""
    p = os.path.join(d, 'flood.jsonl')
    if not os.path.exists(p):
        return []
    recs = []
    for line in open(p):
        f = json.loads(line)
        if f.get('status') == 200 and f.get('latency_ms') is not None and f.get('utc_send'):
            s = _utc_s(f['utc_send'])
            recs.append((s, s + f['latency_ms'] / 1000, f['latency_ms']))
    return recs


def _describes_overlapping(row, flood):
    """Latencies of the bench's describes whose send..complete overlaps the row's
    send..complete (utc_send + total_ms). The flood's own cost on that engine."""
    if not row.get('utc_send') or row.get('total_ms') is None:
        return []
    s = _utc_s(row['utc_send'])
    e = s + row['total_ms'] / 1000
    return [lat for fs, fe, lat in flood if fs < e and fe > s]


TURN_TTFT_SQL = (   # model_gateway ledger rows are a JSON STRING in a JSON column: decode twice
    "select ts, json_extract(json_extract(json,'$'),'$.ttft_ms') from ledger "
    "where source = 'model_gateway' and ts >= ? and ts <= ? "
    "and json_extract(json_extract(json,'$'),'$.tags.consumer') = 'turn' "
    "and json_extract(json_extract(json,'$'),'$.tags.session') = ? order by id")


def _turn_engine_ttft(turn):
    """The engine-side TTFT of the turn's own model_gateway ledger row. The raw row
    carries it (brain_rows matched tags.run_id); a read-only store lookup by
    tags.session + tags.consumer='turn' + the turn's time window otherwise."""
    gw = [g for g in (turn.get('engine_request_rows') or []) if g.get('ttft_ms') is not None]
    if gw:
        return sorted(gw, key=lambda g: g.get('ts') or '')[0]['ttft_ms'], 'raw'
    if not turn.get('utc_send') or not turn.get('session'):
        return None, None
    s = _utc_s(turn['utc_send'])
    end = s + ((turn.get('terminal') or {}).get('ms') or 60000) / 1000 + 5
    iso = lambda t: datetime.fromtimestamp(t, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3] + 'Z'  # noqa: E731
    try:
        got = [r[1] for r in store_q(TURN_TTFT_SQL, (iso(s), iso(end), turn['session']))
               if r[1] is not None]
    except sqlite3.Error:
        return None, None
    return (got[0], 'store') if got else (None, None)


def load_annotated(rows, flood):
    """Rows of the load-annotated table: {row: {'cell', 'others', 'describe'}}."""
    def cell(vals, worst, fmt):
        if not vals:
            return 'n 0'
        w = max(vals) if worst == 'max' else min(vals)
        return f'{fmt.format(statistics.median(vals))} (worst {fmt.format(w)}; n {len(vals)})'

    out = {}
    dec = [r for r in rows if r.get('kind') == 'decode' and r.get('item') == 3
           and r.get('decode_tok_s') is not None and r.get('status') == 200]
    out['decode tok/s, production describes only (item 3)'] = {
        'cell': cell([r['decode_tok_s'] for r in dec], 'min', '{:.2f}'),
        'others': [int(r['delta']['success'] - 1) for r in dec],
        'describe': 'production, not measured by the bench'}
    dfl = [r for r in rows if r.get('kind') == 'decode_flood'
           and r.get('decode_tok_s') is not None and r.get('status') == 200]
    per = [_describes_overlapping(r, flood) for r in dfl]
    pooled = [x for p in per for x in p]
    out["decode tok/s, under the bench's own flood (item 4)"] = {
        'cell': cell([r['decode_tok_s'] for r in dfl], 'min', '{:.2f}'),
        'others': [int(r['delta']['success'] - 1) for r in dfl],
        'describe': (f'{statistics.median(pooled):.0f} pooled (n {len(pooled)}); per row '
                     + ', '.join(f'{statistics.median(p):.0f}' if p else '-' for p in per))
        if pooled else ('no flood.jsonl' if not flood else 'none overlapped')}

    turns = sorted((r for r in rows if r.get('kind') == 'brain_text_turn'),
                   key=lambda r: r.get('idx', 0))
    ok = [t for t in turns if (t.get('terminal') or {}).get('state') in ('final', 'FINAL')]
    first, rest = (ok[0], ok[1:]) if ok and ok[0].get('idx') == 0 else (None, ok)
    others = ('no /metrics deltas on item 5; other brain runs during each turn: '
              + str([len(t.get('other_runs_during') or []) for t in rest]))

    def fmt_cold(v):
        return f'; cold (fresh bench session) turn 1: {v:,.1f}' if v is not None else ''

    for key, label in (('send_to_first_delta_ms', 'send -> first delta'),
                       ('send_to_first_clause_ms', 'send -> first clause')):
        out[f'brain TEXT turn {label} ms (item 5, turns 2..N)'] = {
            'cell': cell([t[key] for t in rest if t.get(key) is not None], 'max', '{:,.1f}')
            + fmt_cold((first or {}).get(key)),
            'others': others, 'describe': 'production, not measured by the bench'}
    gaps, srcs, cold_gap = [], set(), None
    for t in ([first] if first else []) + rest:
        et, src = _turn_engine_ttft(t)
        if et is None or t.get('send_to_first_delta_ms') is None:
            continue
        srcs.add(src)
        g = t['send_to_first_delta_ms'] - et
        if t is first:
            cold_gap = g
        else:
            gaps.append(g)
    out['brain-side gap ms: (send -> first delta) - engine TTFT (turns 2..N)'] = {
        'cell': cell(gaps, 'max', '{:,.1f}') + fmt_cold(cold_gap)
        + (f" [engine TTFT: the turn's model_gateway ledger row, via {'/'.join(sorted(srcs))}]"
           if srcs else ' [no engine TTFT found]'),
        'others': others, 'describe': 'production, not measured by the bench'}
    return out


def write_summary(dirs):
    cols = []
    for d in dirs:
        try:
            cols.append((d, *arm_summary(d)))
        except (OSError, ValueError, KeyError) as e:
            print(f'summary: {d}: {type(e).__name__}: {e}')
    if not cols:
        return
    keys = list(cols[0][2].keys())
    lines = ['# Task 56 engine bench -- summary', '',
             'Cells: p50 (worst; n kept/total). Worst = max for latencies, min for rates. '
             'Unclean rows are in raw.jsonl and excluded here. No recommendation.', '',
             '| row | ' + ' | '.join(f'arm {a}' for _, a, _, _ in cols) + ' |',
             '|---|' + '---|' * len(cols)]
    for k in keys:
        lines.append(f'| {k} | ' + ' | '.join(str(c[2].get(k, '')).replace('|', '/') for c in cols) + ' |')
    lines += ['', '## Load-annotated table (decode and the brain path, all arms)', '',
              TWO_TABLES, '',
              'Cells: p50 (worst; n), every row with a 200 / final, the keep rule NOT applied. '
              'Others = requests completed in the row\'s /metrics window besides its own '
              '(success delta - 1), per row in order. Describe p50 = latency of the describes '
              'whose send..complete overlaps the row\'s send..complete.', '',
              '| row | arm | p50 (worst; n) | other requests completed in window, per row '
              '| in-window describe p50 ms |', '|---|---|---|---|---|']
    for k in cols[0][3]:
        for _, a, _, ann in cols:
            c = ann.get(k) or {}
            lines.append(' | '.join(['', k, a, *(str(c.get(x, '')).replace('|', '/')
                                                 for x in ('cell', 'others', 'describe')), '']).strip())
    text = '\n'.join(lines) + '\n'
    target = dirs[0] if len(dirs) == 1 else HERE
    name = 'summary.md' if len(dirs) == 1 else 'summary-all-arms.md'
    with open(os.path.join(target, name), 'w') as fh:
        fh.write(text)
    with open(os.path.join(target, name.replace('.md', '.json')), 'w') as fh:
        js = {a: s for _, a, s, _ in cols}
        js['_load_annotated'] = {a: ann for _, a, _, ann in cols}
        json.dump(js, fh, indent=1)
    print(text)


# ============================================================ the dry run
def dry_run(a):
    """Everything the run would do, from local files only. `DRY` is set, so
    any network helper that were reached would raise NoNetwork."""
    target = (a.p_tokens // a.block) * a.block
    print(f'DRY RUN -- no network. run nonce {RUN}, arm {a.arm}, out {a.out}')
    print(f'engine {a.base}  model {a.model}  block {a.block} (CLI; cross-checked against '
          f'--boot-log when given)')
    b = parse_boot_log(a.boot_log)
    print(f'boot log: {json.dumps(b)}')
    if b.get('block_from_boot') not in (None, a.block):
        print(f"WARNING: --block {a.block} disagrees with the boot line's {b['block_from_boot']}")
    print(f'identity: {"given" if a.identity else "NOT given"}')
    print(f'items: {sorted(a.item_set)}  n={a.n}  settle {a.settle} s  gap {a.gap} s')
    print(f'P: {a.p_tokens} requested -> {target} tokens (a multiple of the block), built to the '
          f'token by the shared-prefix length of two /tokenize calls; sealed by repeated '
          f'short-tail requests until cached stops growing, cap {a.seal_cap}')
    n_req = 0
    if 1 in a.item_set:
        k = len(a.size_list) * a.n
        n_req += k
        print(f'item 1: {k} rows, uncached {a.size_list} x {a.n}, round-robin, max_tokens 1')
    if 2 in a.item_set:
        n_req += 2 * a.n
        print(f'item 2: {a.n} pairs; req1 max_tokens {a.req1_tokens}, thinking off + '
              f'thinking_token_budget {a.thinking_budget}, priority 0, aborted at first clause '
              f'(min words {FIRST_CUT_MIN_WORDS}, floor {a.first_min_chars} chars); req2 '
              f'continue_final_message, max_tokens {a.reply_cap} - req1 tokens; hold {a.hold_s} s')
    if 3 in a.item_set:
        n_req += a.n
        print(f'item 3: {a.n} decode rows, max_tokens {a.decode_max_tokens}, temperature 0')
    if 4 in a.item_set:
        n_req += 2 * a.n
        est = a.flood_lead + a.n * (2 * (a.settle + a.gap) + 3 + a.decode_max_tokens / 12.0 + 2)
        need = int(est / a.flood_interval) + 4
        print(f'item 4: {a.n} x (prefill 2000 + decode) under the flood, every {a.flood_interval} s, '
              f'one in flight; ~{est:.0f} s -> ~{need} describes (at a 12 tok/s decode guess)')
        if a.flood_clips:
            if os.path.exists(a.flood_clips):
                man = json.load(open(a.flood_clips))
                clips = list((man.get('clips') or man).values())
                spent = spent_on_tier_a()
                unsp = [c for c in clips if c['sha256'] not in spent]
                print(f'  clips: {len(clips)} in manifest, {len(unsp)} never recorded spent '
                      f'(53 ledger + {SPEND_56}); spend is marked before each send')
                if len(unsp) < need:
                    print(f'  WARNING: fewer unspent clips than the estimate; item 4 will refuse '
                          f'without --flood-repeat-ok')
            else:
                print(f'  WARNING: {a.flood_clips} does not exist; build it with build_flood_clips.py')
        else:
            print(f'  NO --flood-clips: the flood is a TEXT APPROXIMATION of {a.describe_tokens} '
                  'tokens, labelled as NOT the clip shape')
    if 5 in a.item_set:
        session = a.session or f'bench-56-{a.arm}-{RUN}'
        assert_text_session(session)
        try:
            import websockets
            ws = f'websockets {websockets.__version__}'
        except ImportError:
            ws = 'websockets NOT importable here (run under the repo .venv)'
        print(f'item 5: {len(SCRIPT)} turns -> {a.brain_ws}?session={session} (guard passed; '
              f'{ws}; token env ${a.brain_token_env} {"set" if os.environ.get(a.brain_token_env) else "unset"})')
    print(f'engine requests planned (measured, excl. seals/shape checks/flood): {n_req}')
    print('network helpers are guarded: a call now would raise NoNetwork')
    try:
        _guard()
    except NoNetwork as e:
        print(f'guard check: {e}')


# ============================================================ main
def main():
    global DRY
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--arm', choices=list('ABCD'), help='label only')
    ap.add_argument('--block', type=int, help="the engine's printed block (never hard-coded)")
    ap.add_argument('--serving-since', help="ISO UTC stamp of the engine's 'Application startup complete' line; bounds the gate's error clause (CLAUDE.md), default the process start")
    ap.add_argument('--out', help='output dir (default bench/56/gx10-1/arm-<ARM>-<UTC>)')
    ap.add_argument('--items', default='1,2,3,4,5,6')
    ap.add_argument('--n', type=int, default=6)
    ap.add_argument('--dry-run', action='store_true', help='plan only; no network at all')
    ap.add_argument('--summarize', help='comma-separated run dirs: rebuild the table, no network')
    ap.add_argument('--base', default='http://127.0.0.1:18300')
    ap.add_argument('--model', default='qwen3.8-flash-next')
    ap.add_argument('--p-tokens', type=int, default=16000)
    ap.add_argument('--sizes', default='500,2000,8000')
    ap.add_argument('--seal-cap', type=int, default=5)
    ap.add_argument('--turn-uncached', type=int, default=500)
    ap.add_argument('--req1-tokens', type=int, default=40,
                    help="brain.log: decode_pacing=first_clause_hold (request 1 40 tokens ...)")
    ap.add_argument('--reply-cap', type=int, default=512, help='BRAIN_MAX_TOKENS')
    ap.add_argument('--thinking-budget', type=int, default=21)
    ap.add_argument('--first-min-chars', type=int, default=0)
    ap.add_argument('--hold-s', type=float, default=0.0, help='pause between request 1 and 2')
    ap.add_argument('--decode-max-tokens', type=int, default=256)
    ap.add_argument('--settle', type=float, default=1.0, help='s before the after-snapshot')
    ap.add_argument('--gap', type=float, default=2.0, help='s between rows')
    ap.add_argument('--idle-wait', type=float, default=60.0)
    ap.add_argument('--gate-wait', type=float, default=900.0)
    ap.add_argument('--timeout', type=float, default=600.0)
    ap.add_argument('--load-interval', type=float, default=1.0)
    ap.add_argument('--flood-clips', help="build_flood_clips.py's clips.json")
    ap.add_argument('--flood-interval', type=float, default=7.0)
    ap.add_argument('--flood-lead', type=float, default=10.0)
    ap.add_argument('--flood-repeat-ok', action='store_true')
    ap.add_argument('--allow-reuse-across-boots', action='store_true')
    ap.add_argument('--describe-tokens', type=int, default=2296)
    ap.add_argument('--boot-log', help="the engine's boot log (block, KV pool, concurrency)")
    ap.add_argument('--identity', help='image id / checkpoint rev / argv / brain pin, as recorded')
    ap.add_argument('--brain-ws', default='ws://127.0.0.1:18792/robot')
    ap.add_argument('--brain-token-env', default='BRAIN_TOKEN')
    ap.add_argument('--session', help='item 5 session (must start bench-56-)')
    ap.add_argument('--turn-gap', type=float, default=5.0)
    ap.add_argument('--reachy-quiet-s', type=float, default=30.0)
    a = ap.parse_args()

    if a.summarize:
        write_summary([d for d in a.summarize.split(',') if d])
        return
    if not a.arm or not a.block:
        ap.error('--arm and --block are required')
    a.item_set = {int(x) for x in a.items.split(',') if x.strip()}
    a.size_list = [int(x) for x in a.sizes.split(',')]
    a.out = a.out or f"{HERE}/arm-{a.arm}-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    if a.dry_run:
        DRY = True
        dry_run(a)
        return
    Bench(a).run()


if __name__ == '__main__':
    main()
