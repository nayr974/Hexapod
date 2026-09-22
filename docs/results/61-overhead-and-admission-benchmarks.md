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
manifest preallocates A160/B20/C20 tokenizer requests and B80/C60 generation
requests with the remainder held as unused reserve. No retry-to-success.

Before the first live request, execution was split prospectively: A/B receive
the first independently restored hold (160 tokenizer, 80 generation, 25
minutes); C receives a later independently restored hold (20 tokenizer, 60
generation, 10 minutes) after its production-path actor is reviewed. This
keeps C redesign from delaying the already-qualified A/B measurement and does
not expand the aggregate ceiling.

Measured results will be appended after offline controls and the announced
producer-hold window complete.
