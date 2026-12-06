#!/usr/bin/env python3
"""Owner-local, fail-closed D9/D10 capture and STOPPED candidate creation.

Two kinds of plan: `capture` copies the live engine with a reviewed delta
(schema 1); `capture-successor` builds a different engine from a reviewed
successor spec (schema 2, task 395 stage (ii)). Both are created stopped.

No image pulls, extraction, stage writes, engine starts or service operations.
Uses only the local Docker Unix socket. Unknown env changes are refused,
never printed. Full Config.Env is neither serialized nor replayed.
"""
import argparse
import copy
import hashlib
import http.client
import json
import os
import socket
import stat
import sys
import time
from pathlib import Path

MODEL = 'local-inference-lab/Qwen3.8-Flash-Next-NVFP4'
MIA = 'e74e7af934c19799eca5a2c0dc9f97bc6decd784'
REV = '7c4f1bc1a2d6847e0cbc01ac6b823f00251de8dd'
MEMWATCH_SHA = '7c090fbc35575a4b49d79f17e91bbac6d058d7d7d46c1a57a0b7eda959a1fde7'
# ---------------------------------------------------------- THE CHECKPOINTS
#
# **TASK 435: THE CHECKPOINT IS A PLAN FIELD, CHOSEN FROM A REVIEWED TABLE.**
# The engine's model argument (`Cmd[0]`: a repo id the hub resolves through
# `refs/main`, or a snapshot path) and `VLLM_PLE_PACKED_TABLE_DIR` (the packed
# n-gram table the runtime mmaps) are a PAIR: a checkpoint is served with its
# own table and with no other. Until 435 both were literals inside `make_plan`,
# `proposed_args` and `file_receipts`, so the only checkpoint this tool could
# plan was the one it was written for. Now the source's pair must be ONE ROW of
# this table (an unreviewed model or a mismatched pair is refused), `capture
# --checkpoint NAME` plans another row, and the plan records the change as
# `checkpoint` + `delta` -- exactly `Cmd[0]` and the table dir, nothing else.
# A plan that names no checkpoint (or the source's own) carries neither key and
# is byte-identical to the plan this tool made before 435: the NVFP4 plan is the
# way back and stays reproducible from this code.
#   ADDING A ROW IS THE REVIEW RECORD: date it and name what served from it;
# never edit or delete a row, because a plan somewhere is replayed against it.
TABLE_KEY = 'VLLM_PLE_PACKED_TABLE_DIR'
PLE_TABLE_FILE = 'language_model.model.layers.1.ple.ple_embedding.ngram_embedding.packed_u8'
HF_CTR = '/root/.cache/huggingface'
VLLM_CTR = '/root/.cache/vllm'


class Checkpoint:
    """One reviewed (model argument, packed table) pair."""

    def __init__(self, name, *, model, table_dir, table_bytes, revision=None, provenance=''):
        self.name = name
        self.model = model
        self.table_dir = table_dir
        self.table_bytes = table_bytes
        #: set for a repo-id model: what `refs/main` must hold; None for a path
        self.revision = revision
        self.provenance = provenance


CHECKPOINTS = {
    # 2026-09-21: task 58 boot 3, served until 435; the way back.
    'nvfp4-7c4f1bc1': Checkpoint(
        'nvfp4-7c4f1bc1', model=MODEL, revision=REV,
        table_dir=VLLM_CTR + '/ple_cache/local-inference-lab--Qwen3.8-Flash-Next-NVFP4',
        table_bytes=28_800_138_240,
        provenance='task 58 boot 3 (2026-09-21) to 435; the literals make_plan used'),
    # 2026-11-11: results 434 arm E served this pair under qwen38-flash-bench434
    # (path /bench434/ckpt then); moved into the live home by 435 step 1.
    'fp8engram-435': Checkpoint(
        'fp8engram-435',
        model=(HF_CTR + '/hub/models--local-inference-lab--Qwen3.8-Flash-Next-NVFP4'
               '/snapshots/' + REV + '-fp8engram'),
        table_dir=(VLLM_CTR + '/ple_cache/'
                   'local-inference-lab--Qwen3.8-Flash-Next-NVFP4-fp8engram'),
        table_bytes=51_200_245_760,
        provenance='results 434 arm E; 435 bench/435/raw (hashes and the move)'),
}


def checkpoint_named(name):
    ckpt = CHECKPOINTS.get(name)
    need(ckpt is not None, 'no reviewed checkpoint named ' + str(name))
    return ckpt


def checkpoint_of(model, table_dir):
    """The reviewed row this (model, table) pair is, or a refusal."""
    need(any(c.model == model for c in CHECKPOINTS.values()), 'model mismatch')
    for ckpt in CHECKPOINTS.values():
        if ckpt.model == model and ckpt.table_dir == table_dir:
            return ckpt
    raise ValueError('unreviewed checkpoint pair: the model and ' + TABLE_KEY
                     + ' name different checkpoints; values withheld')


PKG = '/usr/local/lib/python3.12/dist-packages/vllm/'
# THE REVIEWED `--gpu-memory-utilization` BASELINES, DATED, newest first.
# A FROZEN ARGV IS REPLAYED UNDER THE BASELINE IT WAS FROZEN UNDER, never under
# the moving reviewed one. A single baseline constant made that impossible: when
# the reviewed value moved 0.753 -> 0.700 at the 2026-10-02 cutover, every frozen
# argv in the repo -- the 2026-09-22 qualification's 39 tokens among them -- began
# to be refused for 'baseline drift', not because the record was wrong but because
# it was being read against a baseline it predates. Replaying a record under
# today's baseline asks the record to have been captured in the future.
#   So the baseline is a PARAMETER with the current reviewed value as its default.
# `make_plan` records the one it used in the plan it returns, and
# `compare_candidate` reads it back from there, which is why a plan can be
# compared months later without anyone remembering what was reviewed when.
# Operational `capture`/`create-stopped`/`check-stopped` pass nothing and get
# GMU_REVIEWED; only a replay of a dated record names an older entry.
#   ADDING AN ENTRY IS THE REVIEW RECORD: date it, and never edit or delete an
# existing one, because a frozen argv somewhere is still replayed under it.
# ---------------------------------------------------------------- THE SPECS
#
# **TASK 196: THE ENGINE SPECIFICATION IS DATA, SELECTED BY IMAGE DIGEST.**
#
# 194's swap is a new engine SPEC, not an argv change: `eugr/spark-vllm-b12x`
# upstreams the model natively, so eight of the nine d9d10 patched-module bind
# TARGETS do not exist in it and the ninth would bind a dev20073-era patch over
# dev21830's own file; the entrypoint is nvidia's shim with `Cmd=null`. Every
# assertion below used to be a literal inside `make_plan`, which meant the
# CORRECT new engine was refused -- right for a tool with one spec, wrong for
# the cutover.
#
# **NOTHING IN THE d9d10 SPEC IS EDITED TO ADMIT THE NEW ENGINE.** Its values
# are the literals `make_plan` has always asserted, moved verbatim; the d9d10
# fixture must produce a byte-identical plan.
#
# **AND A SPEC WITHOUT MEASURED VALUES IS `pending`, NOT A GUESS.** The b12x
# values come from results 194 stage 3's FINAL inspect of a stand-in that has
# SERVED. As of 2026-10-16 no stand-in has served: two attempts died
# (`PLE format 'nvfp4' requires the b12x execution backend`, then
# `state_dtype must be torch.float32`), and reading the vendor card's own serve
# line then found five more divergences -- `--load-format b12x`,
# `--mamba-cache-mode align`, `--tool-call-parser qwen3_xml`, dedicated
# `--linear-backend`/`--moe-backend` flags, and `--enable-log-requests` being
# DROPPED because with it on `docker logs` carries his conversations. The argv
# count, the env names and the mounts have each already changed once since the
# first reading (44 tokens and 5 mounts were themselves a correction of 43 and
# 2), so writing any of them here now would be a constant quoted from a reading
# nobody has taken. The digest is the one settled fact, so it is the only thing
# the b12x entry carries, and `make_plan` REFUSES a pending spec by name.
class Spec:
    """One engine's reviewed shape. `pending` means: no plan may be made."""

    def __init__(self, name, *, pending=None, entrypoint=None, module_binds=None,
                 mount_count=None, extra_destinations=(), env_allow=None,
                 env_introduce=None, memory_bytes=None, restart_policy=None, gmu_baselines=None,
                 expected_block=None, provenance=''):
        self.name = name
        self.pending = pending
        self.entrypoint = entrypoint
        self.module_binds = module_binds
        self.mount_count = mount_count
        self.extra_destinations = set(extra_destinations)
        self.env_allow = env_allow or {}
        #: 844: the env_allow keys a plan may ADD when the source lacks them.
        self.env_introduce = env_introduce or {}
        self.memory_bytes = memory_bytes
        self.restart_policy = restart_policy
        self.gmu_baselines = gmu_baselines or {}
        self.expected_block = expected_block
        self.provenance = provenance

    @property
    def gmu_reviewed(self):
        #: THE NEWEST DATED ENTRY, so each spec carries its own tripwire and the
        #: d9d10 table is untouched by anything the new engine does.
        return self.gmu_baselines[max(self.gmu_baselines)]


