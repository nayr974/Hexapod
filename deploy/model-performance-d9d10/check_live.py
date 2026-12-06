#!/usr/bin/env python3
"""Offline fixtures/fake Docker only. No Docker socket, GPU, service or model use.

THE DEFAULT RUN WRITES NOTHING. It rebuilds the two `immutable-live-*.json`
records it would once have overwritten and COMPARES them to what is committed
under `bench/model-performance-d9d10/<hostname>/`, exiting non-zero and naming
the differing keys on a disagreement or an absent record. `--regenerate` is the
only path that writes, and it stamps each file with the run that made it. See
`record_gate.py` for why: until 2026-10-03 this file ended with two
unconditional `write_text(...)` calls, which made a harness `OPERATIONAL.md`
cites as evidence into a generator of its own evidence.
"""
import argparse
import atexit
import contextlib
import copy
import datetime
import hashlib
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import boot_actor as ba  # noqa: E402 -- resolves only via the sys.path.insert above
import live_plan as lp  # noqa: E402 -- same
import record_gate as rg  # noqa: E402 -- same

# ------------------------------------------------------------------- the flag
# PARSED BEFORE ANYTHING ELSE IN THIS FILE RUNS, so `--help` answers on a box
# where the generator recipe is absent -- the module raises SystemExit forty
# lines below when it is, and a help text you cannot reach on the box that
# needs it is not a help text.
_parser = argparse.ArgumentParser(
    prog='check_live.py',
    description='Offline fixture harness for the d9/d10 deploy tooling. The '
                'default run is READ-ONLY: it rebuilds the two '
                'immutable-live-*.json records and compares them to the ones '
                'committed under bench/model-performance-d9d10/<hostname>/, '
                'exiting non-zero on a disagreement or an absent record.',
    epilog='A record that rewrites itself on every run is output, not '
           'evidence. See record_gate.py.',
)
_parser.add_argument(
    '--regenerate', action='store_true',
    help='WRITE the two records instead of comparing them. This is the only '
         'path in the package that writes. It prints what it is about to '
         'change before changing it, and stamps each file with the run id and '
         'the UTC time that regenerated it, so a regenerated record still '
         'says on its face how it was made. Commit the result or revert it; do '
         'not leave it lying in the tree.',
)
_parser.add_argument(
    '--print-fixture-plan', action='store_true',
    help='Print the fixture plan this harness builds FROM live_plan.py, '
         'serialised exactly as a record is, to stdout, and exit 0. Writes '
         'nothing and compares nothing. The plan record is box-independent '
         '(no hostname or recipe path reaches it), so this is how a test on '
         'ANY box holds EVERY box\'s committed immutable-live-fixture-plan.json '
         'to the plan text (421).',
)
ARGS = _parser.parse_args()

