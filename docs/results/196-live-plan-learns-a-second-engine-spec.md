# Results 196: `live_plan.py` learns a second engine specification (gx10-2)

Brief: `docs/tasks/196-live-plan-learns-a-second-engine-spec.md` (the planning
session, 2026-10-16). Box: gx10-2 builds; gx10-1 runs `capture` /
`create-stopped` / `check-stopped` at 194 stage 5. **Serves: none** (deploy
tooling for the engine under the robot, not its behaviour).

**No `personality.md` audit row moved, and none should.** The brief's
`Serves: none` is right: this is deploy tooling for the engine the robot talks
through, not a change to anything the robot does. No section of the
architecture describes `live_plan.py`, and adding a row for it would make the
audit a list of files rather than of behaviours. (`tools/record_check.py`
refused this file until it said so, which is 179 working.)

## 0. What this file claims

The spec is data, keyed by digest; the d9d10 plan is **byte-identical**; an
unknown image and a pending spec are each refused by name; and the b12x spec
**carries no measured value, because none exists yet**. It claims nothing
about the new engine's shape — that is stage 3's to establish, and this task
deliberately leaves the space empty rather than filling it plausibly.

## 1. The d9d10 plan does not move

The whole refactor turns on this. Every d9d10 literal moved out of `make_plan`
into a `Spec`; if that changed the plan by one byte the tool would propose a
different container than the one qualified.

Driven against **the real captured container** —
`bench/194/stage2/live_inspect.json`, gx10-1's own `docker inspect` of
`/qwen38-flash` — with the pre-196 source taken straight from `origin/main`
and loaded side by side with the new one:

```
pre-196 : plan sha256 67505ae156690c02...  keys=13
post-196: plan sha256 67505ae156690c02...  keys=13
BYTE-IDENTICAL: True
```

A hand-written fixture would have proved nothing here: the claim is about the
container that exists, and a reader's dict shaped like one is how a route came
to read `mind.engagement`, a valve this stack does not have.

## 2. The b12x spec carries one fact, and it is the digest

**No stand-in has served.** Two attempts died — `PLE format 'nvfp4' requires
the b12x execution backend` (`uses_b12x()` is true only when `linear_backend`
or `moe_backend` is `"b12x"`, and both default to `"auto"`), then
`ValueError: state_dtype must be torch.float32` — and reading the vendor
card's own serve line then found five further divergences
(`--load-format b12x`, `--mamba-cache-mode align`,
`--tool-call-parser qwen3_xml`, dedicated `--linear-backend`/`--moe-backend`
flags, and `--enable-log-requests` being **dropped** because with it on
`docker logs` carries his conversations).

So the values are still moving, and they have moved already: the argv token
count was corrected from 43 to 44 and the mount count from 2 to 5 within hours
of each other, and the GMU arrived as 0.672, then 0.676 — **and is not a
constant**, reading 3.59 GiB of non-torch overhead on one boot and 3.12 on the
next from the same image.

**Writing any of those here would be a constant quoted from a reading nobody
has taken**, which is exactly how `0.753` outlived the engine it described and
sat in two tools at once — one failing open and one failing closed. So the
b12x entry carries the digest and `pending`, and a test asserts every other
field is `None`:

```
test_THE_b12x_SPEC_CARRIES_NO_INVENTED_VALUES
```

That test is the point of this task as much as the table is. A pending spec
holding a plausible argv count would be read as measured by the next person.

### 2a. The key is the digest, not the dated alias

I was told to pin `nightly-20261015` and then corrected: that tag names the
same image **in the registry** and does not exist locally. A digest pull sets
no tag, `RepoTags` is `[]`, and `docker inspect eugr/spark-vllm-b12x` answers
"no such object". A spec keyed on the alias would match nothing on the box it
is for — and `docker images <name>` printing an **empty table** must not be
read as the image being absent, which is a convincing zero with a plausible
cause.

## 3. The four verdicts, and the mutant that matters

| fixture | verdict |
|---|---|
| d9d10, real captured container | plans, byte-identical to pre-196 |
| d9d10 with eight binds | refused, `module mounts` |
| b12x, all three image fields agreeing | refused, **PENDING**, named |
| an image in no spec | refused, **by name**, `never from a guess` |
| a zero-bind spec with ONE patched bind | refused, `0 module mounts` |

