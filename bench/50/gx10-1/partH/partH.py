#!/usr/bin/env python3
"""Task 50 Part H step 3 -- does the render-server design move the collision,
or only relocate it?

=======================================================================
WHAT THIS MEASURES AND WHY
=======================================================================
Task 50 established that a clip describe collides with a voice turn inside the
vLLM FRONTEND process, whose multimodal preprocessing runs on a hardcoded
single-worker executor (renderers/base.py:90), and that even a forceful abort
still leaves a voice probe at 2.788 s absolute worst (Part G,
bench/50/gx10-1/partC/abortC5.py).

The proposed fix moves preprocessing to a render server on gx10-2.  gx10-1's
engine then receives PRE-RENDERED token_ids + features at /inference/v1/generate
-- a route confirmed live on http://127.0.0.1:18300.

THE RISK THIS BENCH EXISTS TO FIND.  That handler base64- and msgpack-decodes
the payload INLINE ON THE ENGINE'S EVENT LOOP.  Read, not assumed, from the
live container's own copy
(/usr/local/lib/python3.12/dist-packages/vllm/entrypoints/scale_out/
token_in_token_out/serving.py:177-183):

    if features.kwargs_data is not None:
        for modality, items in features.kwargs_data.items():
            mm_kwargs[modality] = [
                decode_mm_kwargs_item(item) if item is not None else None
                for item in items
            ]

No make_async, no run_in_executor, no thread.  decode_mm_kwargs_item is
pybase64.b64decode + MsgpackDecoder.decode (token_in_token_out/mm_serde.py:
25-27).  It runs after FastAPI has already parsed a ~33 MB JSON body on that
same loop.  That work is UN-ABORTABLE and blocks the WHOLE loop -- not one
worker thread, as in the frontend case.  So the front-end collision may simply
have been replaced by an event-loop collision, and this bench must MEASURE
that rather than assume it away.

=======================================================================
THE KEEP RULE -- STATED BEFORE THE RUN, APPLIED IDENTICALLY TO EVERY ARM
=======================================================================
Part G was damaged by a base arm whose keep rule was withheld while the arms
compared against it had theirs applied.  That must not recur.  There is ONE
rule here and R0 is not exempt from any clause of it:

  (K1) GATE CLEAR.  Zero rows in `turns` for session_id='reachy' in the last
       5 minutes, checked immediately before the row's first request.
  (K2) IDLE BEFORE.  vllm:num_requests_running == 0 AND
       vllm:num_requests_waiting == 0, sampled immediately before the row's
       first send.
  (K3) NO MM-CACHE HIT.  vllm:mm_cache_hits delta over the row == 0.  A hit
       means preprocessing was skipped and the row is not measuring the thing.
  (K4) NO THIRD PARTY.  vllm:time_to_first_token_seconds_count delta over the
       row == the number of requests THE ROW ITSELF SENT (R0: 1; R1/R2: 2).
       Nobody else produced a first token while our row was in flight.
  (K5) NO ERROR.  Every request of the row returned HTTP 200 and produced a
       usage block.

K4 is the only clause whose numeric target differs between arms, and it
differs only because the arms send a different NUMBER of requests.  The rule
is the same rule.  Every row is written out with keep=true/false and the list
of clauses it failed, so a dropped row is visible rather than absent.

=======================================================================
THE REPEAT-PAYLOAD CAVEAT -- STATED BEFORE THE RUN
=======================================================================
Identical token_ids HIT THE PREFIX CACHE.  The engine runs with
--enable-prefix-caching.  So on the second and later POST of the same payload,
the prompt is not prefilled again and:

  *** A REPEAT'S TTFT IS NOT THE PRODUCTION NUMBER.  ONLY THE DECODE COST IS. ***

Do not let a warm TTFT be read as the design's latency.  Every row records
vllm:prefix_cache_hits / _queries deltas and a `first_post_of_payload` flag so
a cold row can be told from a warm one without inference.  With --reps 1 (the
default) every payload is POSTed once per probe offset, i.e. the FIRST offset
is cold and the other two are warm BY CONSTRUCTION -- that is a property of
the design of this bench, not a discovery, and the offsets must therefore be
compared within a payload only on the probe's latency, never on the generate's
own TTFT.

What is NOT affected by the prefix cache, and is the number this bench is
actually for: the probe's latency while the engine's event loop is decoding a
~33 MB body.  That decode happens on EVERY post, cache hit or not -- it runs
before the engine sees the request at all.

=======================================================================
R3 -- THE EQUALITY CHECK, AND WHAT IT COSTS
=======================================================================
R3 renders one clip on OUR OWN live render route
(POST http://127.0.0.1:18300/v1/chat/completions/render, live and confirmed in
the running engine's /openapi.json) and compares token_ids and the blob
sha256 for equality against gx10-2's payload for the same clip.

*** THIS COSTS ONE FRONT-END RENDER OF ABOUT 1.4 s ON THE LIVE ENGINE. ***
It is the same single-worker preprocessing the whole task is about, run on
purpose, once.  It is announced and gated exactly like any other engine work
here: K1's turns gate is checked immediately before it, and it runs at
verified idle.  It is ONE render, not one per clip.

blob_sha256's definition is in lib50h.py and is deliberately explicit about
the kwargs_data == null case, so a metadata-only render cannot compare equal
to another metadata-only render's tensors by default.

=======================================================================
R1 CROSS-CHECK -- A FREE EQUALITY
=======================================================================
The six f8 clips are byte-identical to what task 50's arms (7)/(8) sent
(verified against bench/50/gx10-1/partD/cold_clips.json), and those arms
recorded prompt_tokens: 2,296.  So R1's f8 rows should show 2,296.  The
harness ASSERTS it per row and reports it as an equality -- it is a free check
that the render path produced the SAME PROMPT the direct path did.  A mismatch
is reported loudly and does not stop the run, because the number is the
finding.

=======================================================================
PAYLOAD PLACEMENT
=======================================================================
Payloads are expected in /dev/shm (tmpfs -- never enters the page cache).  Any
payload read from a real filesystem is posix_fadvise(POSIX_FADV_DONTNEED)'d
immediately after reading (lib50h.read_and_drop).  /proc/meminfo Buffers+Cached
is recorded before and after the WHOLE run: this box has ~13.5 GB MemAvailable
and the page cache holds an n-gram table that matters.

=======================================================================
THE PROBE
=======================================================================
Task 49 Part D's probe, verbatim in shape, same as Part C/G used
(bench/50/gx10-1/partC/abortC5.py): the stable bench prefix from
bench/46/gx10-1/prompt.json + a distinct tail per call, the nine real tool
specs, priority 0, thinking off, max_tokens 512, thinking_token_budget 21,
streaming, send -> first delta.  Same ruler as Part D's and Part G's numbers.

usage:
  partH.py --payloads /dev/shm/t50h --out partH-run.json            # real run
  partH.py --dry --payloads /dev/shm/t50h-dry --out dry/dry.json    # dry run
  partH.py --r3-only --r3-request REQ.json --r3-payload PAY.json --out r3.json
"""
import argparse, hashlib, json, os, re, sys, threading, time, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import lib50h as L

