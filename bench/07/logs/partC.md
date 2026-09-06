# Task 07 Part C: the skeleton — raw record

Box `gx10-1`, 2026-09-06 01:44–01:55 UTC. Everything here was run in this
repository at `/home/ryan/Repos/Hexapod`. Raw output is in
`bench/07/logs/partC/`; this file is the index and the numbers.

Nothing in Part C started, stopped, edited or installed a unit. Part A owns
`deploy/*.service` and was working on them at the same time; the only file
under `deploy/` that Part C wrote is `models.md`'s hash cells, plus the two
new files `gen-models-lock.py` and `check-models.sh` and the generated
`models.lock`.

## Versions

| thing | version |
|---|---|
| uv | 0.12.9 (aarch64-unknown-linux-gnu) |
| Python (workspace `.venv`) | 3.12.14, from uv's own managed CPython |
| pytest | 9.1.1 |
| ruff | 0.16.6 |
| kernel | 6.17.0-1032-nvidia, aarch64 |
| system python (untouched) | /usr/bin/python3 3.12.3 |

`requires-python = ">=3.12,<3.13"` in every `pyproject.toml`, so uv picked
3.12.14 rather than the system 3.12.3, and nothing was installed into the
system Python (CLAUDE.md, "Rules for the GX10 session").

## 1. The section 4 skeleton

Directories created at the repository top level, from `REWRITE-PLAN.md`
section 4:

```
brain/  mind/  perception/  body/     uv projects  (pyproject.toml + src/<name>/)
console/  base/                       README only  (not Python; see below)
prompts/                              README only
tests/{golden,replay,rules,contract,sim}/   .gitkeep + README each
pyproject.toml                        workspace root
Makefile
```

`console/` and `base/` got a README instead of a `pyproject.toml` because
section 4 does not make them Python: `console/` is "the SPA, fed by the
brain's API and event stream", and `base/` is `firmware/` (a Teensy 4.1
PlatformIO project), `ros2_ws/` (a colcon workspace) and `sim/` (MuJoCo and
Isaac Lab assets). Each README says so and names the contract it answers to.
Neither is a workspace member.

The root `pyproject.toml` is a **virtual root** (`[tool.uv] package = false`):
it is not built or published, it owns `[tool.uv.workspace] members = ["brain",
"mind", "perception", "body"]`, the dev dependency group, and the pytest and
ruff configuration.

### `uv sync` — `bench/07/logs/partC/uv-sync.txt`

```
$ uv sync
Using CPython 3.12.14
Creating virtual environment at: .venv
Resolved 12 packages in 236ms
   Building body @ file:///home/ryan/Repos/Hexapod/body
   Building brain @ file:///home/ryan/Repos/Hexapod/brain
   Building perception @ file:///home/ryan/Repos/Hexapod/perception
   Building mind @ file:///home/ryan/Repos/Hexapod/mind
Prepared 8 packages in 464ms
Installed 10 packages in 4ms
 + body==0.0.0 + brain==0.0.0 + mind==0.0.0 + perception==0.0.0
 + iniconfig==2.3.0 + packaging==26.3 + pluggy==1.6.0 + pygments==2.21.0
 + pytest==9.1.1 + ruff==0.16.6
wall 0.73 s
```

One `uv sync` at the root builds all four members editable into one `.venv`.
`uv.lock` (149 lines) is **committed**: it is the pin that makes that
reproducible. `.venv/` is not.

### `uv run pytest` — `bench/07/logs/partC/pytest.txt`

```
$ uv run pytest
....                                                                     [100%]
4 passed in 0.00s
exit=0
```

```
$ uv run pytest -v
platform linux -- Python 3.12.14, pytest-9.1.1, pluggy-1.6.0
rootdir: /home/ryan/Repos/Hexapod
configfile: pyproject.toml
testpaths: tests
collected 4 items
tests/test_import_smoke.py ....                                          [100%]
4 passed in 0.00s
```