GMU_BASELINES = {
    # The cutover: stop 20:54:57Z, `/v1/models` 200 at 21:05:11Z, old container
    # kept by rename (qwen38-flash-rollback-ee687353b1c1), never removed.
    # docs/results/130-phase-a-arming.md s5.1 is the delta and its NVRM cause,
    # s5.3 the delta proved token by token read-only before the boot.
    '2026-10-02': '0.700',
    # The D9/D10 qualification, captured 2026-09-22T06:31:58Z: 39 tokens, before
    # `--mm-processor-cache-gb` existed. Its plan and receipts are frozen under
    # bench/model-performance-d9d10/gx10-1/qualification-20260922T0630Z/.
    '2026-09-22': '0.753',
}
GMU_REVIEWED = GMU_BASELINES['2026-10-02']
ROOT = Path('/home/ryan/.cache/qwen38-mia-runtime')
ENV_ALLOW = {
    "HF_HUB_OFFLINE": "1",
    "TRANSFORMERS_OFFLINE": "1",
    "VLLM_PLE_CPU_OFFLOAD": "1",
    "VLLM_PLE_OFFLOAD_STEP_TIMEOUT": "300",
    "VLLM_PLE_PACKED_TABLE_DIR": (
    "/root/.cache/vllm/ple_cache/"
    "local-inference-lab--Qwen3.8-Flash-Next-NVFP4"
    ),
    "VLLM_MTP_DRAFT_VOCAB": "/root/draft_vocab.txt",
    "HF_HOME": "/root/.cache/huggingface",
    "VLLM_USE_V2_MODEL_RUNNER": "1",
    "VLLM_HOST_IP": "127.0.0.1",
    "GLOO_SOCKET_IFNAME": "lo",
    #: 844: see ENV_INTRODUCED below.
    "VLLM_NO_USAGE_STATS": "1",
    "DO_NOT_TRACK": "1",
}
#: BRIEF 844: NOTHING LEAVES THE TWO BOXES. vLLM's usage-stats reporter is ON by
#: default and the engine runs under host networking, so Tier A has been sending
#: reports (3,520 rows since 11-11). These are vLLM's own two documented off
#: switches. EVERY OTHER ENV_ALLOW KEY MUST ALREADY BE ON THE LIVE CONTAINER
#: ("required environment absent"), which is right for a copy and makes a new
#: key impossible to add. The keys below are the one reviewed exception: absent
#: from the live source, `make_plan` puts them in the plan at exactly these
#: values and records them under `env_introduced`; present, they must equal
#: these values (the ordinary drift check). Nothing else is loosened: any other
#: absent allowlisted key still refuses, and any other unknown key still
#: refuses. Once the engine has been recreated from such a plan, the source
#: carries both and the next plan introduces nothing.
ENV_INTRODUCED = {
    "VLLM_NO_USAGE_STATS": "1",
    "DO_NOT_TRACK": "1",
}
#: TASK 371 (decision 145): THE ENGINE'S DOCKER LOG IS BOUNDED. The live
#: container ran with `LogConfig.Config == {}`, so its json-file log grew
#: without bound (about 35k lines a day, 365). The plan's payload now carries
#: this exact LogConfig, and it is the ONLY HostConfig delta besides the
#: qualification restart policy: argv, image, mounts and port are untouched.
#: A source already carrying exactly this (the engine this tool recreated) is
#: accepted; any other log option is still refused for separate review.
LOG_CONFIG = {'Type': 'json-file', 'Config': {'max-size': '100m', 'max-file': '5'}}


def need(ok, message):
    if not ok:
        raise ValueError(message)


def digest(obj):
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def env_map(entries):
    result = {}
    for entry in entries or []:
        key, sep, value = entry.partition('=')
        need(sep and key not in result, 'malformed/duplicate environment key; values withheld')
        result[key] = value
    return result


def behavior(inspect):
    # Container ID/name/state/network endpoint metadata are not create settings.
    # Every Config and HostConfig field is compared, including unknown fields.
    config = copy.deepcopy(inspect['Config'])
    config['Env'] = env_map(config.get('Env'))
    return {'image': inspect['Image'], 'config': config,
            'host': inspect['HostConfig'],
            'mounts': sorted(inspect['Mounts'], key=lambda m: m['Destination'])}


def flag(args, name):
    need(args.count(name) == 1 and not any(v.startswith(name + '=') for v in args),
         'missing/duplicate/alternate engine flag: ' + name)
    index = args.index(name)
    need(index + 1 < len(args), 'missing engine flag value')
    return index + 1