ROOT = HERE.parents[1]
# `OUT` is gx10-2's INPUT record -- the MTP0 baseline argv this harness replays. It
# is read, never written, and never edited to suit an assertion.
OUT = ROOT / 'bench/model-performance-d9d10/gx10-2'
# THE REPORT GOES UNDER THE BOX THAT PRODUCED IT. It used to be written back into
# `OUT`, which is the same one-box assumption the recipe path carried: the first
# gx10-1 run would have overwritten gx10-2's committed record, replacing generator
# hashes this box cannot reproduce with nulls and silently restating one box's run
# as the other's. The committed gx10-2 report also still describes the DELETED
# D9/D10 profile (max-num-seqs 8, batched-tokens 8192), so it is stale as well as
# foreign -- and a stale record is corrected by a dated note where it is cited, not
# by a different box overwriting it on its way past.
REPORT_DIR = ROOT / 'bench/model-performance-d9d10' / socket.gethostname()
# 844: ONE WORK DIRECTORY PER RUN. This was the fixed
# `/dev/shm/model-performance-d9d10`, so two runs at once (the clock arms run a
# span's files in five processes together) copied into, and ran the generators
# inside, the same files, and one run read the other's half-edited output. Each
# run now makes its own directory under /dev/shm, names it on stderr (stdout
# carries `--print-fixture-plan`'s JSON alone), and removes it at exit.
WORK = Path(tempfile.mkdtemp(prefix='model-performance-d9d10-', dir='/dev/shm'))
atexit.register(shutil.rmtree, WORK, ignore_errors=True)
print('check_live: work dir ' + str(WORK), file=sys.stderr, flush=True)
# THE GENERATOR RECIPE LIVES UNDER A DIFFERENT SPELLING ON EACH BOX, so it is a
# parameter with both named here and tried in order, not one box's constant.
# gx10-2 has `/home/ryan/repos/...`; gx10-1 has `/home/ryan/Repos/...`. This file
# carried only the gx10-2 spelling from 2026-09-22 to 2026-10-03, so on gx10-1 it
# died at module import with a bare FileNotFoundError from `src.stat()` inside the
# generator loop -- before a single fixture was built, and with no hint that a PATH
# was the problem. It is collected by no gate, so nothing reported it for eleven
# days and the harness had never once completed on gx10-1. A missing input must say
# which inputs it looked for: hence the explicit list in the failure below.
# D9D10_RECIPE in the environment overrides both, for a third box or a clone.
RECIPE_PATHS = tuple(
    Path(x) for x in (
        [os.environ['D9D10_RECIPE']] if os.environ.get('D9D10_RECIPE') else [
            '/home/ryan/Repos/Qwen3.8-Flash-Next-Single-DGX-Spark',   # gx10-1
            '/home/ryan/repos/Qwen3.8-Flash-Next-Single-DGX-Spark',   # gx10-2
        ]
    )
)
RECIPE = next((x for x in RECIPE_PATHS if (x / 'files').is_dir()), None)
# 421: `--print-fixture-plan` needs no recipe. The plan is built from
# `live_plan.py` and the committed MTP0 baseline argv alone; the generator
# evidence below feeds the REPORT (its cases and hashes), never `fixture_plan`.
# So a box without the checkout still prints the plan, and the evidence is
# recorded as not run, exactly as for a checkout with inputs missing.
if RECIPE is None and not ARGS.print_fixture_plan:
    raise SystemExit(
        'generator recipe not found. Tried, in order:\n  '
        + '\n  '.join(str(x) for x in RECIPE_PATHS)
        + '\nSet D9D10_RECIPE to the checkout holding files/patch_ple_layer.py.'
    )
records = []


def passed(name):
    records.append({'case': name, 'result': 'pass'})


# Independent generation evidence: exact existing pristine files and pinned
# generator scripts, stat bounded first, copied individually into tmpfs.
scripts = ['patch_ple_layer.py', 'patch_modelopt_mxfp8.py', 'patch_qsa_fp8_kv.py',
           'patch_mtp_draft_vocab.py', 'patch_ple_offload.py']
originals = ['ple_layer_patched.py.orig', 'modelopt_patched.py.orig',
             'qsa_ops_patched.py.orig', 'qsa_nvidia_patched.py.orig', 'mtp_patched.py.orig',
             'ple_offload/orig/ple_offload_layer.py', 'ple_offload/orig/connector.py',
             'ple_offload/orig/worker.py', 'ple_offload/orig/protocol.py']
generated = ['ple_layer_patched.py', 'modelopt_patched.py', 'qsa_ops_patched.py',
             'qsa_nvidia_patched.py', 'mtp_patched.py', 'ple_offload/ple_offload_layer.py',
             'ple_offload/connector.py', 'ple_offload/worker.py', 'ple_offload/protocol.py']
# THIS SECTION'S INPUTS EXIST ON ONE BOX ONLY, and that is a fact about the two
# checkouts, not about this harness. Fixing the path spelling on 2026-10-03 got
# gx10-1 as far as here and no further: gx10-1's checkout holds the five generator
# SCRIPTS but none of the nine pristine ORIGINALS and no `ple_offload/` subtree at
# all, so the generation evidence cannot be reproduced here however it is invoked.
#   It is therefore SKIPPED AND RECORDED AS NOT RUN, naming the inputs that were
# missing, and no `passed(...)` is recorded for it. It is NOT reported as a pass,
# and `generator_hashes_*` go to null with the reason rather than to {} or to a
# single box's numbers wearing the authority of a comparison -- an absent
# measurement that reads like a clean one is worse than a loud failure. The rest of
# the file is pure fixture work and does run on both boxes; it is the part this
# harness exists for, and it was unreachable from gx10-1 until today.
#   The originals are not copied here to make it pass: they are gx10-2's recorded
# inputs, and manufacturing them on this box would make the comparison a comparison
# of something else. Replicating that checkout is a separate, named task.
missing = sorted(
    str(Path('files') / rel)
    for rel in scripts + originals
    if RECIPE is None or not (RECIPE / 'files' / rel).is_file()
)
hashes = []
if missing:
    generator_note = (
        'NOT RUN on this box: ' + str(len(missing)) + ' of '
        + str(len(scripts + originals)) + ' generator inputs absent under '
        + str(RECIPE) + ': ' + ', '.join(missing)
    )
    # A notice for the human at the terminal. On `--print-fixture-plan` stdout is
    # the plan's JSON and NOTHING else (a test parses it whole), so there the
    # notice goes to stderr; on every other mode it stays where it always was.
    # gx10-1's precheck on 2026-11-10 found it at the head of the plan's stdout.
    print('SKIPPED, not passed -- ' + generator_note, flush=True,
          file=sys.stderr if ARGS.print_fixture_plan else sys.stdout)
    records.append({'case': 'nine generated modules byte-identical across 4/2048 and '
                            '8/8192 at MTP0', 'result': 'not run', 'reason': generator_note})