**Why four tests and not zero.** The brief asks for a suite that "runs empty".
A genuinely empty run exits **5** (`NO_TESTS_COLLECTED`), which every caller —
`make`, a CI step, a future boot script — reads as a failure, and papering
over that in the Makefile hides a real "the suite stopped collecting" the day
it happens. So the tree carries exactly one thing: `tests/test_import_smoke.py`,
parametrised over the four packages, asserting `import <name>`, `__version__`
and the section-4 docstring. That is a stronger claim than zero tests — it
proves the packages exist, are empty, *and* are on the path from a single
`uv sync` — and it makes `pytest` exit 0 honestly.

`addopts = "-q -p no:cacheprovider --import-mode=importlib"`. `no:cacheprovider`
keeps `.pytest_cache` out of the tree; `importlib` import mode keeps `tests/`
free of `__init__.py`.

`conftest.py` has no fixtures yet on purpose, and one option:

```
$ uv run pytest --help | grep -A2 replay-root
  --replay-root=DIR     Root of the recorded RRRobot corpora used by
                        tests/replay/. Default: /home/ryan/corpora/rrrobot. Not
                        in git (task 07, Ryan's parts).
```

## 2. `deploy/models.lock`

### Where the source of truth is

`deploy/models.md`'s table is prose: the "Files + sha256" cells are English
sentences, and the table names *snapshots*, not files. A regex over that would
be fragile and would silently produce a wrong lock the first time someone
rewrote a sentence. So a fenced ```json block was added to `models.md` under a
new heading **"Machine-readable manifest (source of truth for `models.lock`)"**,
and `deploy/gen-models-lock.py` reads that.

The block carries only human decisions — repo, revision, which directory each
unit points at, which hashes an earlier task recorded, and which group is
optional. The file list, the sizes, the resolved blob paths and the hashes are
**derived from the disk**, never typed. To stop the block and the prose above it
drifting apart, the generator scans the prose for 64-hex strings and refuses to
run unless every hash the block calls "recorded" also appears there.

### The paths the units actually resolve

- `deploy/tier-a-vllm.service`, `deploy/tier-b-vllm.service`: no path on the
  command line. They set `HF_HOME=/home/ryan/.cache/huggingface` and pass
  `--revision`, so vLLM resolves
  `$HF_HOME/hub/models--<org>--<name>/snapshots/<revision>/`.
- `deploy/tts-qwen3-vc.service`: bind-mounts that cache read-only at `/hf` and
  names `--model /hf/hub/models--Qwen--Qwen3-TTS-12Hz-1.7B-Base/snapshots/
  fd4b254389122332181a7c3db7f27e918eec64e3` outright, plus bind-mounts
  `deploy/tts-qwen3-vc/` at `/config` and `/voices`.

The lock records the snapshot path (what the unit opens, a symlink) *and* the
resolved blob path, and hashes through the symlink.

### The run — `bench/07/logs/partC/gen-models-lock.txt`

```
$ uv run deploy/gen-models-lock.py --write-back -v
```

49 files, 38,014,422,061 B = **35.40 GiB**, hashed in **19.80 s wall** =
**1.92 GB/s** (`sha256sum`, one pass per file, page cache partly warm; no
`drop_caches`, there is no sudo on this box). Total process wall 19.87 s,
user 15.40 s, sys 2.79 s.

**The four hashes an earlier task had recorded all verified unchanged:**

| file | size B | wall | result |
|---|---|---|---|
| `tts-base/model.safetensors` | 3,857,413,744 | 1.90 s | verified against task 05/06 |
| `tts-tokenizer/model.safetensors` | 682,293,092 | 0.52 s | verified against task 05 |
| `tts-config/voice.wav` | 464,684 | 0.00 s | verified against task 05 |
| `tts-config/run_server.py` | 7,263 | 0.00 s | verified against task 05/06 |

**The hashes that were "not recorded", computed here for the first time:**

| file | size B | sha256 | wall | rate |
|---|---|---|---|---|
| `tier-a/model.safetensors` | 22,568,192,096 | `c473512c70eace07e2256fe9fd76596ac03e3295bee7d54cfb72676416afcc05` | **10.12 s** | 2.23 GB/s |
| `tier-a/model_mtp.safetensors` | 849,400,392 | `1d8268aa85ace093a561e3e7b63b9d390dac1cd55a90cd55b5ec509c3c9da9fe` | **0.53 s** | 1.61 GB/s |
| `tier-b/model.safetensors-00001-of-00002.safetensors` | 5,329,398,688 | `26a93f066e1916adb13453dae5a0c707c0fbc71299ed98779571a907b8e74c61` | **3.56 s** | 1.50 GB/s |
| `tier-b/model.safetensors-00002-of-00002.safetensors` | 3,990,429,408 | `cb544bd9bfae93dc59b0f22b292f5933573854a7f9b97835c67060d7d910e188` | **2.69 s** | 1.48 GB/s |
| `tts-base/speech_tokenizer/model.safetensors` | 682,293,092 | `836b7b357f5ea43e889936a3709af68dfe3751881acefe4ecf0dbd30ba571258` | 0.38 s | 1.77 GB/s |
| `tts-config/voices.json` | 349 | `2f7e1aab547c9583686dfe6eac6ad7487d7ea4afda29fafa3172755dc0cadbef` | 0.00 s | — |

Tier A + Tier B weights alone: 32,737,420,584 B = 30.49 GiB in **16.90 s**.

### Two independent confirmations of the new hashes

1. **Hugging Face names LFS blobs by their sha256.** Every one of the seven
   large weight files' computed hash is *identical to the filename of the blob
   the snapshot symlink points at*. That is an end-to-end agreement with what
   the Hub served at download time, obtained without touching the network:

   ```
   MATCH  c473512c…afcc05  tier-a/model.safetensors
   MATCH  1d8268aa…da9fe   tier-a/model_mtp.safetensors
   MATCH  26a93f06…e74c61  tier-b/model.safetensors-00001-of-00002.safetensors
   MATCH  cb544bd9…10e188  tier-b/model.safetensors-00002-of-00002.safetensors
   MATCH  38fc7fc5…cb857c  tts-base/model.safetensors
   MATCH  836b7b35…571258  tts-base/speech_tokenizer/model.safetensors
   MATCH  836b7b35…571258  tts-tokenizer/model.safetensors
   ```

2. **A second full pass after the write-back** re-read every byte and reported
   `verified` for all ten now-recorded hashes, none `new`, no mismatch:
   35.40 GiB in 18.82 s. `bench/07/logs/partC/gen-models-lock-reverify.txt:56`.
   (Corrected in the task 07 review pass from 24.25 s, which appears nowhere in
   that log. The other 39 files, which had no prior recorded hash, reported
   `new`; "none `new`" is true of the ten recorded ones only.)

### A finding: row 3b is a duplicate of a file the unit already has

Hashing every file, rather than the two the manifest named, turned up that the
TTS **base** checkpoint contains `speech_tokenizer/model.safetensors` at
682,293,092 B with sha256 `836b7b35…571258` — **byte-identical to row 3b's
standalone `Qwen/Qwen3-TTS-Tokenizer-12Hz` weights.** That is a fact about the
bytes, not about the loader, and it explains how the container can build a
12 Hz tokeniser "from defaults inside the base checkpoint" without ever being
pointed at row 3b. It still does not prove which of the two the container
opens, so row 3b stays in the lock marked `opt`: a miss warns, it does not
fail the boot check. Recorded as a task 07 addendum in `deploy/models.md`.

### What went back into `models.md`

- Rows 1 and 2's "Files + sha256" cells: `**not recorded (task 01/02)**`
  replaced with the per-file sizes and hashes, "computed in **task 07** over
  the files the unit loads".
- The header caveat: it now says task 07 closed that one exception and that
  every remaining "not recorded" (the two licences) still means it.
- Open item 1 struck through and closed, with the numbers and the two
  confirmations.
- `voices.json`'s row in the reference-voice table gained its hash (it had `—`).
- The row 3b note gained the duplicate-bytes addendum.
- The manifest block's `recorded_sha256` maps gained all ten hashes, so a
  regeneration now *verifies* rather than *computes* them.

Licence cells were **not** touched: no task recorded a licence for the Tier A
or Tier B repos, and Part C did not read model cards to invent one. Open
item 2 stands.

### The lock

`deploy/models.lock`, 73 lines: 24 comment lines, **49 file lines**
(43 `req`, 6 `opt`). Tab-separated
`path, sha256, size, req, label, rel, blob`.

| label | files | required | what |
|---|---|---|---|
| `tier-a` | 13 | req | `unsloth/Qwen3.8-27B-NVFP4` @ `57926ba…` |
| `tier-b` | 14 | req | `Qwen/Qwen3.5-4B` @ `851bf6e…` |
| `tts-base` | 13 | req | `Qwen/Qwen3-TTS-12Hz-1.7B-Base` @ `fd4b254…` |
| `tts-tokenizer` | 6 | **opt** | `Qwen/Qwen3-TTS-Tokenizer-12Hz` @ `7dd38ad…`, row 3b |
| `tts-config` | 3 | req | `voice.wav`, `voices.json`, `run_server.py` |

Every file in each snapshot is locked, not just the weights: a config or a
tokenizer file going missing breaks a start just as surely, and a check that
covers everything costs 0.06 s. `deploy/tts-qwen3-vc/speakers/` is excluded —
the server writes it at runtime.

**One thing to know about `tts-config`.** `voices.json` is locked `req` with
a hash. That is deliberate — `models.md` treats it as part of the engine's
identity, and the whole point of pinning it is that a silent edit to
`chunk_size` or `seed` should be visible. The consequence is that anyone who
*deliberately* changes it must regenerate the lock in the same commit, the
same way `models.md` requires the value and its citation to move together.
`deploy/tts-qwen3-vc/speakers/` is not locked: the server writes
`ref_voice.pt` there at runtime (it appeared during Part A's TTS start while
Part C was running), and locking a runtime artefact would fail the check on
every first boot.

**The Docker image is deliberately not in the lock.**
`faster-qwen3-tts-dgx-spark:local-u026` is not a file on a path, so no
`sha256sum` line could check it, and `deploy/tts-qwen3-vc.service` already
carries an `ExecStartPre` that refuses to start unless the tag resolves to the
recorded image id — the right check, at the right moment. The lock's header
and the manifest block both say so rather than leaving it looking forgotten.

### `deploy/check-models.sh` — `bench/07/logs/partC/check-models.txt`

Default is **size + existence only**, because that is what actually goes wrong
to an HF cache — a deleted snapshot, a dangling symlink, a truncated download —
and it costs milliseconds, so a unit can afford it on every start. `--full`
re-hashes and is what a restore or a release runs.

```
$ deploy/check-models.sh
check-models: 49/49 files OK (size only), 35.40 GiB, 0.06 s
exit=0

