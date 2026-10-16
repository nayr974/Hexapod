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

## 7. A hazard in 193's classifier, found by gx10-1 on its first real wiring

Not 196's subject, but found while 196 was being built and fixed in the same
landing because it is live and it is mine.

**`replay_files()` returned an empty set when it could not find an
interpreter**, and `classify` read that as "this span touches no
replay-marked test". It is the fault the whole classifier is written against
— a zero meaning "I could not look" wearing the face of one meaning "there is
nothing there" — and it was load-bearing in the worst place:

**No worktree on gx10-1 has a `.venv`.** Its receipts run against the main
checkout's venv through `UV_PROJECT_ENVIRONMENT`, and `push_gate.sh` refuses a
`.venv` under the tree being pushed — my own 162 guard creating the condition.
So on the box that takes the expensive receipts, **the replay trigger was
blind in every worktree, always**, and a span touching `tests/replay/` there
would have classified LIGHT and run the SIGSEGV family against a live engine.

**I WROTE THAT MY OWN TEST COULD NOT HAVE CAUGHT IT. THAT WAS WRONG, AND
gx10-1 REFUTED IT WITH A RED RECEIPT WITHIN THE HOUR.**
`test_A_REPLAY_MARKED_TEST_FORCES_FULL_and_is_found_by_COLLECTION` failed in
gates191 on gx10-1:

```
FAILED tests/test_receipt_mode.py::test_A_REPLAY_MARKED_TEST_FORCES_FULL_and_is_found_by_COLLECTION
E  AssertionError: collection found NO replay test: the trigger cannot fire
E  assert set()
```

The test is not blind; it is blind **only on the box that has a `.venv`**.
Every receipt on gx10-1 runs in a worktree, so the assertion fires exactly
where the hole is, and it fired on its first exposure to one. The per-box
family is therefore **already covered by that assertion**, as long as one box
runs the suite in a worktree — which is the arrangement 193's nightly makes
permanent on this box too.

Two independent instruments found the same thing within the hour: gx10-1 read
`replay_files()` and reasoned it must return an empty set, and my test proved
it by failing. That pair is worth more than either alone, and my sentence
giving the test up for blind was the kind of self-criticism that loses a
working instrument. Corrected here rather than left standing.

The original reasoning still holds for why *I* did not see it: the main
checkout has a venv, so nothing I ran locally could fail. What was wrong was
the conclusion that nothing could.

The repair: `replay_files` raises `Unmeasured` — a type that cannot be
mistaken for a negative at a call site, where `== set()` is an accident — and
`classify` turns an unmeasured trigger into **FULL with the reason named
first**, so a reader sees the verdict rests on an inability to look. The
interpreter is now looked for where a worktree actually keeps one:
`UV_PROJECT_ENVIRONMENT`, then the repo's `.venv`, then the **main
checkout's** via `--git-common-dir`.

gx10-1 did not patch it: the classifier is repo code in the live tree and not
its to change, so it printed a `CAUTION` on any LIGHT verdict with a missing
worktree venv and told me. That is the reading side owing the check the
writing side owes its brief, and it is why this is fixed tonight rather than
after a SIGSEGV.

### 7a. Two contract corrections, from reading the tool rather than my notes

* **An unreadable span exited 1 with no `mode:` line at all.**
  `span_paths()` did `sys.exit(<str>)`, so a caller reading the exit saw
  FULL's code with no verdict to quote and one reading the first line saw
  git's error text. It is now `Unmeasured` → `mode: REFUSED`, rc 2, in the
  same grammar as every other answer.
* **`mode:` was not always the first line.** Under `--allow-dirty` the dirty
  warning preceded it — so "the first line is the mode", which this tool's
  docstring promises and gx10-1's wrapper relied on, was false in exactly the
  mode a dry run uses. The note now prints after the verdict.

Both were found by gx10-1 reading the source instead of trusting the notes I
sent it, which is the same move that caught the `.venv` hazard.