else:
    generator_note = None
    for seqs, batch in [(4, 2048), (8, 8192)]:
        root = WORK / ('generator-' + str(seqs)) / 'files'
        root.mkdir(parents=True, exist_ok=True)
        for rel in scripts + originals:
            src, dst = RECIPE / 'files' / rel, root / rel
            assert 0 < src.stat().st_size < 1_000_000
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
        for script in scripts:
            # No inherited credentials or shell execution; generators only edit
            # Python source text. They do not import/run vLLM or compile a model.
            env = {'PATH': os.environ['PATH'], 'PYTHONDONTWRITEBYTECODE': '1',
                   'MAX_NUM_SEQS': str(seqs), 'MAX_NUM_BATCHED_TOKENS': str(batch),
                   'MTP_NUM_SPECULATIVE_TOKENS': '0'}
            subprocess.run([sys.executable, str(root / script)], env=env,
                           check=True, capture_output=True, text=True, timeout=20)
        hashes.append(
            {rel: hashlib.sha256((root / rel).read_bytes()).hexdigest() for rel in generated}
        )
    assert hashes[0] == hashes[1]
    passed('nine generated modules byte-identical across 4/2048 and 8/8192 at MTP0')

# Fixture derives from the historical offline MTP0 baseline argv, NOT live Docker.
# IT IS REPLAYED UNDER THE BASELINE IT WAS FROZEN UNDER, `lp.GMU_BASELINES` keyed by
# the date of the review, never under today's reviewed value. This argv was captured
# for the 2026-09-22 qualification and carries that review's 0.753; reading it against
# the 2026-10-02 cutover's 0.700 would refuse the record for having been captured
# before the change, which is not drift. The bench record is never edited to suit an
# assertion -- a record edited to satisfy a present assertion stops being a record.
HISTORICAL = lp.GMU_BASELINES['2026-09-22']
text = (OUT / 'mtp0-baseline.txt').read_text()
argv = json.loads(text.split('ARGV_JSON=', 1)[1])
image_index = argv.index('vllm/vllm-openai:qwen38-flash-next')
cmd = argv[image_index + 1:]
env = [argv[i+1] for i, v in enumerate(argv[:image_index]) if v == '-e']
binds = [argv[i+1] for i, v in enumerate(argv[:image_index]) if v == '-v']
mounts = []
for item in binds:
    pieces = item.split(':')
    mounts.append({'Type': 'bind', 'Source': pieces[0], 'Destination': pieces[1],
                   'Mode': pieces[2] if len(pieces) == 3 else '',
                   'RW': len(pieces) == 2, 'Propagation': 'rprivate'})
image_id = 'sha256:' + 'a' * 64
old_id, new_id = 'b' * 64, 'c' * 64
image = {
    "Id": image_id,
    "Config": {"Env": ["PATH=/usr/local/bin:/usr/bin", "IMAGE_DEFAULT=not-replayed"]},
}
source = {'Id': old_id, 'Name': '/qwen38-flash', 'Image': image_id,
          'State': {'Running': True}, 'Path': 'vllm', 'Args': ['serve'] + cmd,
          'Config': {'Image': 'vllm/vllm-openai:qwen38-flash-next',
                     'Env': image['Config']['Env'] + env, 'Entrypoint': ['vllm', 'serve'],
                     'Cmd': cmd, 'Hostname': 'fixture-owner', 'Labels': {'fixture': 'only'},
                     'User': '', 'WorkingDir': '/vllm-workspace', 'Tty': False},
          'HostConfig': {'NetworkMode': 'host', 'IpcMode': 'host', 'Memory': 96*1024**3,
                         'MemorySwap': 96*1024**3, 'Binds': binds, 'Privileged': False,
                         'AutoRemove': False, 'PortBindings': {}, 'PublishAllPorts': False,
                         'ContainerIDFile': '', 'VolumesFrom': None, 'OomKillDisable': None,
                         'RestartPolicy': {'Name': 'unless-stopped', 'MaximumRetryCount': 0},
                         'LogConfig': {'Type': 'json-file', 'Config': {}},
                         'CapAdd': ['SYS_NICE', 'SYS_PTRACE'],
                         'Ulimits': [{'Name': 'memlock', 'Soft': -1, 'Hard': -1}],
                         'DeviceRequests': [{'Driver': '', 'Count': -1, 'Capabilities': [['gpu']],
                                             'DeviceIDs': None, 'Options': {}}],
                         'UnknownFutureField': {'must': 'round-trip'}},
          'Mounts': mounts}


