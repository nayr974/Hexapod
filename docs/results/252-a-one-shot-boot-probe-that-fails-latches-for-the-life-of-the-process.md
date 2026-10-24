# 252: a one-shot boot probe that fails latches for the life of the process

Box gx10-2 (`brain/src/brain/app.py`); gx10-1 publishes and reads. Serves
`docs/architecture/personality.md` section 7.

## 0. Step 0: the premises, re-read

### 0.1 The latch is where the brief says, and it is a bare `return`

`Brain._align` is called from exactly ONE place — `self._align()` in
`Brain.start`, the only `_align(` call site in the file. Its failure path:

```python
try:
    self._align_now(specs)
except Exception as exc:  # noqa: BLE001 - a tier that is down must not stop the brain
    log.warning(
        "context: Tier A /tokenize is unreachable (%s); serving the "
        "unaligned prefix", exc,
    )
    return
```

`self.aligned` was initialised to `None` in `__init__` and nothing in this
path moves it. There is no row, no counter and no retry — the only trace is
one `log.warning`, which is why the 5 h 33 m window on 2026-10-22 had to be
established from the ABSENCE of a `prefix aligned` line rather than from the
presence of anything.

### 0.2 `aligned is None` degrades MORE than the cache hit rate

The brief asks this question explicitly and the answer is no, it is not only
the hit rate. `Brain._seal_before_warm` opens:

```python
if not self.config.history or self.assembler is None or self.aligned is None:
    out["reason"] = "no sealable region"
    return out
```

So a latched alignment also stops the history region being sealed for the
life of the process. Two faculties degrade on one `None`, and the second is
not mentioned in the brief's account of the cost.

### 0.3 Why the warm loop heals, and it is NOT a retry

The brief calls the warm loop "the pattern that works", which is right, but
the mechanism is worth naming precisely because the fix should copy the
mechanism and not the word. `PeriodicWarm` does not wrap a failure in a
retry: it is a PERIOD-GATED TICK (`PREFIX_WARM_PERIOD_S = 120.0`) that is
asked on every tick whether it should run, and runs when the period has
elapsed **regardless of what happened last time**. There is no failure state
to clear, because no failure is remembered.

That is the difference between it and `_align`: the warm loop is stateless
across attempts and `_align` is a one-shot whose only state is the `None` it
leaves behind. A fix that adds a retry COUNT to `_align` would heal this
instance and reintroduce the family on whatever bound it chose; a fix that
makes the probe period-gated and stateless cannot latch at all.

### 0.4 The three probes

| probe | what it sets on failure |
|---|---|
| `Brain._align` | `self.aligned` stays `None`; one `log.warning`; no row |
| the `deploy/models.lock` comparison | `lock_agrees` NULL on the start row |
| engine boot verification (`_record_engine_boot`) | `status: unavailable`, `unavailable_reason: boot identity unavailable` |

The second and third DO write a row, which is better than `_align`'s silence
— a census can read them — but the row records the failure permanently and
nothing rewrites it when the engine returns.

### 0.5 What recovery exists today

`_on_tools_changed` schedules a realign when an integration family registers
or deregisters, and the nightly rebuild realigns. Both are real paths, and
neither is triggered by the engine coming back: an engine that returns at
08:27Z against a brain that failed to align at 08:21Z leaves the brain
unaligned until a tool family happens to move, the nightly fires, or someone
restarts. That is the brief's claim and it holds.

**What does not reproduce:** nothing yet — step 0 is a source read and the
2026-10-22 window is gx10-1's measurement, not re-derivable here. This box
has no Tier A.

## 1. Step 1: a period-gated tick, not a retry count

`brain/src/brain/boot_probes.py`, `BootProbes`, started in the same block as
`PeriodicWarm` and stopped beside it. **It holds no attempt counter and no
backoff.** Each tick asks each probe one question — *are you still
outstanding?* — computed fresh from the brain's own attributes:

```python
if config.align and brain.aligned is None:              -> ALIGNMENT
if engine_verification["status"] in ("unavailable", "pending"): -> ENGINE_BOOT
```

That is 0.3's mechanism copied rather than its word. A probe that lands by
some other route — `_on_tools_changed`'s realign, the nightly rebuild —
drops off the list without anyone telling it, and `test_252_D` drives that
case. A retry COUNT would have healed 2026-10-22 and reintroduced the family
at whatever bound it chose.

**Three probes, TWO retry subjects.** The `deploy/models.lock` comparison is
computed inside `compare_boot` and written by `_record_engine_boot` on the
same row, so re-running `_verify_engine_boot` re-runs it. Said in the module
and here because it is the kind of arithmetic a later reader checks.

### 1.1 A deferral is a row, which is the half `_align` never had

`_align`'s only trace on failure was one `log.warning`, which is why the
5 h 33 m window had to be established from the ABSENCE of a `prefix aligned`
line. **A census cannot read an absence.** `BootProbes` writes a
`boot_probe` row on the transition in both directions: `landed: false` when
a probe is first seen outstanding, `landed: true` with `delay_s`,
`deferred_at` and `attempts` when it lands.

`/health.boot_probes` carries `outstanding`, `attempts`, `recovered` and
`deferred_at`. **`recovered` is ABSENT for a probe that never had to
recover** — not 0 — because "landed at boot" and "recovered after 300 s" are
different facts and a zero reads as the second.

## 2. Step 2: the arms, and the reverse-apply

Seven arms in `tests/rules/test_boot_probes_retry.py`, each driving
`BootProbes.tick` against a brain double whose engine refuses until a chosen
instant. The double is built from the attribute names the real `Brain` sets
(`config.align`, `aligned`, `engine_verification`, `warm_tool_specs`,
`_align_now`, `_log_alignment`, `_verify_engine_boot`, `store`), so a rename
on the brain reds this file rather than leaving it passing.

`test_252_G` is the reverse-apply the brief asks for. It cannot be a
worktree run of these arms, because pre-fix there is no loop to run; it
drives the pre-fix SHAPE on the same fixture — one `_align_now` at boot, the
exception swallowed, nothing else attempting — and asserts `aligned` is
still `None` at t = 5 h 33 m, with `align_calls == 1` and no row written.
Then the fixed loop, on the same brain, lands it on the first tick past the
engine's return.

## 3. The declaration caught its own author

The first whole-tree run came back RED on
`test_the_writer_writes_exactly_what_is_declared[health]`: `boot_probes` is
a new TOP-LEVEL `/health` key and `HEALTH_WRITES` is an equality over those.

Worth recording for two reasons. It is the rule working on the person who
had just written about it — results 264 section 4 argued, correctly, that
264 needed no `HEALTH_WRITES` change because its key was nested; this change
adds a top-level one and the same test that was silent there fired here.
And it is the cheapest possible demonstration that the declaration is not
ceremony: nothing else in the suite noticed a new published surface.