BASE_HOST, BASE_PORT = '127.0.0.1', 18300
MODEL = 'qwen3.8-flash-next'
P46 = '/home/ryan/Repos/Hexapod/bench/46/gx10-1/prompt.json'
OFFSETS_MS = [0, 20, 50]
DRY = False      # set from --dry; only ever relaxes MESSAGES, never the keep rule
# THE TWO PROMPT-TOKEN EQUALITIES.  Both are free checks that the render path
# produced the SAME PROMPT the direct path did.
#   f8 = 2,296 -- task 50 arms (7)/(8) recorded it on the DIRECT path, on the
#        six clips that are byte-identical to these (partD/cold_clips.json).
#        gx10-2's render side independently reports 2,296 token_ids in all six
#        f8 payloads, from a different build.
#   f5 = 1,778 -- measured on Tier A at five frames (partC/framesC.json, n=16);
#        gx10-2's render side independently reports 1,778 in all six f5
#        payloads.
# *** A MATCHING COUNT IS NOT AN ID MATCH. ***  These two assertions check the
# COUNT only.  The ids themselves and the feature blob are R3's job, and R3 is
# the check that licenses the phrase "the same work" -- see the deliberate
# failure kept in partH/dry/r3-blobfail.json, where token_ids_len and
# token_ids_sha256 were both EQUAL and only the blob differed.
EXPECTED_PROMPT_TOKENS = {8: 2296, 5: 1778}
F8_EXPECTED_PROMPT_TOKENS = 2296

SPEC = json.load(open(P46))
TOOLS = SPEC['tools']
assert len(TOOLS) == 9, 'probe must carry the nine real tool specs'


def probe_body(tail):
    return {'model': MODEL,
            'messages': [{'role': 'system', 'content': SPEC['prefix']},
                         {'role': 'user', 'content': tail}],
            'priority': 0, 'chat_template_kwargs': {'enable_thinking': False},
            'max_tokens': 512, 'thinking_token_budget': 21, 'tools': TOOLS,
            'stream': True,
            'stream_options': {'include_usage': True, 'continuous_usage_stats': True}}


