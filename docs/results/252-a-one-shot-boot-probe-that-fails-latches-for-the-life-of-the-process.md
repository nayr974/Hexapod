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