$ deploy/check-models.sh --full
check-models: 49/49 files OK (size + sha256), 35.40 GiB, 23.49 s
exit=0
```

**Forced-miss test.** A tampered *copy* of the lock in the scratch directory;
the real lock and the real files were never touched. One clean case of each
class:

| lock line altered | class | size mode | `--full` |
|---|---|---|---|
| `tier-a/model.safetensors` path + `.MOVED` | req, missing | FAIL | FAIL |
| `tier-b/…-00002-of-00002` size +1 B | req, wrong size | FAIL | FAIL |
| `tts-base/model.safetensors` sha256 → 64 zeros | req, wrong hash | (not caught — by design) | FAIL |
| `tts-tokenizer/model.safetensors` path + `.MOVED` | **opt**, missing | WARN | WARN |

```
$ deploy/check-models.sh --lock $SCRATCH/miss.lock
check-models: FAIL: tier-a/model.safetensors: missing
check-models: FAIL:   path: …/snapshots/57926ba…/model.safetensors.MOVED
check-models: FAIL: tier-b/model.safetensors-00002-of-00002.safetensors: wrong size: expected 3990429409 B, found 3990429408 B
check-models: FAIL:   path: …/snapshots/851bf6e…/model.safetensors-00002-of-00002.safetensors
check-models: WARN: tts-tokenizer/model.safetensors: missing
check-models: WARN:   path: …/snapshots/7dd38ad…/model.safetensors.MOVED
check-models: 46/49 files OK (size only), 13.75 GiB, 0.05 s
check-models: 1 optional file(s) missing -- not a failure
check-models: FAIL: 2 required file(s) bad. The units in deploy/ will
check-models: FAIL: not load what was measured. Do not start them.
exit=1