# The ONLY mutations made to a served payload before it goes on the wire.
# Listed in every row so "byte-identical apart from X" is a fact, not a claim.
GEN_MUTATIONS = [
    'request_id: fresh per POST (reposting one request_id would collide)',
    'stream: true  (a non-streaming reply makes first-byte == generation-done, '
    'which would measure nothing)',
    'stream_options: {include_usage, continuous_usage_stats}',
    'priority: 1   (production clip priority; task 50 arms (7)/(8) used 1)',
]

# HOW the mutation is applied: the served payload's BYTES are kept exactly and
# a suffix is spliced in before the closing brace, so the wire body is
# literally `payload[:-1] + SUFFIX`.  Reasons, in order of weight:
#   1. It is byte-identical to the served payload by construction, rather than
#      by a claim about json.dumps round-tripping a 33 MB object.
#   2. json.loads + deepcopy + json.dumps of a ~33 MB payload costs ~1 s of
#      client CPU per row and hundreds of MB resident across 12 payloads, on a
#      box with ~13.5 GB MemAvailable.  None of that is measurement.
# It relies on ONE property: DUPLICATE JSON KEYS RESOLVE LAST-WINS, so our
# suffix beats the served payload's own request_id / stream / priority.  That
# is NOT assumed -- every generate row checks that the engine echoed OUR
# request_id back (serving.py:120 builds the response id as
# "generate-tokens-" + request.request_id) and records
# request_id_echo_ok.  If that flag is ever False the splice did not win and
# the row is not what it says it is.
GEN_SUFFIX_NOTE = 'wire body == served_payload_bytes[:-1] + suffix (last-wins duplicate keys)'


# =====================================================================
# THE TRIPWIRE.  ADDED 2026-09-19T23:2xZ, AFTER THIS HARNESS KILLED THE
# LIVE ENGINE.  DO NOT REMOVE IT TO "GET THE RUN TO GO".
#
# At 23:21:06Z the first 33,439,908 B f8 payload POSTed to
# /inference/v1/generate took EngineCore down with:
#
#   vllm/model_executor/models/utils.py:657 _merge_multimodal_embeddings
#     inputs_embeds[is_multimodal] = mm_embeds_flat.to(dtype=input_dtype)
#   RuntimeError: shape mismatch: value tensor of shape [444, 2560] cannot be
#                 broadcast to indexing result of shape [476, 2560]
#
# The API server shut down, the container (Up 40 hours) restarted, ~10 min of
# model reload followed, and the voice probe co-scheduled in that same engine
# step was killed with it.
#
# WHY: the wire protocol DROPS Qwen-VL's sparse placeholder mask, and the
# protocol file says so itself --
#   vllm/entrypoints/scale_out/token_in_token_out/protocol.py,
#   class PlaceholderRangeInfo:
#       offset: int
#       length: int
#       # TODO: add ``is_embed: list[bool] | None`` once the /generate side
#       #   consumes features -- some models (e.g. Qwen-VL) use sparse
#       #   placeholder masks that cannot be recomputed from offset+length
#       #   alone.
# and serving.py:167-176 rebuilds the range from offset+length only.  Our f8
# payload marks 2,072 positions multimodal and supplies 2,040 embedding rows;
# the 32 non-embed separator tokens inside the span are exactly what the
# dropped mask encodes, and the whole 32-row deficit lands in one prefill
# chunk -> 476 vs 444.
#
# The dry run could NOT have caught this: a 32x32 PNG's span (offset=4,
# length=64) is DENSE -- 64 positions, 64 rows -- and generated cleanly.  Only
# a VIDEO span carries the sparse mask.  A dry-run payload must exercise the
# same MODALITY as the real one, not merely the same route.
#
# This guard refuses to send any features payload whose placeholder ranges
# carry no is_embed, on the build that cannot reconstruct it.  When a build
# arrives that carries is_embed on the wire, the key will be present and the
# guard passes on its own -- there is nothing to edit.
# =====================================================================
UNSAFE_OVERRIDE_ENV = 'PARTH_I_HAVE_READ_THE_TRIPWIRE'


def preflight_features(path, obj):
    """Return a list of reasons this payload must NOT be POSTed. Empty = safe."""
    bad = []
    fe = obj.get('features')
    if not fe:
        return bad                       # no features -> not this failure mode
    for mod, ranges in (fe.get('mm_placeholders') or {}).items():
        for r in ranges:
            if 'is_embed' not in r or r.get('is_embed') is None:
                bad.append('%s placeholder offset=%s length=%s carries no is_embed mask '
                           '-- serving.py:167-176 will mark %s positions multimodal and '
                           'the model will supply fewer embedding rows -> fatal '
                           '_merge_multimodal_embeddings shape mismatch, engine down'
                           % (mod, r.get('offset'), r.get('length'), r.get('length')))
    return bad