class FakeDocker:
    def __init__(self, drift=False, fail=None):
        self.items = {old_id: copy.deepcopy(source)}
        self.calls = []
        self.drift = drift
        self.fail = fail

    def container(self, identity):
        if identity == 'qwen38-flash':
            return copy.deepcopy(
                next(v for v in self.items.values() if v["Name"] == "/qwen38-flash")
            )
        return copy.deepcopy(self.items[identity])

    def image(self, identity):
        assert identity == image_id
        return copy.deepcopy(image)

    def call(self, method, path, body=None):
        self.calls.append([method, path])
        if path.startswith('/containers/create?'):
            item = copy.deepcopy(source)
            item.update(Id=new_id, Name='/' + path.split('name=', 1)[1], State={'Running': False})
            item['Config'] = {k: copy.deepcopy(v) for k, v in body.items() if k != 'HostConfig'}
            merged = lp.env_map(image['Config']['Env'])
            merged.update(lp.env_map(body['Env']))
            item['Config']['Env'] = [k+'='+v for k,v in merged.items()]
            item['HostConfig'] = copy.deepcopy(body['HostConfig'])
            if item['HostConfig']['OomKillDisable'] is None:
                item['HostConfig']['OomKillDisable'] = False
            if self.fail == 'oom-true':
                item['HostConfig']['OomKillDisable'] = True
            if self.fail == 'other-null':
                item['HostConfig']['VolumesFrom'] = []
            item['Args'] = ['serve'] + body['Cmd']
            if self.drift:
                del item['HostConfig']['UnknownFutureField']
            self.items[new_id] = item
            return {'Id': new_id}
        identity = path.split('/')[2]
        if method == 'DELETE':
            assert identity == new_id and not self.items[identity]['State']['Running']
            del self.items[identity]
        elif path.endswith('/start'):
            self.items[identity]['State']['Running'] = True
            if self.fail == 'start-response-lost':
                raise ValueError('simulated start response lost')
        elif path.endswith('/update'):
            if self.fail != 'policy-readback' or body['RestartPolicy']['Name'] == 'no':
                self.items[identity]['HostConfig']['RestartPolicy'] = body['RestartPolicy']
        elif '/stop?' in path:
            self.items[identity]['State']['Running'] = False
        else:
            raise AssertionError((method, path))


class FakeHost:
    def __init__(self, fail=None):
        self.watching = False
        self.fail = fail
        self.t = 0
        self.events = []
        self.started_watch = False

    def memory_gate(self):
        self.events.append('memory')

    def active(self):
        return self.watching and self.fail != 'lost-watch'

    def start_watch(self, plan, log):
        self.events.append('start-watch')
        if self.fail == 'launch-watch':
            raise ValueError('simulated watcher launch failure')
        self.watching = self.started_watch = True

    def stop_watch(self):
        self.events.append('stop-watch-unit')
        self.watching = False

    def listeners(self):
        return (
            {"0.0.0.0:43210"}
            if self.started_watch and self.fail == "listener"
            else {"127.0.0.1:22"}
        )

    def models_ready(self):
        return self.fail != 'timeout'

    def clock(self):
        return self.t

    def sleep(self, seconds):
        self.t += seconds


plan = lp.make_plan(source, image, image_id, 'fixture-owner', HISTORICAL)
plan['files'] = {'fixture': 'receipts'}
assert all(not v.startswith(('PATH=', 'IMAGE_DEFAULT=')) for v in plan['payload']['Env'])
assert plan['payload']['HostConfig']['Binds'] == source['HostConfig']['Binds']
assert 'not-replayed' not in json.dumps(plan)
passed('image environment inherited, only allowlisted overrides serialized; binds exact')
assert plan['gmu_baseline'] == HISTORICAL
passed('the plan records the dated baseline it was captured under')