def proposed_args(args, gmu=GMU_REVIEWED, checkpoint=None):
    # The copy is NOT dead code now that nothing below mutates: `make_plan` assigns
    # this result into a payload that is then handed to Docker, and returning the
    # caller's own list would alias the live source container's `Config.Cmd`.
    args = args.copy()
    #: 435: any reviewed checkpoint's model, not one literal (CHECKPOINTS)
    need(any(args[0] == c.model for c in CHECKPOINTS.values()), 'model mismatch')
    # `gmu` DEFAULTS TO THE CURRENT REVIEWED VALUE and is still a DRIFT TRIPWIRE, not
    # a knob: it must name a reviewed, dated entry, so a caller cannot invent a
    # utilisation by passing one. A tripwire has a direction -- while this value was
    # hard-coded at 0.753 it correctly refused a `capture` of the engine this very tool
    # had produced, and the repair for that is to move the reviewed value in the SAME
    # push as the argv (the tooling half of the argv-sweep rule), never to loosen the
    # check. What a dated TABLE adds is the other direction: a frozen record replayed
    # under its own baseline is not drift. See GMU_BASELINES.
    #   NEITHER s5.1 nor s5.3 of docs/results/130-phase-a-arming.md records this move of
    # the TOOLING baseline, nor the table: both postdate those sections, and the comments
    # here are their record.
    need(gmu in GMU_BASELINES.values(), 'unreviewed --gpu-memory-utilization baseline')
    fixed = {'--max-model-len': '262144', '--kv-cache-dtype': 'fp8',
             '--mamba-ssm-cache-dtype': 'bfloat16', '--max-num-seqs': '4',
             '--max-num-batched-tokens': '2048', '--scheduling-policy': 'priority',
             '--host': '127.0.0.1', '--port': '18300',
             '--served-model-name': 'qwen3.8-flash-next',
             '--gpu-memory-utilization': gmu}
    for name, value in fixed.items():
        need(args[flag(args, name)] == value, 'baseline drift at ' + name)
    need('--enable-log-requests' in args and '--enable-prompt-tokens-details' in args,
         'required logging flags absent')
    need(not any('speculative' in a for a in args), 'baseline must have MTP off')
    # Do not accidentally persist API credentials or unrelated unreviewed flags.
    # `--mm-processor-cache-gb` is the LIVE engine's own reviewed argument: the
    # 2026-09-23 boot added it through the recreate script's D9 transform
    # (deploy/qwen38-mia-recreate.sh) and the results that reviewed that boot
    # carry it. This allowlist exists to refuse UNREVIEWED arguments, so
    # refusing the engine's own is the allowlist failing its purpose rather
    # than serving it: before this line `proposed_args` raised on the live
    # argv at the walk, before any flag VALUE was compared, so no capture of
    # the running container could succeed at all (task 130, entry 37).
    # Its value is closed to '0' below. PRESENCE IS NOT REQUIRED and must not
    # be, which is why the name is here and not in `fixed` above: check_live.py
    # replays a reviewed historical MTP0 baseline of 39 tokens that PREDATES
    # this flag, and requiring presence would refuse it. check_live.py is
    # collected by no gate, so that breakage would have been silent.
    #   That reasoning still holds for PRESENCE. The companion problem -- the same
    # 39-token record being refused on 'baseline drift at --gpu-memory-utilization'
    # once the reviewed value moved past it -- is fixed by GMU_BASELINES above and not
    # by touching the record: check_live.py replays it under '2026-09-22', the baseline
    # it was frozen under, and a 41-token live shape under '2026-10-02'.
    value_flags = set(fixed) | {'--compilation-config', '--tensor-parallel-size',
        '--load-format', '--safetensors-load-strategy', '--reasoning-parser',
        '--tool-call-parser', '--distributed-executor-backend',
        '--mm-processor-cache-gb'}
    switches = {'--enable-log-requests', '--enable-prompt-tokens-details',
                '--enable-chunked-prefill', '--enable-auto-tool-choice'}
    i = 1
    while i < len(args):
        item = args[i]
        if item in value_flags:
            flag(args, item)
            i += 2
        elif item in switches:
            need(args.count(item) == 1, 'duplicate engine switch')
            i += 1
        else:
            raise ValueError('unreviewed engine argument; value withheld')
    ci = flag(args, '--compilation-config')
    comp = json.loads(args[ci])
    need(comp == {'mode': 0, 'cudagraph_mode': 'FULL_DECODE_ONLY',
                  'cudagraph_capture_sizes': [1, 2, 3, 4]}, 'baseline capture config drift')
    # Closed to '0' when present, and only when present: see the note on
    # `value_flags` above for why presence is not required.
    if '--mm-processor-cache-gb' in args:
        need(args[flag(args, '--mm-processor-cache-gb')] == '0',
             'baseline drift at --mm-processor-cache-gb')
    # THIS FUNCTION PROPOSES NOTHING. It returns its argument unchanged, and that is
    # the honest statement of what a `capture` taken today plans to change about the
    # engine: nothing. The single mutation it used to carry here,
    # `args[flag(args, '--gpu-memory-utilization')] = '0.700'`, became a NO-OP the
    # moment `fixed` above moved to 0.700, and a no-op delta left in place is a lie
    # about what the plan changes, so it is gone rather than kept as decoration.
    #   What remains is a pure VALIDATOR, and that is the whole of its contract: the
    # walk above raises ValueError('unreviewed engine argument; value withheld') for
    # any argument not reviewed, `fixed` and the `--compilation-config` and
    # `--mm-processor-cache-gb` checks refuse any drift from the reviewed baseline, and
    # `compare_candidate` below still compares this function's whole-object result
    # against the candidate -- an identity check now instead of a one-token diff, and
    # no weaker for it, because the equality it enforces is unchanged.
    #   A FUTURE DELTA GOES BACK HERE, below the walk, and `fixed` moves in the SAME
    # push. Proposing a delta from a baseline that still carries the superseded value
    # is the exact fault recorded above.
    #
    # `--memory` is not part of any of this and never was. It stays at 96g, asserted in
    # `make_plan` below as a HostConfig invariant: --memory caps the container's
    # host-RAM cgroup, while --gpu-memory-utilization is vLLM's share of the unified
    # device pool, so tightening the cgroup cap while freeing device headroom would be
    # an unrequested second change whose only effect is added OOM risk.
    # deploy/qwen38-mia-recreate.sh carries the served pair as GMU_SERVED (0.700, the
    # enforced gate and not the source of the argv) and MEM_SERVED (96g, kept as
    # PROVENANCE ONLY and explicitly no longer derived from GMU). GREP THOSE SYMBOLS,
    # never a line number: that file's lines moved three times in the two days around
    # this change. At d05ff05a they were :651 and :655.
    #
    # 435: THE ONE DELTA, and the push that adds it moves nothing else. A plan
    # that names a checkpoint proposes its model argument; every other token is
    # the source's, validated above. `checkpoint=None` proposes nothing, which is
    # the replay contract check_live.py holds this function to.
    if checkpoint is not None:
        args[0] = checkpoint.model
    return args


#: THE LIVE ENGINE'S DIGEST, read from gx10-1's own stage 2 inspect
#: (`bench/194/stage2/live_inspect.json`: `/qwen38-flash`, entrypoint
#: `['vllm','serve']`, 12 mounts) rather than typed from memory.
D9D10_DIGEST = 'sha256:d464f3b466fa9c45ddbff8a812e80564503b6879a9fd95c1a47514f3f0df5a4a'

#: The successor's digest. A DIGEST AND NOT THE DATED ALIAS: `nightly-20261015`
#: names the same image in the registry and does NOT exist locally -- a digest
#: pull sets no tag, `RepoTags` is `[]` and `docker inspect eugr/spark-vllm-b12x`
#: answers "no such object" (gx10-1, 2026-10-16). A spec keyed on the alias
#: would match nothing on the box it is for.
B12X_DIGEST = ('sha256:03a956544e9f9b4b7ba91690469fbe7848bdbef29a7d2e0f5788368467bb3595')

#: **THE QUALIFICATION FIXTURE'S DIGEST.** `check_live.py` replays the frozen
#: d9d10 qualification against a synthetic image id (`'sha256:' + 'a' * 64`,
#: its `:193`). That harness is NOT to be edited -- it is the generator behind
#: the `immutable-*` records -- so the fixture's id is declared HERE, mapped to
#: the very same d9d10 Spec object it is a replay of. Discovered the way these
#: things should be: the records test went red the moment the lookup started
#: refusing unknown images, which is the lookup working.
FIXTURE_DIGEST = 'sha256:' + 'a' * 64

_D9D10 = Spec(
        'd9d10',
        entrypoint=['vllm', 'serve'],
        module_binds=9,
        mount_count=12,
        extra_destinations=('/root/draft_vocab.txt', '/root/.cache/huggingface',
                            '/root/.cache/vllm'),
        env_allow=ENV_ALLOW,
        env_introduce=ENV_INTRODUCED,
        memory_bytes=96 * 1024**3,
        restart_policy={'Name': 'unless-stopped', 'MaximumRetryCount': 0},
        gmu_baselines=GMU_BASELINES,
        expected_block=1600,
        provenance='the engine qualified 2026-09-22 and cut over 2026-10-02; '
                   'these are the literals make_plan has always asserted',
)

SPECS = {
    D9D10_DIGEST: _D9D10,
    #: THE SAME OBJECT, not a copy: the fixture replays this shape, so a change
    #: to the engine's reviewed spec must reach the replay or the harness would
    #: certify a shape nothing runs.
    FIXTURE_DIGEST: _D9D10,
    B12X_DIGEST: Spec(
        'b12x',
        pending='results 194 stage 3 -- no stand-in has SERVED yet, so every '
                'value but the digest would be invented. Two attempts died '
                '(PLE backend, then state_dtype) and the card\'s serve line '
                'holds five further divergences; the argv count and the mount '
                'count have each already changed once since the first reading.',
        provenance='pending results 194 stage 3\'s final inspect',
    ),
}


def spec_for(image_digest):
    """The reviewed spec for this image, or a refusal that NAMES the image.

    Fail-closed on an unknown image: a tool that fell back to the one spec it
    knows would assert the OLD engine's shape against a new one and refuse it
    for the wrong reason -- which is what happens today and is why this table
    exists.
    """
    spec = SPECS.get(image_digest)
    need(spec is not None,
         'no reviewed spec for image ' + str(image_digest)[:19] + '...; '
         'add one from a stand-in that has served, never from a guess')
    need(spec.pending is None,
         'the ' + spec.name + ' spec is PENDING (' + str(spec.pending) + ')')
    return spec