def splice_generate_body(payload_bytes, tag):
    # find the closing brace without copying 33 MB to strip whitespace
    end = len(payload_bytes)
    while end > 0 and payload_bytes[end - 1:end] in (b' ', b'\n', b'\r', b'\t'):
        end -= 1
    if payload_bytes[end - 1:end] != b'}':
        raise ValueError('payload does not end in } -- refusing to splice blindly')
    rid = 'partH-%s-%s' % (tag, uuid.uuid4().hex[:8])
    suffix = (',"request_id":"%s","stream":true,"stream_options":'
              '{"include_usage":true,"continuous_usage_stats":true},"priority":1}' % rid)
    return payload_bytes[:end - 1] + suffix.encode(), rid, suffix


def interleave(lists):
    """Spread every arm evenly through the one window, so engine drift cannot
    land on a single arm.  The baseline is NOT a separate session."""
    idx = [0] * len(lists)
    total = sum(len(x) for x in lists)
    out = []
    for _ in range(total):
        best = None
        for j, l in enumerate(lists):
            if idx[j] >= len(l):
                continue
            frac = idx[j] / len(l)
            if best is None or frac < best[0] - 1e-12:
                best = (frac, j)
        j = best[1]
        out.append(lists[j][idx[j]])
        idx[j] += 1
    return out


def discover(payload_dir):
    """Bucket the served payloads by the frame count in their filename.

    ONLY `*.payload.json` is taken.  That is the exact name gx10-2's
    render_clips.py writes ("%s.payload.json" % splitext(clip)[0]), and the
    restriction means a request body, a deliberately-corrupted twin or any
    other .json sitting beside the payloads cannot be POSTed as a payload by
    accident.  The dry run keeps those in an aux/ subdirectory for the same
    reason.
    """
    out = {}
    for f in sorted(os.listdir(payload_dir)):
        if not f.endswith('.payload.json'):
            continue
        m = re.search(r'[-_.]f(\d+)\b', f)
        n = int(m.group(1)) if m else None
        out.setdefault(n, []).append(os.path.join(payload_dir, f))
    return out


class Probe(threading.Thread):
    """The voice probe, fired at a fixed offset after the POST BEGINS."""
    def __init__(self, tail, t_ref, fire_at_mono):
        super().__init__(daemon=True)
        self.body = json.dumps(probe_body(tail)).encode()
        self.t_ref = t_ref
        self.fire_at = fire_at_mono
        self.res = None
        self.actual_off_ms = None

    def run(self):
        while True:
            d = self.fire_at - time.monotonic()
            if d <= 0:
                break
            time.sleep(d / 2 if d > 0.002 else 0)
        self.actual_off_ms = (time.monotonic() - self.t_ref) * 1000.0
        self.res = L.post(BASE_HOST, BASE_PORT, '/v1/chat/completions', self.body,
                          self.t_ref, timeout=300.0, stop_after_first_content=True)


def evaluate_keep(row, n_requests):
    """THE keep rule.  One rule, every arm, every clause."""
    fails = []
    if not row.get('gate_clear'):
        fails.append('K1 gate')
    if not row.get('idle_before'):
        fails.append('K2 idle_before')
    if row.get('mm_hits_d') != 0:
        fails.append('K3 mm_hits_d=%s' % row.get('mm_hits_d'))
    if row.get('engine_ttft_n_d') != n_requests:
        fails.append('K4 engine_ttft_n_d=%s want %d' % (row.get('engine_ttft_n_d'), n_requests))
    for name in ('probe', 'generate'):
        r = row.get(name)
        if r is None:
            continue
        if r.get('status') != 200 or r.get('error') or not r.get('usage'):
            fails.append('K5 %s status=%s err=%s usage=%s'
                         % (name, r.get('status'), r.get('error'), bool(r.get('usage'))))
    row['keep'] = not fails
    row['keep_fails'] = fails
    return row['keep']