# ---------------------------------------------- the dated baselines, both ways
#
# Two FROZEN argv records, each replayed under ITS OWN reviewed baseline, and the
# table of outcomes asserted here rather than driven by hand at a terminal. Until
# 2026-10-03 this was a one-line constant, so only one of the two could ever pass
# and moving it silently broke the other; the pair below is what makes a future
# cutover fail loudly in this harness instead.
#
#   historical 39 tokens, '2026-09-22' 0.753  ->  accepted, PROPOSES NOTHING
#   live 41 tokens,       '2026-10-02' 0.700  ->  accepted, PROPOSES NOTHING
#   historical 39 tokens under 0.700          ->  REFUSED, baseline drift
#   live 41 tokens under 0.753                ->  REFUSED, baseline drift
#
# The live record is argv ONLY, read with read-only `docker inspect` on gx10-1 and
# committed beside the qualification's. Config.Env is not in it, not even by name:
# live_plan refuses to copy or serialize it and that refusal is correct.
LIVE_RECORD = json.loads(
    (ROOT / 'bench/model-performance-d9d10/gx10-1/live-argv-20261003T0213Z.json').read_text()
)
assert set(LIVE_RECORD) & {'Env', 'env', 'environment'} == set()
assert LIVE_RECORD['gmu_baseline'] == lp.GMU_REVIEWED == lp.GMU_BASELINES['2026-10-02']
replays = [
    ('historical qualification argv', cmd, HISTORICAL, 39),
    ('recorded live engine argv', LIVE_RECORD['argv'], lp.GMU_REVIEWED, 41),
]
for label, frozen, baseline, tokens in replays:
    assert len(frozen) == tokens, (label, len(frozen))
    assert frozen[frozen.index('--gpu-memory-utilization') + 1] == baseline
    out = lp.proposed_args(frozen, baseline)
    # Identity, not merely equality: the function proposes nothing, and the one
    # thing it may not do is hand back the caller's own list (see live_plan).
    assert out == frozen and out is not frozen, label
    passed('replay under its own dated baseline proposes nothing: ' + label)
for label, frozen, baseline, _ in replays:
    for other_date, other in lp.GMU_BASELINES.items():
        if other == baseline:
            continue
        try:
            lp.proposed_args(frozen, other)
        except ValueError as error:
            assert str(error) == 'baseline drift at --gpu-memory-utilization', str(error)
        else:
            raise AssertionError(label + ' accepted under ' + other_date)
    passed('drift refused in the other direction: ' + label)
for bogus in ('0.9', '0.753000', '', 0.7, None, '0.700 '):
    try:
        lp.proposed_args(cmd, bogus)
    except ValueError as error:
        assert 'unreviewed --gpu-memory-utilization baseline' in str(error), str(error)
    else:
        raise AssertionError('unreviewed baseline accepted: ' + repr(bogus))
passed('the baseline is a dated tripwire, not a knob: an unreviewed value is refused')
stale = {k: v for k, v in plan.items() if k != 'gmu_baseline'}
try:
    lp.compare_candidate(source, source, stale)
except ValueError as error:
    assert 'plan predates the dated baseline table' in str(error), str(error)
else:
    raise AssertionError('plan without a recorded baseline accepted')
passed('a plan written before the dated table is refused, not silently defaulted')