**The mutant that matters is the last one**, and it is driven against a spec
built in the test with `module_binds=0` rather than the pending one — because
the enforcement has to be exercised *now*, even though the real values wait on
stage 3. A guard first driven on the day it is needed is the guard this repo
keeps finding unfired.

Why zero is the assertion that can fail: **binding a file over a non-existent
path does not fail — it creates it.** Eight of the nine d9d10 bind targets do
not exist in the b12x image, so an assertion that a bind is PRESENT would pass
while the engine ran unpatched. The ninth, `modelopt.py`, *does* exist at
106,860 B, and binding a dev20073-era patch over dev21830's own file is the
most dangerous single token in the diff.

The mutant arm restores `SPECS` in a `finally` and then **asserts the
restoration**, because a harness that mutates shared state and tidies up after
itself has un-written landed work in this repo before.

## 4. Two readings taken rather than inherited

* **The d9d10 digest** is `sha256:d464f3b466fa…`, read out of gx10-1's own
  stage 2 inspect — `/qwen38-flash`, entrypoint `['vllm','serve']`, twelve
  mounts — not typed from memory. Without it the table could not key the
  engine that is actually running.
* **`check_live.py`'s two unconditional `write_text` calls are GONE.** Its
  `:631` records their removal. CLAUDE.md still says it "WRITES
  `immutable-live-checks.json` and `immutable-live-fixture-plan.json` on every
  run, unconditionally" — **that entry is dated**, and a rule that outlives its
  own repair is the stale-claim fault in the rules file. Routed to the
  planning session.

  I did not import it anyway: the brief points at its `FakeDocker`, but
  importing it executes a module-level fixture suite (`plan = lp.make_plan(...)`
  at `:316` and ~300 lines after), which is coupling a test to another
  harness's whole body to borrow one class. The arms build what they need.

## 5. The guard that is now unreachable, and was left reachable

`make_plan`'s `draft_vocab.txt` check is a `next(...)` over the mounts. With
`module_binds=0` and no such destination in the spec, that would raise
`StopIteration` instead of refusing with a sentence — a crash where a refusal
belongs. It is now guarded by the spec's own destination set, so the b12x
shape skips it rather than dying in it.

## 5a. Two things the suite caught that I had not thought about

**`check_live.py`'s fixture digest.** `tests/deploy/test_d9d10_records.py`
went red the moment the lookup started refusing unknown images, because that
harness replays the frozen qualification against a synthetic
`'sha256:' + 'a' * 64` (`check_live.py:193`). The brief says not to touch that
file, so the fixture's id is DECLARED in the table as `FIXTURE_DIGEST` and
mapped to **the same `Spec` object** d9d10 uses — not a copy, because a change
to the engine's reviewed spec must reach the replay or the harness would
certify a shape nothing runs.

That red was the lookup working. A tool that had fallen back to its one known
spec would have planned the fixture silently and told me nothing.

**The pins re-freeze last, and my first attempt did it wrong.**
`live_plan.py` and `OPERATIONAL.md` are both pinned in `SHA256SUMS` and
`final-hashes.json`, and the verifier asserts the frozen block names the
pinned set **in order**. My first re-freeze wrote the JSON back with
`sort_keys=True` and reordered it — red, correctly. Re-done with
`object_pairs_hook=OrderedDict` and no sort, the diff is exactly two lines:
the two hashes. A pin manifest that a tidy re-serialisation can disturb is one
a reviewer cannot read as a diff.

## 6. What is owed

* **Stage 3's final inspect** fills the b12x spec: mounts, env NAMES (never
  values), entrypoint, argv token count, GMU with its own dated table, memory
  budget. Until then the refusal stands and the tool cannot be used for the
  cutover — which is the correct state, not a gap.
* **gx10-1 runs `capture` / `create-stopped` / `check-stopped`** against the
  stand-in at 194 stage 5.
* The attention block on the new engine reads **1504**, not the live 1600,
  from attempt 2's own boot line — recorded here so stage 3 has it, and
  deliberately **not** written into the spec.