$ deploy/check-models.sh --full --lock $SCRATCH/miss.lock
… same two, plus:
check-models: FAIL: tts-base/model.safetensors: sha256 mismatch: expected 0000…0000, found 38fc7fc5…cb857c
check-models: 45/49 files OK (size + sha256), 13.75 GiB, 5.09 s
exit=1
```

Two more paths, both checked:

```
$ deploy/check-models.sh --lock $SCRATCH/opt-only.lock   # only opt files moved
check-models: 6 optional file(s) missing -- not a failure
exit=0

$ deploy/check-models.sh --lock /nonexistent/models.lock
check-models: FAIL: lock file not readable: /nonexistent/models.lock
check-models: generate it with deploy/gen-models-lock.py
exit=2
```

Exit codes: 0 all required files good, 1 a required file bad, 2 the lock
itself is unusable. A dangling symlink is reported as such, with the blob path
it points at, rather than as a plain "missing".

## 3. The `Makefile` — `bench/07/logs/partC/make.txt`

```
$ make help
  help               this list
  test               uv run pytest (the tests/ tree)
  lint               uv run ruff check .
  models-check       deploy/check-models.sh -- every model file present, right size
  models-check-full  ... and re-hash all 35.4 GiB (~25 s)
  units-install      copy deploy/*.service to ~/.config/systemd/user and daemon-reload

$ make test          → 4 passed in 0.00s                                  exit=0
$ make lint          → All checks passed!                                 exit=0
$ make models-check  → 49/49 files OK (size only), 35.40 GiB, 0.06 s      exit=0
$ make models-check-full → 49/49 files OK (size + sha256), 25.12 s        exit=0
```

`units-install` was **run only as `make -n`**. Task 07 Part A is installing and
debugging the units by hand at this moment, and running the target would have
copied drafts over whatever Part A had just fixed:

```
$ make -n units-install
mkdir -p /home/ryan/.config/systemd/user
cp -v deploy/*.service /home/ryan/.config/systemd/user/
systemctl --user daemon-reload
echo "Units copied to /home/ryan/.config/systemd/user. Nothing was enabled or started."
```

It does the copy and the reload and nothing else — no `enable`, no `start`, no
`enable-linger`.

`UV ?= $(shell command -v uv || echo $(HOME)/.local/bin/uv)` because `uv` lives
in `~/.local/bin` on this box and is not on a non-login `PATH`.

### `make lint` failed the first time, twice over

1. Two of the four `__init__.py` docstrings were single lines over 100
   characters. Rewrapped.
2. `deploy/tts-qwen3-vc/run_server.py` produced 7 findings (import order,
   `open(..., 'r')`, `raise ... from`, long lines). **That file is vendored**:
   carried verbatim from `mARTin-B78/dgx-spark-faster-qwen3-tts`, not baked
   into the image, and pinned by sha256 in `models.md` and now in
   `models.lock`. Auto-fixing it would break the hash the TTS unit's
   provenance rests on. It is in ruff's `extend-exclude` with that reason
   written next to it. `bench/` is excluded for the same kind of reason: it is
   the measurement record, frozen as it ran.

## 4. `.gitignore`

Appended only. `.venv/`, `__pycache__/` and `*.pyc` were already there; added
`.pytest_cache/`, `.ruff_cache/`, `*.egg-info/`, `build/`, `dist/`.

**`uv.lock` is committed**, with a comment in `.gitignore` saying why: it is
the pin that makes `uv sync` reproducible on another box.

## Reproducing

```bash
cd /home/ryan/Repos/Hexapod
uv sync                                   # one .venv, all four packages
make test                                 # 4 passed
make lint                                 # All checks passed
uv run deploy/gen-models-lock.py -v       # regenerate + verify, ~20-25 s
make models-check                         # 0.06 s
make models-check-full                    # ~25 s
```