with patch.object(lp, 'file_receipts', return_value=plan['files']):
    docker = FakeDocker()
    cid = lp.create_stopped(docker, plan, 'fixture-owner')
    assert cid == new_id and not docker.items[cid]['State']['Running']
    assert docker.items[old_id] == source
    assert not any('/start' in x[1] for x in docker.calls)
    passed('create stopped candidate, all Config/HostConfig/Mounts match; baseline untouched')
    assert source['HostConfig']['OomKillDisable'] is None
    assert docker.items[cid]['HostConfig']['OomKillDisable'] is False
    assert plan['payload']['HostConfig']['OomKillDisable'] is None
    assert plan['source_behavior_sha256'] == lp.digest(lp.behavior(source))
    lp.recheck(docker, plan, 'fixture-owner')
    passed('actual null-to-false OomKillDisable round-trip; raw capture and source recheck intact')
    changed_source = FakeDocker()
    changed_source.items[old_id]['HostConfig']['OomKillDisable'] = False
    try:
        lp.recheck(changed_source, plan, 'fixture-owner')
    except ValueError:
        pass
    else:
        raise AssertionError('raw source fingerprint drift accepted')
    passed('source null-to-false drift still fails raw captured fingerprint recheck')
    for baseline_value, candidate_value in [
        (None, None),
        (None, False),
        (False, None),
        (False, False),
    ]:
        baseline = copy.deepcopy(source)
        candidate = copy.deepcopy(docker.items[cid])
        baseline['HostConfig']['OomKillDisable'] = baseline_value
        candidate['HostConfig']['OomKillDisable'] = candidate_value
        before = copy.deepcopy((baseline, candidate))
        lp.compare_candidate(baseline, candidate, plan)
        assert (baseline, candidate) == before
    passed('only null/false OomKillDisable equivalence; comparison does not mutate inputs')
    for side in ('source', 'candidate'):
        for value in (True, 0, 1, '', [], 'missing'):
            baseline = copy.deepcopy(source)
            candidate = copy.deepcopy(docker.items[cid])
            target = baseline if side == 'source' else candidate
            if value == 'missing':
                del target['HostConfig']['OomKillDisable']
            else:
                target['HostConfig']['OomKillDisable'] = value
            try:
                lp.compare_candidate(baseline, candidate, plan)
            except ValueError:
                pass
            else:
                raise AssertionError('invalid OomKillDisable accepted')
    passed('true, non-Boolean and missing OomKillDisable rejected on both sides')
    for failure in ('oom-true', 'other-null'):
        rejected = FakeDocker(fail=failure)
        try:
            lp.create_stopped(rejected, plan, 'fixture-owner')
        except ValueError:
            assert new_id not in rejected.items and rejected.items[old_id] == source
            assert not any('/start' in x[1] for x in rejected.calls)
        else:
            raise AssertionError('unreviewed round-trip drift accepted')
        passed(failure + ' refuses and deletes only stopped candidate')
    drift = FakeDocker(drift=True)
    try:
        lp.create_stopped(drift, plan, 'fixture-owner')
    except ValueError:
        assert new_id not in drift.items and drift.items[old_id] == source
        assert not any('/start' in x[1] for x in drift.calls)
    else:
        raise AssertionError('silently dropped HostConfig field accepted')
    passed('unknown HostConfig field loss refuses and deletes only stopped candidate')
    for failure in [
        None,
        "launch-watch",
        "lost-watch",
        "listener",
        "timeout",
        "policy-readback",
        "start-response-lost",
    ]:
        docker = FakeDocker(fail=failure)
        lp.create_stopped(docker, plan, 'fixture-owner')
        docker.items[old_id]['State']['Running'] = False
        docker.items[old_id]['Name'] = '/qwen38-flash-rollback-fixture'
        docker.items[new_id]['Name'] = '/qwen38-flash'
        host = FakeHost(failure)
        receipt = {'candidate_id': new_id, 'plan_sha256': lp.digest(plan)}
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                ba.boot(docker, host, plan, receipt, 'fixture-owner', WORK, ceiling=10)
        except ValueError:
            assert failure is not None
            assert not docker.items[new_id]['State']['Running']
            assert docker.items[new_id]['HostConfig']['RestartPolicy']['Name'] == 'no'
            assert 'stop-watch-unit' in host.events
            assert docker.items[old_id]['Config'] == source['Config']
        else:
            assert failure is None
            assert docker.items[new_id]['HostConfig']['RestartPolicy']['Name'] == 'unless-stopped'
        passed('boot actor ' + (failure or 'success + policy readback'))
    for failure in [
        None,
        "launch-watch",
        "lost-watch",
        "listener",
        "timeout",
        "policy-readback",
        "start-response-lost",
    ]:
        docker = FakeDocker(fail=failure)
        lp.create_stopped(docker, plan, 'fixture-owner')
        docker.items[old_id]['State']['Running'] = False
        rejected_before = copy.deepcopy(docker.items[new_id])
        host = FakeHost(failure)
        receipt = {'candidate_id': new_id, 'plan_sha256': lp.digest(plan)}
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                ba.boot(
                    docker, host, plan, receipt, "fixture-owner", WORK, ceiling=10, rollback=True
                )
        except ValueError:
            assert failure is not None
            assert not docker.items[old_id]["State"]["Running"]
            assert docker.items[old_id]["HostConfig"]["RestartPolicy"]["Name"] == "no"
            assert "stop-watch-unit" in host.events
        else:
            assert failure is None
            assert docker.items[old_id]['State']['Running']
            assert docker.items[old_id]['HostConfig']['RestartPolicy']['Name'] == 'unless-stopped'
        assert docker.items[old_id]['Config'] == source['Config']
        assert docker.items[new_id] == rejected_before
        passed('rollback actor ' + (failure or 'success + original policy readback'))
        if failure == 'launch-watch':
            # Same plan/receipt can retry only the known stopped/no failure state.
            with contextlib.redirect_stdout(io.StringIO()):
                ba.boot(
                    docker,
                    FakeHost(),
                    plan,
                    receipt,
                    "fixture-owner",
                    WORK,
                    ceiling=10,
                    rollback=True,
                )
            assert docker.items[old_id]['State']['Running']
            assert docker.items[old_id]['HostConfig']['RestartPolicy']['Name'] == 'unless-stopped'
            passed('rollback retry after failed watcher launch restores original policy')

    docker = FakeDocker()
    docker.items[old_id]['State']['Running'] = False
    docker.items[old_id]['HostConfig']['RestartPolicy']['Name'] = 'no'
    docker.items[old_id]['HostConfig']['Memory'] -= 1
    try:
        lp.recheck(docker, plan, 'fixture-owner', allow_stopped_restart_no=True)
    except ValueError:
        pass
    else:
        raise AssertionError('rollback retry normalized unrelated config drift')
    passed('rollback retry refuses unrelated config drift')

