#!/usr/bin/env python3
"""Offline fixtures/fake Docker only. No Docker socket, GPU, service or model use."""
import contextlib
import copy
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import boot_actor as ba  # noqa: E402 -- resolves only via the sys.path.insert above
import live_plan as lp  # noqa: E402 -- same

ROOT = HERE.parents[1]
OUT = ROOT / 'bench/model-performance-d9d10/gx10-2'
WORK = Path('/dev/shm/model-performance-d9d10')
RECIPE = Path('/home/ryan/repos/Qwen3.8-Flash-Next-Single-DGX-Spark')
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
hashes = []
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
    hashes.append({rel: hashlib.sha256((root / rel).read_bytes()).hexdigest() for rel in generated})
assert hashes[0] == hashes[1]
passed('nine generated modules byte-identical across 4/2048 and 8/8192 at MTP0')

# Fixture derives from the historical offline MTP0 baseline argv, NOT live Docker.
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


plan = lp.make_plan(source, image, image_id, 'fixture-owner')
plan['files'] = {'fixture': 'receipts'}
assert all(not v.startswith(('PATH=', 'IMAGE_DEFAULT=')) for v in plan['payload']['Env'])
assert plan['payload']['HostConfig']['Binds'] == source['HostConfig']['Binds']
assert 'not-replayed' not in json.dumps(plan)
passed('image environment inherited, only allowlisted overrides serialized; binds exact')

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
        lp.make_plan(changed, image, image_id, 'fixture-owner')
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
          'generator_hashes_4_2048': hashes[0], 'generator_hashes_8_8192': hashes[1],
          'real_docker_calls': 0, 'real_service_calls': 0,
          'unverified': ['real Docker API config roundtrip', 'actual owner live baseline',
                         'real boot/memory/latency/quality/restart/watchdog behavior']}
(OUT / 'immutable-live-checks.json').write_text(json.dumps(report, indent=2)+'\n')
(OUT / "immutable-live-fixture-plan.json").write_text(
    json.dumps(
        {
            **plan,
            "fixture_only": True,
            "note": "NONDEPLOYABLE FIXTURE: fabricated Docker IDs/host/config; never use on owner",
        },
        indent=2,
    )
    + "\n"
)
print(f'PASS {len(records)} recorded checks; fixtures only; real Docker/service calls = 0')
