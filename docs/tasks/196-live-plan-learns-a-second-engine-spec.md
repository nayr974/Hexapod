# Task 196: `live_plan.py` learns a second engine specification (gx10-2, after 195; values from results 194 stage 3)

Box: gx10-2 builds (`deploy/model-performance-d9d10/live_plan.py`, its tests,
`OPERATIONAL.md`); gx10-1 runs `capture` / `create-stopped` / `check-stopped`
against the stand-in's container at 194 stage 5. Results:
`docs/results/196-live-plan-learns-a-second-engine-spec.md`. Author: the
planning session, 2026-10-16. **Serves: none** (deploy tooling for the engine under the robot, not its behaviour).

## Why

194's engine swap is a new engine SPECIFICATION, not an argv change (gx10-1,
results 194 stage 2, f744cb97): the image `eugr/spark-vllm-b12x@sha256:03a956544e9f...`
upstreams the model natively, so eight of the nine d9d10 patched-module bind
targets do not exist in it and the ninth (`modelopt.py`) would bind a
dev20073-era patch over dev21830's own file; the entrypoint is nvidia's shim
(`Cmd=null`, `exec "$@"`, the argv 1+43 tokens, not 2+41); the PLE table knobs
changed family (`VLLM_PLE_TABLE_MEMORY` / `VLLM_PLE_SHARED_TABLE_*`, default
`/dev/shm/vllm-ple`; `VLLM_PLE_PACKED_TABLE_DIR` gone); `--gpu-memory-utilization`
is re-derived from the stand-in's record. `make_plan` asserts the d9d10 shape
(`Entrypoint == ['vllm','serve']`, exactly nine read-only module binds from one
stage, twelve mounts, `GMU_BASELINES`), so the correct new spec is REFUSED,
failing closed, which is right for a tool that has one spec and wrong for the
cutover. Ruled: the d9d10 spec stays as history and the tool gains a second,
named spec; nothing in the d9d10 spec is edited to admit the new engine.

## Steps

1. The spec is DATA, selected by image digest: `SPECS = {<digest>: Spec(...)}`
   carrying the entrypoint shape, the allowed mounts (destinations and types),
   the expected module-bind count (9 for d9d10, 0 for b12x), the env allowlist
   with its required keys, the memory budget, the restart policy and the
   reviewed GMU with its dated table. `make_plan` reads the spec by the
   source container's image digest and refuses an image in no spec.
2. The b12x spec's VALUES come from results 194 stage 3 (the stand-in's
   `docker inspect` as gx10-1 records it: mounts, env names never values,
   entrypoint, argv token count, GMU, memory budget); the brief does not
   invent them. Until that section exists the spec is a FIXTURE marked
   `pending stage 3`, and the test for it asserts the tool refuses a plan
   from a pending spec.
3. The tripwire follows the spec: each spec has its own `GMU_BASELINES`;
   the d9d10 table is untouched (0.753 and 0.700 stay as they are).
4. Tests with the existing FakeDocker: the d9d10 fixture passes unchanged
   (byte-identical plan to today's); the b12x fixture passes with zero
   module binds; a b12x fixture carrying ONE patched-module bind is REFUSED
   (the mutant that matters: vendor code bound where nothing imports it); a
   d9d10 fixture with eight binds is refused as today; an image in no spec is
   refused by name. `check_live.py` is not touched (it is a generator; the
   `immutable-*` files stay as the d9d10 record).
5. `OPERATIONAL.md` gains a dated section naming the two specs and that the
   b12x spec's values are stage 3's reading. The usual refusals; receipt in
   the mode the classifier picks; announce the run to gx10-1.

## Acceptance

Results 196 with the four fixture verdicts and the refused mutant, and the
spec's provenance line pointing at results 194 stage 3. Report once at done.