for name, mutate in (
    ("unexpected env", lambda s: s["Config"]["Env"].append("PRIVATE_UNKNOWN=do-not-serialize")),
    ("credential env", lambda s: s["Config"]["Env"].append("API_KEY=do-not-serialize")),
    (
        "wrong seq baseline",
        lambda s: s["Config"]["Cmd"].__setitem__(
            s["Config"]["Cmd"].index("--max-num-seqs") + 1, "8"
        ),
    ),
    ("writeable module", lambda s: s["Mounts"][1].update(RW=True)),
    (
        "loopback env missing",
        lambda s: s["Config"].update(
            Env=[v for v in s["Config"]["Env"] if not v.startswith("GLOO_SOCKET_IFNAME=")]
        ),
    ),
    (
        "logging options",
        lambda s: s["HostConfig"]["LogConfig"].update(Config={"custom": "do-not-serialize"}),
    ),
):
    changed = copy.deepcopy(source)
    mutate(changed)
    try:
        lp.make_plan(changed, image, image_id, 'fixture-owner', HISTORICAL)
    except ValueError as error:
        assert 'do-not-serialize' not in str(error)
    else:
        raise AssertionError(name + ' accepted')
    passed('refusal: ' + name)

# Exercise real supervisor argv construction against a command sentinel.
calls = []
class CommandHost(ba.Host):
    def command(self, argv, check=True):
        calls.append(argv)
        return SimpleNamespace(returncode=0, stdout='active\n')
CommandHost().start_watch(plan, WORK / 'fixture-memwatch.log')
assert calls[0][:2] == ['systemd-run','--user']
assert '--service-type=exec' in calls[0] and '--scope' not in calls[0]
assert calls[0][-3:] == ['qwen38-flash', '6', '5']
assert '--setenv=MEMWATCH_MIN_FREE_GIB=2' in calls[0]
assert '--setenv=MEMWATCH_FREE_GATE_GIB=10' in calls[0]
assert '--setenv=MEMWATCH_ARCHIVE_DIR=' + str(WORK / 'archive') in calls[0]
assert not any(plan['stage'] + '/logs' in arg for arg in calls[0])
passed('memwatch command sentinel: SERVICE, original floors/debounce/grace, no real service')
passed('memwatch archive path is log.parent/archive, never the runtime stage')
for rollback in (False, True):
    unit = 'hexapod-d9d10-rollback.service' if rollback else 'hexapod-d9d10-policy.service'
    ba.require_service('0::/user.slice/app.slice/' + unit, 'fixture-invocation', rollback)
    for cgroup, invocation in [('0::/user.slice/shell.scope', 'fixture'),
                               ('0::/user.slice/' + unit + '.scope', 'fixture'),
                               ('0::/user.slice/' + unit, None)]:
        try:
            ba.require_service(cgroup, invocation, rollback)
        except ValueError:
            pass
        else:
            raise AssertionError('non-service invocation accepted')
passed('candidate and rollback require exact own service cgroup plus invocation ID')
for ep in ['127.0.0.1:18300', '[::1]:123', '[::ffff:127.0.0.1]:456']:
    assert ba.loopback(ep)
for ep in ['0.0.0.0:123', '[::]:123', '192.168.200.1:123', '127.0.0.1.evil:123']:
    assert not ba.loopback(ep)
passed('boot listener positive/negative controls')

report = {'fixture_only': True, 'cases': records,
          'box': socket.gethostname(), 'recipe': str(RECIPE),
          'gmu_baselines_replayed': {'historical': HISTORICAL, 'current': lp.GMU_REVIEWED},
          'generator_hashes_4_2048': hashes[0] if hashes else None,
          'generator_hashes_8_8192': hashes[1] if hashes else None,
          'generator_evidence_not_run': generator_note,
          'real_docker_calls': 0, 'real_service_calls': 0,
          'unverified': ['real Docker API config roundtrip', 'actual owner live baseline',
                         'real boot/memory/latency/quality/restart/watchdog behavior']
          + ([generator_note] if generator_note else [])}