def make_plan(source, image, expected_image, host, gmu=GMU_REVIEWED, checkpoint=None):
    need(source['Name'] == '/qwen38-flash' and source['State']['Running'],
         'capture requires the running named baseline')
    need(source['Image'] == image['Id'] == expected_image, 'image identity mismatch')
    #: THE SPEC IS CHOSEN BY THE IMAGE, BEFORE ANYTHING IS ASSERTED ABOUT IT
    #: (196). Every `need` below that carried a d9d10 literal now reads the
    #: spec, so a new engine is refused for being PENDING rather than for
    #: failing the OLD engine's shape -- two different answers that used to
    #: arrive as the same message.
    spec = spec_for(expected_image)
    config = source['Config']
    need(config['Entrypoint'] == spec.entrypoint, 'entrypoint drift')
    need(source['Path'] == 'vllm' and source['Args'] == ['serve'] + config['Cmd'],
         'effective command differs from Config')
    live_env = env_map(config['Env'])
    base_env = env_map(image['Config'].get('Env'))
    need(not any(k.endswith(('TOKEN', 'API_KEY', 'SECRET')) for k in live_env),
         'credential environment unsupported; values withheld')
    need(set(base_env) <= set(live_env), 'image environment entries were removed')
    #: 435: the source's (Cmd[0], table) pair is one reviewed checkpoint, and
    #: the allowlist's table value is THAT checkpoint's, not a literal.
    env_allow = dict(spec.env_allow)
    source_ckpt = target = None
    if TABLE_KEY in env_allow:
        source_ckpt = checkpoint_of(config['Cmd'][0], live_env.get(TABLE_KEY))
        env_allow[TABLE_KEY] = source_ckpt.table_dir
        target = checkpoint_named(checkpoint) if checkpoint else source_ckpt
    else:
        need(checkpoint is None, 'this spec carries no checkpoint table')
    planned_env = dict(live_env)
    if target is not None:
        planned_env[TABLE_KEY] = target.table_dir
    #: 844: a reviewed introduction is an allowlisted key at its allowlisted
    #: value, never a key of its own; absent from the source, it is planned.
    need(all(env_allow.get(k) == v for k, v in spec.env_introduce.items()),
         'an introduced key is not allowlisted at its value')
    introduced = {k: v for k, v in sorted(spec.env_introduce.items()) if k not in live_env}
    planned_env.update(introduced)
    overrides = []
    for key, value in live_env.items():
        if key in env_allow:
            need(value == env_allow[key], 'allowlisted environment drift: ' + key)
        if key not in base_env or base_env[key] != value:
            need(key in env_allow, 'unreviewed environment override; values withheld')
    for key, value in planned_env.items():
        if key not in base_env or base_env[key] != value:
            overrides.append(key + '=' + value)
    for key, value in env_allow.items():
        if key in introduced:
            continue
        need(live_env.get(key) == value, 'required environment absent: ' + key)
    hc = source['HostConfig']
    need(hc['NetworkMode'] == 'host' and hc['IpcMode'] == 'host', 'network/IPC drift')
    need(not hc.get('Privileged') and not hc.get('AutoRemove'), 'unsafe container lifecycle')
    need(not hc.get('PortBindings') and not hc.get('PublishAllPorts'), 'port publishing drift')
    need(
        not hc.get("ContainerIDFile") and not hc.get("VolumesFrom"), "unreviewed host side effects"
    )
    need(not hc.get('LogConfig', {}).get('Config') or hc.get('LogConfig') == LOG_CONFIG,
         'custom log options require separate review')
    need(hc['RestartPolicy'] == spec.restart_policy,
         'baseline restart policy must be qualified unless-stopped')
    need(hc['Memory'] == hc['MemorySwap'] == spec.memory_bytes, 'memory budget drift')
    mounts = source['Mounts']
    modules = [m for m in mounts if m['Destination'].startswith(PKG)]
    need(len(modules) == spec.module_binds,
         'expected ' + str(spec.module_binds) + ' module mounts for ' + spec.name)
    stage = None
    for mount in modules:
        p = Path(mount['Source'])
        need(mount['Type'] == 'bind' and mount['RW'] is False and p.suffix == '.py',
             'modules must be exact read-only file binds')
        need(p.is_relative_to(ROOT) and '..' not in p.parts and 'files' in p.parts,
             'module outside persistent stage')
        current = Path(*p.parts[:p.parts.index('files')])
        need(stage is None or stage == current, 'modules use multiple stages')
        stage = current
    allowed_destinations = {m['Destination'] for m in modules} | spec.extra_destinations
    need(len(mounts) == spec.mount_count
         and len({m['Destination'] for m in mounts}) == spec.mount_count
         and all(m['Destination'] in allowed_destinations and m['Type'] == 'bind' for m in mounts),
         'unreviewed mount destinations/types')
    #: GUARDED BY THE SPEC'S OWN DESTINATIONS: the b12x image has no
    #: `draft_vocab.txt` mount (its only consumer `VLLM_MTP_DRAFT_VOCAB` has 0
    #: occurrences in that build's envs.py, against a control of 2 for a
    #: sibling knob), and a `next()` over an empty match raises StopIteration
    #: instead of refusing with a sentence.
    if '/root/draft_vocab.txt' in spec.extra_destinations:
        need(next(m for m in mounts
                  if m['Destination'] == '/root/draft_vocab.txt')['RW'] is False,
             'draft vocabulary must be read-only')
    # Keep all host settings and mounts, without reconstructing a subset of CLI flags.
    payload = copy.deepcopy(config)
    payload['Image'] = expected_image
    payload['Env'] = overrides  # Docker inherits unchanged defaults from the pinned image.
    payload['Cmd'] = proposed_args(config['Cmd'], gmu, target)
    payload['HostConfig'] = copy.deepcopy(hc)
    payload['HostConfig']['RestartPolicy'] = {'Name': 'no', 'MaximumRetryCount': 0}
    payload['HostConfig']['LogConfig'] = copy.deepcopy(LOG_CONFIG)  # 371
    # `gmu_baseline` is what makes this plan replayable later: `compare_candidate`
    # reads it back instead of assuming today's reviewed value, so a plan captured
    # before a cutover still compares against the engine it was captured from.
    plan = {'schema': 1, 'owner_host': host, 'source_id': source['Id'],
            'gmu_baseline': gmu,
            'source_behavior_sha256': digest(behavior(source)),
            'image_id': expected_image, 'image_config_sha256': digest(image['Config']),
            'stage': str(stage), 'memwatch': str(stage / 'files/memwatch.sh'),
            'candidate_name': 'qwen38-flash-d9d10-' + source['Id'][:12],
            'payload': payload, 'expected_block': spec.expected_block,
            'note': 'owner-local capture; no deployment/quality/performance claim'}
    #: 435: only a CHANGE of checkpoint adds keys, so the same-checkpoint plan
    #: is the pre-435 plan byte for byte (the immutable fixture records hold it).
    if target is not None and target is not source_ckpt:
        plan['checkpoint'] = {'name': target.name, 'model': target.model,
                              'ple_table_dir': target.table_dir}
        plan['delta'] = [
            {'field': 'Cmd[0]', 'live': config['Cmd'][0], 'plan': target.model},
            {'field': 'Env.' + TABLE_KEY, 'live': live_env[TABLE_KEY],
             'plan': target.table_dir},
        ]
    #: 844: only an ABSENT key adds this field, so a plan captured from an engine
    #: that already carries both is the pre-844 plan's shape.
    if introduced:
        plan['env_introduced'] = introduced
    return plan


def compare_candidate(source, candidate, plan):
    # The baseline comes from the PLAN, never from today's reviewed value: this is
    # the half of the fix that `boot_actor.py` gets for free, since it calls this
    # with a plan it loaded from disk and cannot know what was reviewed when.
    # Fail-closed on a plan written before the key existed, rather than defaulting:
    # such a plan was captured at 0.753 and silently comparing it at 0.700 is the
    # exact confusion this key exists to prevent.
    need('gmu_baseline' in plan, 'plan predates the dated baseline table; recapture')
    expected = copy.deepcopy(behavior(source))
    expected['config']['Image'] = plan['image_id']
    #: 435: the plan's checkpoint, when it names one, is the reviewed delta:
    #: Cmd[0] and the table dir, and the comparison below allows nothing else.
    target = checkpoint_named(plan['checkpoint']['name']) if 'checkpoint' in plan else None
    if target is not None:
        need(plan['checkpoint'] == {'name': target.name, 'model': target.model,
                                    'ple_table_dir': target.table_dir},
             'plan checkpoint differs from the reviewed table')
        expected['config']['Env'][TABLE_KEY] = target.table_dir
    #: 844: the introduced keys come from the PLAN, checked against today's
    #: reviewed table, so a plan that introduces anything else is refused.
    introduced = plan.get('env_introduced', {})
    need(all(ENV_INTRODUCED.get(k) == v for k, v in introduced.items()),
         'plan introduces environment outside the reviewed table')
    need(not set(introduced) & set(env_map(source['Config'].get('Env'))),
         'plan introduces a key the baseline already carries')
    expected['config']['Env'].update(introduced)
    expected['config']['Cmd'] = proposed_args(source['Config']['Cmd'], plan['gmu_baseline'],
                                              target)
    expected['host']['RestartPolicy'] = {'Name': 'no', 'MaximumRetryCount': 0}
    expected['host']['LogConfig'] = copy.deepcopy(LOG_CONFIG)  # 371: the reviewed delta
    actual = copy.deepcopy(behavior(candidate))
    # Moby v28.3.3 daemon/daemon_unix.go:351-354 defaults nil to false.
    # Compare only this documented default; retain raw capture/recheck digests.
    for observed in (expected, actual):
        host = observed['host']
        need('OomKillDisable' in host and
             (host['OomKillDisable'] is None or host['OomKillDisable'] is False),
             'OomKillDisable must be explicit null or false')
        host['OomKillDisable'] = False
    need(actual == expected, 'stopped candidate differs from baseline outside the reviewed delta')
    need(candidate['Path'] == 'vllm' and candidate['Args'] == ['serve'] + expected['config']['Cmd'],
         'candidate effective command differs')
    need(not candidate['State']['Running'], 'candidate must still be stopped')