def run_row(arm, i, tail, payload_path=None, offset_ms=None, payload_cache=None,
            first_post_of_payload=False, verbose=True, frames=None):
    gate_rec = L.gate(5, '%s#%d' % (arm, i))
    ok_idle, m0 = L.wait_idle()
    t_ref = time.monotonic()
    row = {'arm': arm, 'i': i, 't': L.utc_ms(), 'gate': gate_rec, 'gate_clear': True,
           'idle_before': bool(ok_idle and m0.get('run') == 0 and m0.get('wait') == 0),
           'metrics_before': m0, 'probe_offset_ms': offset_ms,
           'payload': os.path.basename(payload_path) if payload_path else None,
           'first_post_of_payload': first_post_of_payload}

    if arm == 'R0':
        row['generate'] = None
        row['probe'] = L.post(BASE_HOST, BASE_PORT, '/v1/chat/completions',
                              json.dumps(probe_body(tail)).encode(), t_ref,
                              timeout=300.0, stop_after_first_content=True)
        n_req = 1
    else:
        meta = payload_cache[payload_path]
        tag = '%s-%d' % (os.path.basename(payload_path).split('.')[0], i)
        # read fresh from /dev/shm (tmpfs: a memcpy, not a disk read, and never
        # a page-cache fill), so no payload is held resident between rows
        gbody, rid, suffix = splice_generate_body(L.read_and_drop(payload_path), tag)
        row['payload_meta'] = meta
        row['generate_body_bytes'] = len(gbody)
        row['generate_request_id'] = rid
        row['generate_mutations'] = GEN_MUTATIONS
        row['generate_suffix'] = suffix
        row['generate_suffix_note'] = GEN_SUFFIX_NOTE
        # the probe is scheduled relative to the moment the POST BEGINS
        t_post_begin = time.monotonic() + 0.050          # scheduling head-room
        pr = Probe(tail, t_ref, t_post_begin + offset_ms / 1000.0)
        pr.start()
        while time.monotonic() < t_post_begin:
            time.sleep(0.0005)
        row['generate'] = L.post(BASE_HOST, BASE_PORT, '/inference/v1/generate',
                                 gbody, t_ref, timeout=600.0)
        pr.join(timeout=600)
        row['probe'] = pr.res
        echo = (row['generate'] or {}).get('resp_id')
        row['generate_resp_id'] = echo
        row['request_id_echo_ok'] = bool(echo and rid in echo)
        row['probe_fired_at_ms_after_ref'] = pr.actual_off_ms
        if row['probe'] and row['generate']:
            row['probe_minus_post_begin_ms'] = round(
                (row['probe']['send_begin_off'] - row['generate']['send_begin_off']) * 1000.0, 3)
        n_req = 2

    m1 = L.metrics()
    row['metrics_after'] = m1
    row['mm_hits_d'] = (m1.get('mmh', 0) - m0.get('mmh', 0)) if m0 else None
    row['mm_queries_d'] = (m1.get('mmq', 0) - m0.get('mmq', 0)) if m0 else None
    row['prefix_hits_d'] = (m1.get('pfh', 0) - m0.get('pfh', 0)) if m0 else None
    row['prefix_queries_d'] = (m1.get('pfq', 0) - m0.get('pfq', 0)) if m0 else None
    row['engine_ttft_n_d'] = (m1.get('ttft_n', 0) - m0.get('ttft_n', 0)) if m0 else None
    evaluate_keep(row, n_req)

    if arm in ('R1', 'R2') and row.get('generate'):
        g = row['generate']
        pt = g.get('prompt_tokens')
        want = EXPECTED_PROMPT_TOKENS.get(frames if frames in EXPECTED_PROMPT_TOKENS
                                          else (8 if arm == 'R1' else 5))
        row['prompt_tokens_expected'] = want
        row['prompt_tokens_equality'] = (pt == want)
        row['f8_prompt_tokens_equality'] = row['prompt_tokens_equality'] if arm == 'R1' else None
        # the prefix cache, made visible rather than inferred
        row['generate_cached_tokens'] = ((g.get('usage') or {})
                                         .get('prompt_tokens_details') or {}).get('cached_tokens')
        if pt is not None and pt != want:
            print('  *** prompt_tokens EQUALITY %s: got %s, expected %s (%s) ***'
                  % ('FAILED' if not DRY else 'fired (EXPECTED in the dry run -- the dry '
                     'payload is a 32x32 PNG, not a clip; this proves the assert is not '
                     'dead code)', pt, want, arm), flush=True)

    if verbose:
        p = row.get('probe') or {}
        g = row.get('generate') or {}
        print('  %-3s #%-3d %-26s off=%-4s probe fb=%-8s ttft=%-8s | gen fb=%-8s '
              'tok=%-6s chunks=%-4s | keep=%s %s'
              % (arm, i, (row['payload'] or '-')[:26], offset_ms,
                 _f(p.get('send_first_byte_s')), _f(p.get('ttft_s')),
                 _f(g.get('send_first_byte_s')), g.get('prompt_tokens'),
                 g.get('n_chunks'), row['keep'], ','.join(row['keep_fails'])), flush=True)
    return row


def _f(x):
    return '%.3f' % x if isinstance(x, (int, float)) else str(x)


