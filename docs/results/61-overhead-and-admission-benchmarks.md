# Task 61: overhead and admission benchmarks — GX1

In progress. Frozen bounds and schedule are in `bench/61/gx10-1/MANIFEST.md`.
No production source, environment or engine setting is changed by this task.

## Reconciliation

Task 60 author copies were archived before sync at
`/dev/shm/task60-author-before-61.tar` with a verified SHA256 sidecar. Every
overlapping bench file was byte-identical to planning's publication. The three
author result files were preserved in that archive, the tree fast-forwarded to
`d12d6e49`, and the unrelated Task 57 script/private qualification directory
were left untouched.

## Frozen ceilings

At most 250 tokenizer POSTs, 200 generation POSTs and 35 minutes measured work,
including all calibration, warm, failure and cancellation requests. The v1
manifest initially preallocated A160/B20/C20 tokenizer requests. Before any
live request, a mocked run through the actual assembly path counted 11 align,
0 ordinary-build and 5 reseal POSTs. A was therefore prospectively raised to
200 (144 transport plus a 56 profiling cap), leaving B20/C20 and 10 unused;
B80/C60 generation allocations are unchanged. No retry-to-success.

Before the first live request, execution was split prospectively: A/B receive
the first independently restored hold (200 tokenizer, 80 generation, 25
minutes); C receives a later independently restored hold (20 tokenizer, 60
generation, 10 minutes) after its production-path actor is reviewed. This
keeps C redesign from delaying the already-qualified A/B measurement and does
not expand the aggregate ceiling.

## Offline qualification commands

Before the A/B hold, the bounded controls were run with the existing
interpreter and no live model requests:

```sh
PYTHONPATH=brain/src .venv/bin/python bench/61/gx10-1/checks.py
PYTHONPATH=brain/src .venv/bin/python \
  bench/61/gx10-1/admission_controls.py
PYTHONPATH=brain/src .venv/bin/python \
  bench/60/gx10-1/isolated.py \
  --out /dev/shm/hexapod-task61-isolated-control-1790069248
PYTHONPATH=brain/src timeout 60s .venv/bin/python \
  bench/61/gx10-1/assembly.py --mock \
  --out /dev/shm/task61-assembly-mock-default8-1790069906
```

The first two controls passed the body/oracle, premature-cache-plateau,
production-object admission and negative-sequence checks. The reused isolated
control passed six mocked requests and the actual onset-before-warm resume,
onset-during-warm abort, appraiser hold, foreground terminal, post-turn warm
and appraiser-resume sequence. The final command passed with 16 tokenizer
POSTs: align 11, ordinary build zero and reseal five, with 168 frozen turns,
five history blocks and zero drops. The compact checked-in receipt is
`bench/61/gx10-1/offline-checks.json`; full transient JSON remains at the two
listed `/dev/shm` paths for this boot.

Measured results will be appended after offline controls and the announced
producer-hold window complete.