def _mount_source(source, destination):
    return Path(next(m["Source"] for m in source["Mounts"] if m["Destination"] == destination))


def _checkpoint_layout(plan, source):
    """Where the plan's checkpoint lives on THIS host, read from the plan's own
    fields (435): the model is `payload.Cmd[0]`; the table dir is the plan's
    `checkpoint` when it changes one, else the source's (a same-checkpoint plan
    copies it, and the image may carry it as a default the payload omits)."""
    model = plan['payload']['Cmd'][0]
    table_dir = (plan.get('checkpoint') or {}).get('ple_table_dir') \
        or env_map(source['Config']['Env']).get(TABLE_KEY)
    ckpt = checkpoint_of(model, table_dir)
    hf = _mount_source(source, HF_CTR)
    if ckpt.revision is not None:
        hub = hf / 'hub' / ('models--' + model.replace('/', '--'))
        ref = hub / 'refs/main'
        snap = hub / 'snapshots' / ckpt.revision
        paths = [ref]
    else:
        need(model.startswith(HF_CTR + '/hub/') and '..' not in model.split('/'),
             'snapshot path outside the hub bind')
        ref = None
        snap = hf / model[len(HF_CTR) + 1:]
        paths = []
    paths += [snap / 'config.json', snap / 'chat_template.jinja', snap / 'tokenizer_config.json']
    need(table_dir.startswith(VLLM_CTR + '/') and '..' not in table_dir.split('/'),
         'packed table outside the vLLM cache bind')
    table = _mount_source(source, VLLM_CTR) / table_dir[len(VLLM_CTR) + 1:] / PLE_TABLE_FILE
    return ckpt, paths, ref, (table, ckpt.table_bytes)


def checkpoint_receipt_paths(plan, source):
    """The checkpoint's receipted small files, and its table with its size."""
    _, paths, _, table = _checkpoint_layout(plan, source)
    return paths, table


def file_receipts(plan, source):
    paths = [Path(m['Source']) for m in source['Mounts'] if m['Destination'].startswith(PKG)
             or m['Destination'] == '/root/draft_vocab.txt']
    paths += [Path(plan['memwatch']), Path(plan['stage']) / '.t58-stage']
    ckpt, ckpt_paths, ref, (table, table_bytes) = _checkpoint_layout(plan, source)
    paths += ckpt_paths
    receipts = {}
    for p in paths:
        need(not any(x.is_symlink() for x in (p, *p.parents)), 'symlinked runtime file refused')
        st = p.stat()
        need(stat.S_ISREG(st.st_mode) and 0 < st.st_size <= 1_000_000,
             'runtime file must be small and regular (size checked before read)')
        data = p.read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        if str(p) == plan['memwatch']:
            need(sha == MEMWATCH_SHA, 'watchdog differs from pinned recipe')
        if p.name == '.t58-stage':
            need(('commit ' + MIA) in data.decode().splitlines(), 'stage commit mismatch')
        if ref is not None and p == ref:
            need(data == ckpt.revision.encode(), 'checkpoint revision/ref mismatch')
        receipts[str(p)] = [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, sha]
    # The PLE table is stat-only: never read/hash a large model artifact here.
    st = table.stat()
    need(
        stat.S_ISREG(st.st_mode) and st.st_size == table_bytes,
        "packed PLE table missing/size mismatch",
    )
    receipts[str(table)] = [
        st.st_dev,
        st.st_ino,
        st.st_size,
        st.st_mtime_ns,
        "STAT_ONLY_NOT_REHASHED",
    ]
    return receipts


def candidate_receipt(plan, candidate_id, source=None):
    """What `create-stopped` writes (435): the candidate, the plan's digest, the
    two checkpoint fields, and the diff from the live argv -- `[]` for a plan
    that changes nothing, else exactly `Cmd[0]` and the table dir."""
    table = (plan.get('checkpoint') or {}).get('ple_table_dir') \
        or env_map(plan['payload']['Env']).get(TABLE_KEY) \
        or (env_map(source['Config']['Env']).get(TABLE_KEY) if source else None)
    return {'candidate_id': candidate_id, 'plan_sha256': digest(plan),
            'model': plan['payload']['Cmd'][0], 'ple_table_dir': table,
            'delta': copy.deepcopy(plan.get('delta', []))}