# ------------------------------------------------------------------- R3
def r3(req_path, pay_path, out_dir, label='R3'):
    """Render one clip on OUR live render route and compare to gx10-2's payload.

    Costs ONE front-end render (~1.4 s) on the live engine.  Gated first.
    """
    gate_rec = L.gate(5, label)
    L.wait_idle()
    req = L.read_and_drop(req_path)
    theirs = json.loads(L.read_and_drop(pay_path))
    t_ref = time.monotonic()
    r = L.post(BASE_HOST, BASE_PORT, '/v1/chat/completions/render', req, t_ref,
               timeout=300.0, capture_body=True)
    body = r.pop('_body', b'')          # bytes: never goes into the JSON output
    ours = None
    try:
        # the render reply is a plain JSONResponse carrying a GenerateRequest
        ours = json.loads(body) if body else None
    except Exception as e:
        r['body_parse_error'] = repr(e)
    if isinstance(ours, dict) and 'token_ids' not in ours:
        r['render_error_body'] = json.dumps(ours)[:600]
        ours = None
    res = {'label': label, 't': L.utc_ms(), 'gate': gate_rec,
           'cost_note': 'ONE front-end render on the live engine, ~1.4 s, announced and gated',
           'comparison_note':
               "gx10-2's render wall was 0.162-0.335 s, median ~0.22 s, against the front "
               "end's 835 + 108*frames ms (1.37 s at 5 frames, ~1.70 s at 8).  THEIR FIGURE "
               "IS AN UPPER BOUND on the render server's cost: it is send-to-last-byte and "
               "so contains serialising and shipping 25-33 MB back, which our front-end "
               "admission figure does not contain at all.  The ratio is therefore a FLOOR "
               "on the advantage, not an estimate of it.  And it is 'the same work' ONLY "
               "if this check passes -- otherwise it is merely faster work that might be "
               "different work.",
           'request_provenance':
               'bench/50/gx10-1/partH/r3_input.py rebuilt clips/scene-1-f8.mp4 and '
               'bodies/scene-1-f8.json on gx10-1 and both reproduced their '
               'render-xfer-MANIFEST.sha256 digests exactly (clip also matches '
               'partD/cold_clips.json offset 2.0, i.e. the clip arms (7)/(8) sent). '
               'See partH/r3-input-build.txt.',
           'request_file': req_path, 'their_payload_file': pay_path,
           'render_http': {k: v for k, v in r.items() if k != 'chunks'},
           'render_chunks': r.get('chunks'),
           'render_wall_s': r.get('total_s'),
           'render_resp_bytes': r.get('resp_bytes')}
    if ours is None:
        res['ok'] = False
        res['failures'] = ['render returned no parseable GenerateRequest (status %s, err %s)'
                           % (r.get('status'), r.get('error'))]
        return res

    ot, tt = ours.get('token_ids') or [], theirs.get('token_ids') or []
    ob, tb = L.blob_sha256(ours), L.blob_sha256(theirs)
    fails = []
    checks = {
        'token_ids_len': (len(ot), len(tt)),
        'token_ids_sha256': (L.tokens_sha256(ours), L.tokens_sha256(theirs)),
        'blob_sha256': (ob, tb),
        'mm_hashes': ((ours.get('features') or {}).get('mm_hashes'),
                      (theirs.get('features') or {}).get('mm_hashes')),
        'mm_placeholders': ((ours.get('features') or {}).get('mm_placeholders'),
                            (theirs.get('features') or {}).get('mm_placeholders')),
    }
    for k, (a, b) in checks.items():
        if a != b:
            fails.append(k)
    if ot != tt:
        d = [i for i in range(min(len(ot), len(tt))) if ot[i] != tt[i]]
        res['token_ids_first_diff_index'] = d[0] if d else None
        res['token_ids_n_diff'] = len(d) + abs(len(ot) - len(tt))
        if 'token_ids_sha256' not in fails:
            fails.append('token_ids')
    res['checks'] = {k: {'ours': a, 'theirs': b, 'equal': a == b} for k, (a, b) in checks.items()}
    res['failures'] = fails
    res['ok'] = not fails
    res['our_prompt_len'] = len(ot)
    print('%s: %s  (%s)' % (label, 'PASS -- payloads equal' if res['ok'] else
                            'FAIL -- ' + ', '.join(fails),
                            'token_ids n=%d' % len(ot)), flush=True)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--payloads', help='directory of served GenerateRequest payloads '
                                       '(put it in /dev/shm)')
    ap.add_argument('--out', required=True)
    ap.add_argument('--n0', type=int, default=12, help='R0 rows (default 12)')
    ap.add_argument('--reps', type=int, default=1,
                    help='repeats of the whole (payload x offset) matrix. '
                         'READ THE REPEAT-PAYLOAD CAVEAT IN THE DOCSTRING FIRST.')
    ap.add_argument('--dry', action='store_true',
                    help='dry run: small n, any frame-count bucket accepted, '
                         'no f8 prompt_tokens assertion')
    ap.add_argument('--r3-request'), ap.add_argument('--r3-payload')
    ap.add_argument('--r3-only', action='store_true')
    ap.add_argument('--no-r3', action='store_true')
    a = ap.parse_args()
    global DRY
    DRY = a.dry

    out = {'started': L.utc_ms(), 'argv': sys.argv, 'dry': a.dry,
           'meminfo_before': L.meminfo(), 'probe': 'task 49 Part D probe, verbatim shape',
           'keep_rule': 'K1 gate / K2 idle_before / K3 mm_hits_d==0 / '
                        'K4 engine_ttft_n_d==requests_this_row / K5 all 200 + usage',
           'generate_mutations': GEN_MUTATIONS,
           'prefix_cache_caveat': 'identical token_ids hit the prefix cache; a repeat\'s '
                                  'TTFT is NOT the production number, only the decode cost is',
           'rows': [], 'r3': None}
    out_dir = os.path.dirname(os.path.abspath(a.out))
    os.makedirs(out_dir, exist_ok=True)

    try:
        if not a.r3_only:
            buckets = discover(a.payloads)
            f8 = buckets.get(8, [])
            f5 = buckets.get(5, [])
            other = [p for k, v in buckets.items() if k not in (8, 5) for p in v]
            if a.dry and not f8 and not f5:
                f8 = other        # dry payload drives the R1 code path
                other = []
            out['buckets'] = {'f8': [os.path.basename(x) for x in f8],
                              'f5': [os.path.basename(x) for x in f5],
                              'other': [os.path.basename(x) for x in other]}
            # The served manifest, if gx10-2 shipped one.  Every payload's
            # sha256 is checked against it HERE, before a single byte goes to
            # the engine, and the manifest digest is carried in every row's
            # payload_meta so a row proves which payload produced it.
            manifest = {}
            mf = os.path.join(a.payloads, 'PAYLOAD-MANIFEST.sha256')
            if os.path.exists(mf):
                for l in open(mf):
                    parts = l.split()
                    if len(parts) == 2:
                        manifest[parts[1].lstrip('*')] = parts[0]
                out['manifest_file'] = mf
                out['manifest_entries'] = len(manifest)

            # Parse each payload ONCE, record what identifies it, then throw the
            # parsed object away.  Nothing 33 MB stays resident between rows.
            cache = {}
            for p in f8 + f5:
                raw = L.read_and_drop(p)
                obj = json.loads(raw)
                kd = (obj.get('features') or {}).get('kwargs_data')
                m = re.search(r'[-_.]f(\d+)\b', os.path.basename(p))
                cache[p] = {'file': os.path.basename(p), 'bytes': len(raw),
                            'frames': int(m.group(1)) if m else None,
                            'manifest_sha256': manifest.get(os.path.basename(p)),
                            'sha256': hashlib.sha256(raw).hexdigest(),
                            'token_ids_n': len(obj.get('token_ids') or []),
                            'token_ids_sha256': L.tokens_sha256(obj),
                            'blob_sha256': L.blob_sha256(obj),
                            'kwargs_data': 'present' if kd is not None else 'null',
                            'blob_b64_chars': (sum(len(i) for m in kd.values() for i in m if i)
                                               if kd else 0)}
                unsafe = preflight_features(p, obj)
                cache[p]['preflight'] = unsafe
                del obj, raw
                if unsafe and not os.environ.get(UNSAFE_OVERRIDE_ENV):
                    print('\n*** TRIPWIRE: REFUSING TO SEND %s ***' % cache[p]['file'],
                          flush=True)
                    for u in unsafe:
                        print('    %s' % u, flush=True)
                    raise SystemExit(
                        'NOTHING SENT.  This payload reproduces the 23:21:06Z engine '
                        'fatal.  See the TRIPWIRE block in partH.py.  Only set %s if you '
                        'are on a NON-LIVE engine and intend to crash it.'
                        % UNSAFE_OVERRIDE_ENV)
                ms = cache[p]['manifest_sha256']
                cache[p]['manifest_ok'] = (ms is None) or (ms == cache[p]['sha256'])
                if not cache[p]['manifest_ok']:
                    raise SystemExit('MANIFEST MISMATCH for %s: file %s manifest %s -- '
                                     'NOTHING SENT' % (cache[p]['file'], cache[p]['sha256'], ms))
                print('# payload %-26s %9d B  f%-2s token_ids=%-6d blob_b64=%-10d '
                      'manifest=%s'
                      % (cache[p]['file'], cache[p]['bytes'], cache[p]['frames'],
                         cache[p]['token_ids_n'], cache[p]['blob_b64_chars'],
                         'OK' if ms else 'absent'), flush=True)

            n0 = 3 if a.dry else a.n0
            offs = OFFSETS_MS          # all three offsets, dry run included --
                                       # exercising them is the point of the dry run
            r0_rows = [('R0', i, None, None) for i in range(n0)]

            def matrix(arm, paths):
                rows, k = [], 0
                for rep in range(a.reps):
                    for ci, p in enumerate(paths):
                        rot = offs[ci % len(offs):] + offs[:ci % len(offs)]
                        for o in rot:
                            rows.append((arm, k, p, o))
                            k += 1
                return rows

            plan = interleave([r0_rows, matrix('R1', f8), matrix('R2', f5)])
            out['plan'] = [{'arm': x[0], 'i': x[1],
                            'payload': os.path.basename(x[2]) if x[2] else None,
                            'offset_ms': x[3]} for x in plan]
            print('# plan: %d rows  (R0=%d  R1=%d  R2=%d), interleaved, one window'
                  % (len(plan), len(r0_rows), sum(1 for x in plan if x[0] == 'R1'),
                     sum(1 for x in plan if x[0] == 'R2')), flush=True)

            # warm the probe's stable prefix once, DISCARDED -- identical in every
            # arm, exactly as task 49 / Part C / Part G did it.
            L.gate(5, 'warmup')
            L.wait_idle()
            w = L.post(BASE_HOST, BASE_PORT, '/v1/chat/completions',
                       json.dumps(probe_body(SPEC['warm_tail'])).encode(),
                       time.monotonic(), timeout=300.0, stop_after_first_content=True)
            out['warmup_discarded'] = {k: v for k, v in w.items() if k != 'chunks'}
            print('# probe-prefix warm-up (DISCARDED) ttft=%s prompt=%s'
                  % (_f(w.get('ttft_s')), w.get('prompt_tokens')), flush=True)
            time.sleep(1.0)

            seen = set()
            tails = SPEC['tails']
            for n, (arm, i, p, o) in enumerate(plan):
                tail = '%08x\n' % (0xA5A50000 + n) + tails[n % len(tails)]
                first = p is not None and p not in seen
                if p:
                    seen.add(p)
                fr = cache[p]['frames'] if p else None
                try:
                    out['rows'].append(run_row(arm, i, tail, p, o, cache, first, frames=fr))
                except L.GateBlocked as e:
                    print('  *** %s -- row %s#%d NOT SENT ***' % (e, arm, i), flush=True)
                    out['rows'].append({'arm': arm, 'i': i, 't': L.utc_ms(),
                                        'gate_clear': False, 'keep': False,
                                        'keep_fails': ['K1 gate'], 'gate_error': str(e)})
                time.sleep(0.5)

        if (a.r3_request and a.r3_payload) and not a.no_r3:
            out['r3'] = r3(a.r3_request, a.r3_payload, out_dir)
    finally:
        out['meminfo_after'] = L.meminfo()
        out['ended'] = L.utc_ms()
        mb = out['meminfo_before']['buff_cache_kB']
        ma = out['meminfo_after']['buff_cache_kB']
        out['buff_cache_delta_kB'] = ma - mb
        sb = out['meminfo_before'].get('Shmem', 0)
        sa = out['meminfo_after'].get('Shmem', 0)
        out['shmem_delta_kB'] = sa - sb
        out['file_cache_delta_kB'] = (ma - mb) - (sa - sb)
        json.dump(out, open(a.out, 'w'), indent=1)
        # NOTE FOR THE READER: /dev/shm is tmpfs and tmpfs pages ARE counted
        # in /proc/meminfo Cached (and in Shmem).  So a run whose payloads live
        # in /dev/shm shows a buff+cache RISE roughly equal to the payload
        # bytes.  That is the payloads being resident, NOT the bench evicting
        # the n-gram table.  Shmem is printed alongside so the two can be told
        # apart: a rise that is all Shmem is the payloads; a rise in
        # Cached-minus-Shmem is file pages.
        print('# buff+cache  before=%d kB  after=%d kB  delta=%+d kB  '
              '(of which Shmem %+d kB -> file pages %+d kB)'
              % (mb, ma, ma - mb, sa - sb, (ma - mb) - (sa - sb)), flush=True)
        print('# wrote %s (%d rows, %d kept)'
              % (a.out, len(out['rows']), sum(1 for r in out['rows'] if r.get('keep'))),
              flush=True)


if __name__ == '__main__':
    main()