fixture_plan = {
    **plan,
    "fixture_only": True,
    "note": "NONDEPLOYABLE FIXTURE: fabricated Docker IDs/host/config; never use on owner",
}

# -------------------------------------------- the plan, printed and nothing else
#
# 421: THE PLAN RECORD IS DERIVABLE FROM THE PLAN'S TEXT, AND THIS IS THE
# DERIVATION. 371 (159ed6e6) made `live_plan.py` write the engine's LogConfig
# (`LOG_CONFIG`, `payload['HostConfig']['LogConfig'] = copy.deepcopy(LOG_CONFIG)`)
# and regenerated gx10-2's record in the same commit, never gx10-1's -- because
# a record lives under the hostname that ran the harness and only gx10-1 runs
# it there. So every FULL receipt on gx10-1 went RED on two keys
# (`/payload/HostConfig/LogConfig/Config/max-size`, `.../max-file`) and every
# one on gx10-2 was green. Nothing in `fixture_plan` reads the box -- the two
# committed plan records differed ONLY in those keys and the provenance stamp --
# so the plan is printed here for `tests/deploy/test_d9d10_records.py` to hold
# EVERY box's committed plan record against it, on whichever box runs the suite.
if ARGS.print_fixture_plan:
    print(rg.serialise(fixture_plan), end="")
    raise SystemExit(0)

# ----------------------------------------------- the two records, not two writes
#
# WHAT USED TO BE HERE WERE TWO UNCONDITIONAL `write_text(...)` CALLS, and they
# are the reason this block exists. `OPERATIONAL.md` cites
# `immutable-live-checks.json` as the evidence for the nine-output generation
# claim, and the harness rewrote it -- and the fixture plan beside it -- on
# EVERY run, so the thing cited as evidence was the running of the citation.
# The damage was not theoretical: one run on gx10-2 restated its committed
# fixture plan in the post-cutover engine's values (0.753 -> 0.700, seqs 8 -> 4,
# batched 8192 -> 2048) as a side effect of a check about something else, and
# it was reverted byte-for-byte. The prose and the files had already diverged
# inside single commits as the case count grew: 30, 36, 42.
#
# SO THE DEFAULT RUN COMPARES AND WRITES NOTHING -- not even the directory,
# which is why the `mkdir` moved into the writer. A disagreement is a non-zero
# exit naming the keys; an absent record is a non-zero exit saying so rather
# than a file quietly appearing. `--regenerate` is the only writer.
#
# THE CLOCK IS READ ONCE, HERE, and handed down as a parameter: both records
# carry the same stamp, and nothing inside `record_gate.py` reads a clock, so
# its tests pin a time instead of racing the calendar.
_now = datetime.datetime.now(datetime.UTC)
RUN_AT = _now.strftime('%Y-%m-%dT%H:%M:%SZ')
RUN_ID = (socket.gethostname() + '-' + _now.strftime('%Y%m%dT%H%M%SZ')
          + '-pid' + str(os.getpid()))
record_exit, record_lines, record_clause = rg.gate(
    [
        (REPORT_DIR / 'immutable-live-checks.json', report),
        (REPORT_DIR / 'immutable-live-fixture-plan.json', fixture_plan),
    ],
    regenerate=ARGS.regenerate,
    run=RUN_ID,
    at=RUN_AT,
    box=socket.gethostname(),
)
for line in record_lines:
    print(line)

not_run = [r for r in records if r['result'] != 'pass']
# THE FIXTURE VERDICT AND THE RECORD VERDICT ARE ONE LINE, deliberately. Two
# lines would let a `grep PASS` read green off the fixture half of a run whose
# records disagreed, which is the shape of the `tail -3` that cut six failures
# to three on this box on 2026-10-01. The counts keep their exact wording so
# every existing reader of this line still finds what it looked for.
verdict = 'PASS' if not not_run else 'PASS-WITH-' + str(len(not_run)) + '-NOT-RUN'
if record_exit:
    verdict = 'RECORD-MISMATCH'
print(
    verdict
    + ' ' + str(len(records) - len(not_run)) + ' recorded checks'
    + (', ' + str(len(not_run)) + ' NOT RUN (see report)' if not_run else '')
    + '; fixtures only; real Docker/service calls = 0; report under ' + str(REPORT_DIR)
    + '; ' + record_clause
)
raise SystemExit(record_exit)