class UnixHTTP(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect('/var/run/docker.sock')


class Docker:
    def call(self, method, path, body=None):
        conn = UnixHTTP('localhost', timeout=30)
        data = None if body is None else json.dumps(body).encode()
        conn.request(method, path, data, {'Content-Type': 'application/json'})
        response = conn.getresponse()
        data = response.read()
        conn.close()
        need(
            200 <= response.status < 300,
            "local Docker API rejected operation, HTTP " + str(response.status),
        )
        return json.loads(data) if data else None

    def container(self, identity):
        need(identity.replace('-', '').isalnum(), 'invalid container identifier')
        return self.call('GET', '/containers/' + identity + '/json')

    def image(self, identity):
        need(identity.startswith('sha256:') and len(identity) == 71, 'expected image ID required')
        return self.call('GET', '/images/' + identity + '/json')


def capture(docker, expected_image, host, checkpoint=None):
    source = docker.container('qwen38-flash')
    image = docker.image(expected_image)
    plan = make_plan(source, image, expected_image, host, checkpoint=checkpoint)
    plan['files'] = file_receipts(plan, source)
    plan['captured_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    return plan


def recheck(docker, plan, host, allow_stopped_restart_no=False):
    need(plan['owner_host'] == host, 'plan belongs to another host')
    source = docker.container(plan['source_id'])
    observed = behavior(source)
    # A failed supervised rollback leaves the baseline stopped with policy no.
    # Only that exact, stopped state may be normalized for a rollback retry;
    # every other setting and every file receipt must still match capture.
    if (allow_stopped_restart_no and not source['State']['Running']
            and observed['host']['RestartPolicy'] == {'Name': 'no', 'MaximumRetryCount': 0}):
        observed = copy.deepcopy(observed)
        observed['host']['RestartPolicy'] = {'Name': 'unless-stopped', 'MaximumRetryCount': 0}
    need(
        digest(observed) == plan["source_behavior_sha256"], "baseline config changed since capture"
    )
    need(
        digest(docker.image(plan["image_id"])["Config"]) == plan["image_config_sha256"],
        "image metadata changed",
    )
    need(file_receipts(plan, source) == plan['files'], 'runtime file changed since capture')
    return source


def create_stopped(docker, plan, host):
    source = recheck(docker, plan, host)
    candidate_id = docker.call(
        "POST", "/containers/create?name=" + plan["candidate_name"], plan["payload"]
    )["Id"]
    try:
        candidate = docker.container(candidate_id)
        compare_candidate(source, candidate, plan)
        recheck(docker, plan, host)
    except Exception:
        # Only our newly-created, stopped candidate; never the rollback baseline.
        docker.call('DELETE', '/containers/' + candidate_id)
        raise
    return candidate_id


# ============================================================ TASK 435
#
# **THE ENGINE ENDS NAMED `qwen38-flash`, BY RENAME, AND NOTHING IS REMOVED.**
# OPERATIONAL.md's cutover (2026-10-02) was four hand commands; these are the
# tool's own. `cutover` re-proves the plan, the baseline and the stopped
# candidate exactly as `check-stopped` does, BEFORE touching anything; then
# stops the baseline by id (30 s), renames it `qwen38-flash-rollback-<id12>`
# and the candidate `qwen38-flash`, and reads both names back. The candidate is
# left STOPPED: `boot_actor.py` (hexapod-d9d10-policy) starts it. The way back,
# `rollback-rename`, needs both containers stopped, renames the candidate
# `qwen38-flash-rejected-<id12>` and the baseline `qwen38-flash`, and leaves the
# start to `boot_actor.py --rollback`. Only POST stop and POST rename are sent.


def _rename(docker, cid, name):
    docker.call('POST', '/containers/' + cid + '/rename?name=' + name)
    need(docker.container(cid)['Name'] == '/' + name, 'rename did not read back: ' + name)


def cutover(docker, plan, receipt, host):
    need(plan.get('schema') == 1, 'cutover is the d9d10 route; a successor runs under its name')
    need(receipt['plan_sha256'] == digest(plan), 'plan changed after create')
    source = recheck(docker, plan, host)
    candidate = docker.container(receipt['candidate_id'])
    compare_candidate(source, candidate, plan)
    need(source['Name'] == '/qwen38-flash', 'the baseline is not the canonical qwen38-flash')
    need(candidate['Name'] == '/' + plan['candidate_name'], 'candidate name drift')
    sid, cid = plan['source_id'], receipt['candidate_id']
    if source['State']['Running']:
        docker.call('POST', '/containers/' + sid + '/stop?t=30')
        need(not docker.container(sid)['State']['Running'], 'baseline did not stop')
    old_name = 'qwen38-flash-rollback-' + sid[:12]
    _rename(docker, sid, old_name)
    _rename(docker, cid, 'qwen38-flash')
    return {'source': old_name, 'candidate': 'qwen38-flash'}


def rollback_rename(docker, plan, receipt, host):
    need(plan.get('schema') == 1, 'rollback-rename is the d9d10 route')
    need(receipt['plan_sha256'] == digest(plan), 'plan changed after create')
    need(plan['owner_host'] == host, 'plan belongs to another host')
    sid, cid = plan['source_id'], receipt['candidate_id']
    source, candidate = docker.container(sid), docker.container(cid)
    need(not source['State']['Running'] and not candidate['State']['Running'],
         'both containers must be stopped before the way-back renames')
    need(candidate['Name'] == '/qwen38-flash'
         and source['Name'] == '/qwen38-flash-rollback-' + sid[:12],
         'the containers are not in the cutover\'s names')
    rejected = 'qwen38-flash-rejected-' + cid[:12]
    _rename(docker, cid, rejected)
    _rename(docker, sid, 'qwen38-flash')
    return {'candidate': rejected, 'source': 'qwen38-flash'}


# ======================================================= TASK 395 STAGE (ii)
#
# **A SUCCESSOR ENGINE IS BUILT FROM ITS REVIEWED SPEC; IT IS NEVER A COPY OF
# THE SOURCE.** Everything above this line makes a candidate by copying the
# live container's whole Config/HostConfig and changing a reviewed delta, which
# is right for re-creating the SAME engine and cannot express a different one:
# a different image, model, argv, env and mounts is not a delta of the d9d10
# container, it is another container. Stage (i) of brief 395 found exactly that
# (`capture`, `create-stopped`, `check-stopped`, nothing that could take a new
# image). So the successor route below:
#
#   * reads the running `/qwen38-flash` ONLY for three things -- that it is the
#     named baseline on the reviewed d9d10 image, Tier A's `--host`/`--port`
#     from ITS argv (CLAUDE.md: the port comes from the live argv), and the
#     pinned memwatch recipe from its stage -- and records its behaviour digest
#     so the baseline is re-proved unchanged before every later step;
#   * builds the candidate's Docker create payload from `SUCCESSOR_SPECS`, a
#     closed table: image digest, argv, the env overrides, two binds, the
#     memory cap, the log bound, restart `no`;
#   * gives the candidate ITS OWN NAME. The `qwen38-flash*` containers are the
#     way back and are never removed, recreated or renamed (brief 395, Ryan's
#     decisions 152/153), so nothing is renamed and the boot actor starts the
#     candidate under its own name;
#   * receipts the files the candidate opens: small ones by sha256, the shards
#     and other large artefacts by size only (never hashed here, as above).
#
# The spec's values are the ones the stage (i) engine SERVED with on gx10-1
# (`bench/395/gx10-1/a2-dflash5.start.txt`, 2026-11-08T01:00:28Z), with the
# two bench-only values moved: `--port`/`--host` from the live argv instead of
# 18395, and `--gpu-memory-utilization` 0.33 instead of the bench's 0.30 (the
# sizing is in docs/results/395-gemma4-nvfp4a16.md stage (ii) and the window
# plan: 4.8x concurrency at 262,144 with DFlash against `--max-num-seqs 4`).
GEMMA4_DIGEST = 'sha256:a0dfdeea1d42d4201c82d9bb44f2f4bb1ac2ef5aea196e9e0d1007a2834d2f70'
GEMMA4_MODEL = 'nvidia/Gemma-4-26B-A4B-NVFP4'
GEMMA4_REV = 'a19cfe00be84568a6867111c9a68c9c44fdcffe6'
DFLASH_MODEL = 'z-lab/gemma-4-26B-A4B-it-DFlash'
DFLASH_REV = '77d4202772dfe50b2396ec7bac9cfffc7b9e7057'
GEMMA4_HF = '/home/ryan/bench-archive/395/hf'
GEMMA4_TEMPLATES = '/home/ryan/bench-archive/395/templates'
GEMMA4_TEMPLATE = 'gemma4-google-canonical-2026-07-09.jinja'
#: Google's canonical template, served by `--chat-template` (results 395, item 2).
GEMMA4_TEMPLATE_SHA = 'ae53464bf3be25802b3a5b37def7fd89667067d7577049b3b2d74c4d8de4c6d4'


def _gemma4_argv():
    spec = json.dumps({'method': 'dflash', 'model': DFLASH_MODEL, 'revision': DFLASH_REV,
                       'num_speculative_tokens': 5}, separators=(',', ':'))
    return [GEMMA4_MODEL, '--revision', GEMMA4_REV,
            '--served-model-name', 'gemma-4-26b-a4b-nvfp4',
            '--quantization', 'modelopt_fp4',
            '--enable-prefix-caching', '--enable-chunked-prefill', '--async-scheduling',
            '--enable-auto-tool-choice', '--tool-call-parser', 'gemma4',
            '--reasoning-parser', 'gemma4',
            '--max-model-len', '262144', '--gpu-memory-utilization', '0.33',
            '--max-num-seqs', '4', '--max-num-batched-tokens', '2560',
            '--kv-cache-dtype', 'fp8', '--enable-prompt-tokens-details',
            '--scheduling-policy', 'priority', '--mm-processor-cache-gb', '0',
            '--load-format', 'safetensors', '--safetensors-load-strategy', 'lazy',
            '--distributed-executor-backend', 'mp', '--tensor-parallel-size', '1',
            '--chat-template', '/templates/' + GEMMA4_TEMPLATE,
            '--speculative-config', spec]


def _snap(repo, rev, name):
    return (GEMMA4_HF + '/hub/models--' + repo.replace('/', '--') + '/snapshots/'
            + rev + '/' + name)


class Successor:
    """One fresh engine's reviewed shape. Every value is a literal here."""

    def __init__(self, name, *, image, candidate_name, argv, env, binds, memory_bytes,
                 served_model_name, expected_block, hashed, sized, provenance):
        self.name = name
        self.image = image
        self.candidate_name = candidate_name
        self.argv = argv
        self.env = env
        self.binds = binds
        self.memory_bytes = memory_bytes
        self.served_model_name = served_model_name
        self.expected_block = expected_block
        self.hashed = hashed
        self.sized = sized
        self.provenance = provenance


SUCCESSOR_SPECS = {
    'gemma4': Successor(
        'gemma4',
        image=GEMMA4_DIGEST,
        candidate_name='gemma4-a4b',
        argv=_gemma4_argv(),
        #: Loopback for vLLM's internal sockets under host networking
        #: (checklist item 3; results 58 D8), and the hub offline: the
        #: revision is pinned on the argv and the snapshot is on the disk.
        #: 844: and vLLM's usage-stats reporter off by both of its own switches.
        env={'HF_HUB_OFFLINE': '1', 'VLLM_HOST_IP': '127.0.0.1', 'GLOO_SOCKET_IFNAME': 'lo',
             **ENV_INTRODUCED},
        binds=[GEMMA4_HF + ':/root/.cache/huggingface',
               GEMMA4_TEMPLATES + ':/templates:ro'],
        #: The host-RAM cgroup cap stage (i) served under, both arms, 49 min:
        #: it charges anon and page cache, not the driver's unified pool (the
        #: live Qwen reads container=12.5 GiB under 96g with driver=86 GiB).
        memory_bytes=48 * 1024**3,
        served_model_name='gemma-4-26b-a4b-nvfp4',
        #: "kv lcm block sizes 32" on both stage (i) boots; every hit's
        #: cached_tokens a multiple of 32 (results 395, invariant 1).
        expected_block=32,
        hashed={
            GEMMA4_TEMPLATES + '/' + GEMMA4_TEMPLATE: GEMMA4_TEMPLATE_SHA,
            _snap(GEMMA4_MODEL, GEMMA4_REV, 'config.json'):
                '4e379cc809c617a49179a49140f553a2d6a5ec538ed480832b0c54f6ace43d98',
            _snap(GEMMA4_MODEL, GEMMA4_REV, 'hf_quant_config.json'):
                'fca2ea21cded31e6cff2c56ee83a162dcd5d3ff292cbf2f6083702e9fc324454',
            _snap(GEMMA4_MODEL, GEMMA4_REV, 'tokenizer_config.json'):
                '90c3a3ba5bf53818383a58e1a776cbcacd2a038d4812eaa373e1522f2d06f3df',
            _snap(GEMMA4_MODEL, GEMMA4_REV, 'generation_config.json'):
                'd4226bbe3117d2d253ba4609720ba82c6c4ce4627a9a6ae05387c78983ac03de',
            _snap(GEMMA4_MODEL, GEMMA4_REV, 'processor_config.json'):
                '32bdf45d2ad4cc29a0822ddd157a182de76644f0419a6228d151495256e9813c',
            _snap(DFLASH_MODEL, DFLASH_REV, 'config.json'):
                '713004fd22d3b912f2c9dba03b37349594804110d74427b2062dab25a8a4ba24',
        },
        sized={
            _snap(GEMMA4_MODEL, GEMMA4_REV, 'model-00001-of-00002.safetensors'): 10001865236,
            _snap(GEMMA4_MODEL, GEMMA4_REV, 'model-00002-of-00002.safetensors'): 8786620352,
            _snap(GEMMA4_MODEL, GEMMA4_REV, 'model.safetensors.index.json'): 4977046,
            _snap(GEMMA4_MODEL, GEMMA4_REV, 'tokenizer.json'): 32169626,
            _snap(DFLASH_MODEL, DFLASH_REV, 'model.safetensors'): 859384328,
        },
        provenance='brief 395 stage (i) arm B on gx10-1, 2026-11-08 (results 6afaa7d6)',
    ),
}

#: The fields of a successor candidate that are ASSERTED, by name, on top of
#: the whole-behaviour digest its receipt carries.
GPU_ALL = [{'Driver': '', 'Count': -1, 'DeviceIDs': None,
            'Capabilities': [['gpu']], 'Options': {}}]
RESTART_NO = {'Name': 'no', 'MaximumRetryCount': 0}
RESTART_KEPT = {'Name': 'unless-stopped', 'MaximumRetryCount': 0}


def successor_spec(name):
    spec = SUCCESSOR_SPECS.get(name)
    need(spec is not None, 'no reviewed successor spec named ' + str(name))
    return spec


def _argv_value(args, name):
    return args[flag(args, name)]


def make_successor_plan(source, image, expected_image, host, spec_name):
    """The successor's plan. Reads the baseline; copies none of it."""
    spec = successor_spec(spec_name)
    need(source['Name'] == '/qwen38-flash' and source['State']['Running'],
         'capture requires the running named baseline')
    need(source['Image'] == D9D10_DIGEST, 'baseline is not the reviewed d9d10 engine')
    need(expected_image == spec.image == image['Id'], 'image identity mismatch')
    need(image['Config'].get('Entrypoint') == ['vllm', 'serve'], 'successor entrypoint drift')
    base = source['Config']['Cmd']
    host_ip, port = _argv_value(base, '--host'), _argv_value(base, '--port')
    need(host_ip == '127.0.0.1' and port.isdigit(), 'baseline Tier A bind is not loopback')
    argv = list(spec.argv) + ['--host', host_ip, '--port', port]
    need(not any(a.startswith('--') and '=' in a for a in argv), 'successor argv form drift')
    base_env = env_map(image['Config'].get('Env'))
    need(not any(k.endswith(('TOKEN', 'API_KEY', 'SECRET')) for k in spec.env),
         'credential environment unsupported')
    overrides = [k + '=' + v for k, v in spec.env.items() if base_env.get(k) != v]
    stage = None
    for mount in source['Mounts']:
        if mount['Destination'].startswith(PKG):
            p = Path(mount['Source'])
            need(p.is_relative_to(ROOT) and 'files' in p.parts, 'module outside persistent stage')
            current = Path(*p.parts[:p.parts.index('files')])
            need(stage is None or stage == current, 'modules use multiple stages')
            stage = current
    need(stage is not None, 'baseline carries no runtime stage for the memwatch recipe')
    payload = {
        'Image': expected_image,
        'Entrypoint': ['vllm', 'serve'],
        'Cmd': argv,
        'Env': overrides,
        'HostConfig': {
            'NetworkMode': 'host', 'IpcMode': 'host',
            'Binds': list(spec.binds),
            'DeviceRequests': copy.deepcopy(GPU_ALL),
            'Memory': spec.memory_bytes, 'MemorySwap': spec.memory_bytes,
            'RestartPolicy': dict(RESTART_NO),
            'LogConfig': copy.deepcopy(LOG_CONFIG),
        },
    }
    return {'schema': 2, 'kind': 'successor', 'spec': spec.name, 'owner_host': host,
            'source_id': source['Id'], 'source_name': source['Name'],
            'source_behavior_sha256': digest(behavior(source)),
            'image_id': expected_image, 'image_config_sha256': digest(image['Config']),
            'stage': str(stage), 'memwatch': str(stage / 'files/memwatch.sh'),
            'candidate_name': spec.candidate_name, 'port': int(port), 'host_ip': host_ip,
            'served_model_name': spec.served_model_name,
            'payload': payload, 'expected_block': spec.expected_block,
            'note': 'owner-local successor capture; the baseline is read, never copied'}


def _mount_set(mounts):
    return sorted((m['Type'], m['Source'], m['Destination'], bool(m['RW'])) for m in mounts)


def _binds_as_mounts(binds):
    out = []
    for bind in binds:
        parts = bind.split(':')
        out.append(('bind', parts[0], parts[1], not (len(parts) > 2 and parts[2] == 'ro')))
    return sorted(out)


def compare_successor(candidate, plan, image, *, restart=RESTART_NO, running=False):
    """Every reviewed field of a successor candidate, asserted by name."""
    need(plan.get('schema') == 2 and plan.get('kind') == 'successor', 'not a successor plan')
    payload = plan['payload']
    config, hc = candidate['Config'], candidate['HostConfig']
    need(candidate['Name'] == '/' + plan['candidate_name'], 'candidate name drift')
    need(candidate['Image'] == plan['image_id'], 'candidate image drift')
    need(config.get('Entrypoint') == payload['Entrypoint'], 'candidate entrypoint drift')
    need(config.get('Cmd') == payload['Cmd'], 'candidate argv drift')
    need(candidate['Path'] == 'vllm' and candidate['Args'] == ['serve'] + payload['Cmd'],
         'candidate effective command differs')
    want_env = env_map(image['Config'].get('Env'))
    want_env.update(env_map(payload['Env']))
    need(env_map(config.get('Env')) == want_env, 'candidate environment drift; values withheld')
    need(hc.get('NetworkMode') == 'host' and hc.get('IpcMode') == 'host', 'network/IPC drift')
    need(not hc.get('Privileged') and not hc.get('AutoRemove'), 'unsafe container lifecycle')
    need(not hc.get('PortBindings') and not hc.get('PublishAllPorts'), 'port publishing drift')
    need(not hc.get('CapAdd') and not hc.get('VolumesFrom'), 'unreviewed host side effects')
    need(hc.get('Memory') == hc.get('MemorySwap') == payload['HostConfig']['Memory'],
         'memory budget drift')
    need(hc.get('DeviceRequests') == GPU_ALL, 'GPU request drift')
    need(hc.get('LogConfig') == LOG_CONFIG, 'log bound drift')
    need(hc.get('RestartPolicy') == restart, 'restart policy is not ' + restart['Name'])
    need(_mount_set(candidate['Mounts']) == _binds_as_mounts(payload['HostConfig']['Binds']),
         'unreviewed mount set')
    need(bool(candidate['State']['Running']) == running,
         'candidate must be ' + ('running' if running else 'stopped'))


def successor_receipts(plan):
    spec = successor_spec(plan['spec'])
    receipts = {}
    paths = dict(spec.hashed)
    paths[plan['memwatch']] = MEMWATCH_SHA
    for name, want in sorted(paths.items()):
        p = Path(name)
        need(not any(x.is_symlink() for x in (p, *p.parents)), 'symlinked runtime file refused')
        st = p.stat()
        need(stat.S_ISREG(st.st_mode) and 0 < st.st_size <= 1_000_000,
             'runtime file must be small and regular (size checked before read)')
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        need(sha == want, 'runtime file differs from its reviewed hash: ' + p.name)
        receipts[name] = [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, sha]
    for name, size in sorted(spec.sized.items()):
        p = Path(name)
        need(not any(x.is_symlink() for x in (p, *p.parents)), 'symlinked runtime file refused')
        st = p.stat()
        need(stat.S_ISREG(st.st_mode) and st.st_size == size,
             'model artefact missing or size mismatch: ' + p.name)
        receipts[name] = [st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns,
                          'STAT_ONLY_NOT_REHASHED']
    return receipts


def capture_successor(docker, expected_image, host, spec_name):
    source = docker.container('qwen38-flash')
    image = docker.image(expected_image)
    plan = make_successor_plan(source, image, expected_image, host, spec_name)
    plan['files'] = successor_receipts(plan)
    plan['captured_utc'] = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    return plan


def recheck_successor(docker, plan, host):
    """The baseline unchanged since capture (running or stopped), the image and
    the files unchanged. Returns (source, image)."""
    need(plan['owner_host'] == host, 'plan belongs to another host')
    source = docker.container(plan['source_id'])
    need(source['Name'] == plan['source_name'], 'baseline renamed since capture')
    need(digest(behavior(source)) == plan['source_behavior_sha256'],
         'baseline config changed since capture')
    image = docker.image(plan['image_id'])
    need(digest(image['Config']) == plan['image_config_sha256'], 'image metadata changed')
    need(successor_receipts(plan) == plan['files'], 'runtime file changed since capture')
    return source, image


def create_successor(docker, plan, host):
    _, image = recheck_successor(docker, plan, host)
    candidate_id = docker.call(
        'POST', '/containers/create?name=' + plan['candidate_name'], plan['payload'])['Id']
    try:
        candidate = docker.container(candidate_id)
        compare_successor(candidate, plan, image)
        recheck_successor(docker, plan, host)
    except Exception:
        # Only our newly-created, stopped candidate; never the baseline.
        docker.call('DELETE', '/containers/' + candidate_id)
        raise
    return candidate_id, digest(behavior(candidate))


def check_successor(docker, plan, receipt, host):
    need(receipt['plan_sha256'] == digest(plan), 'plan changed after create')
    _, image = recheck_successor(docker, plan, host)
    candidate = docker.container(receipt['candidate_id'])
    compare_successor(candidate, plan, image)
    need(digest(behavior(candidate)) == receipt['candidate_behavior_sha256'],
         'candidate changed since create')
    return candidate


def captured_line(plan):
    """What `capture` prints: the source, and the log bound the plan carries (371)."""
    log = plan['payload']['HostConfig']['LogConfig']
    return ('Captured allowlisted plan; source ID ' + plan['source_id']
            + '; log ' + log['Type'] + ' max-size=' + log['Config']['max-size']
            + ' max-file=' + log['Config']['max-file'] + '; no stage writes.')


def write_private(path, data):
    # Never overwrite an existing capture/receipt.
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as stream:
        json.dump(data, stream, indent=2)
        stream.write('\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    cap = sub.add_parser('capture')
    cap.add_argument('--expected-image', required=True)
    cap.add_argument('--out', required=True)
    #: 435: plan a reviewed checkpoint other than the source's (CHECKPOINTS)
    cap.add_argument('--checkpoint', choices=sorted(CHECKPOINTS))
    create = sub.add_parser('create-stopped')
    create.add_argument('--plan', required=True)
    create.add_argument('--receipt', required=True)
    check = sub.add_parser('check-stopped')
    check.add_argument('--plan', required=True)
    check.add_argument('--receipt', required=True)
    #: 435: the renames that end with the engine named qwen38-flash, and back
    for verb in ('cutover', 'rollback-rename'):
        renames = sub.add_parser(verb)
        renames.add_argument('--plan', required=True)
        renames.add_argument('--receipt', required=True)
    #: 395 stage (ii): the successor's capture. `create-stopped` and
    #: `check-stopped` read the plan's `schema` and take the matching route, so
    #: there is one create and one check verb for both kinds of plan.
    succ = sub.add_parser('capture-successor')
    succ.add_argument('--spec', required=True, choices=sorted(SUCCESSOR_SPECS))
    succ.add_argument('--expected-image', required=True)
    succ.add_argument('--out', required=True)
    args = parser.parse_args()
    docker, host = Docker(), socket.gethostname()
    if args.action == 'capture':
        plan = capture(docker, args.expected_image, host, args.checkpoint)
        write_private(args.out, plan)
        print(captured_line(plan))
        if 'delta' in plan:
            print('Checkpoint ' + plan['checkpoint']['name'] + '; delta from the live argv: '
                  + ', '.join(d['field'] for d in plan['delta']) + '.')
        if 'env_introduced' in plan:
            print('Introduced environment (844): '
                  + ', '.join(k + '=' + v for k, v in plan['env_introduced'].items()) + '.')
    elif args.action in ('cutover', 'rollback-rename'):
        plan = json.loads(Path(args.plan).read_text())
        receipt = json.loads(Path(args.receipt).read_text())
        verb = cutover if args.action == 'cutover' else rollback_rename
        names = verb(docker, plan, receipt, host)
        print(args.action + ': ' + ', '.join(k + ' -> ' + v for k, v in names.items())
              + '; nothing removed, nothing started.')
    elif args.action == 'capture-successor':
        plan = capture_successor(docker, args.expected_image, host, args.spec)
        write_private(args.out, plan)
        print('Captured successor plan ' + plan['spec'] + ' -> candidate '
              + plan['candidate_name'] + ' on ' + plan['host_ip'] + ':' + str(plan['port'])
              + '; baseline ' + plan['source_id'][:12] + ' read, not copied; no stage writes.')
    elif json.loads(Path(args.plan).read_text()).get('schema') == 2:
        plan = json.loads(Path(args.plan).read_text())
        if args.action == 'create-stopped':
            need(not Path(args.receipt).exists(), 'receipt exists; refusing another candidate')
            cid, behaviour = create_successor(docker, plan, host)
            write_private(args.receipt, {'candidate_id': cid, 'plan_sha256': digest(plan),
                                         'candidate_behavior_sha256': behaviour})
            print('Stopped successor candidate verified: ' + cid + '; no engine started.')
        else:
            receipt = json.loads(Path(args.receipt).read_text())
            check_successor(docker, plan, receipt, host)
            print('Stopped successor candidate, baseline and receipted files verified.')
    else:
        plan = json.loads(Path(args.plan).read_text())
        if args.action == 'create-stopped':
            need(not Path(args.receipt).exists(), 'receipt exists; refusing another candidate')
            cid = create_stopped(docker, plan, host)
            write_private(args.receipt,
                          candidate_receipt(plan, cid, docker.container(plan['source_id'])))
            print('Stopped candidate verified: ' + cid + '; no engine started.')
        else:
            receipt = json.loads(Path(args.receipt).read_text())
            need(receipt['plan_sha256'] == digest(plan), 'plan changed after create')
            source = recheck(docker, plan, host)
            compare_candidate(source, docker.container(receipt['candidate_id']), plan)
            print('Stopped candidate and unchanged mounted files verified.')


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        # Do not render daemon response bodies, Config.Env, or arbitrary input.
        print(
            "D9/D10 refused: "
            + (str(error) if isinstance(error, ValueError) else type(error).__name__),
            file=sys.stderr,
        )
        sys.exit(2)
