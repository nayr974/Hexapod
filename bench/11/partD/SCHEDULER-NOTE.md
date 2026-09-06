# Part D -> Part E: the callable the 04:00 job invokes

Written early (task 11 Part D) so the scheduler can be coded against a fixed
signature. Part D owns the implementation; Part E owns the job that calls it.

## The callable

```python
from brain.context.prelude import rebuild_prelude_and_rewarm

result = await rebuild_prelude_and_rewarm(brain)      # brain: brain.app.Brain
```

```python
async def rebuild_prelude_and_rewarm(
    app_state: Any,                 # the brain.app.Brain instance
    *,
    now: datetime.datetime | None = None,   # test seam; local wall clock by default
    warm: bool = True,              # False = rebuild and re-align, do not spend a turn
) -> PreludeRewarm: ...
```

`app_state` is duck-typed: anything with `.assembler`, `.store`, `.config`
and `.gateway` works, so a fake in a scheduler test needs no real brain.
It is safe to call when Tier A is down, when the store has no rows, and when
nothing changed; it never raises, and it never blocks on a lock held by a
turn.

Equivalent method on the brain, same result object, for callers that already
hold the instance:

```python
result = await brain.rewarm_prefix()          # brain/src/brain/app.py
```

`Brain.rewarm_prefix` is exactly `rebuild_prelude_and_rewarm(self)`; the
scheduler may bind either. Prefer the module function if the job is
constructed before the `Brain` exists.

## What it does, in order

1. Re-render the daily prelude from the store's `state.day_boundary` row
   (service day, `brain/store/boundary.py`) plus `memory/<date>.md`.
2. Rebuild the stable prefix: bootstrap files, then the prelude, then the
   block-alignment filler.
3. Re-align to the 1,600-token boundary against Tier A's `/tokenize`
   (the word-budget counter when the tier is down).
4. Re-warm: one synthetic turn on the new prefix, the same shape as the
   startup warm (`Brain.warm_prefix`), `consumer=rewarm` in the ledger.
5. Log before/after prelude tokens, prefix tokens and padding.

## The result object

`brain.context.prelude.PreludeRewarm`, a frozen dataclass. Fields the
scheduler will want on the `jobs` row / ledger:

| field | meaning |
|---|---|
| `changed` | the prelude text differs from the one the prefix carried |
| `service_day` | ISO date of the day the new prelude names |
| `prelude_tokens_before` / `prelude_tokens_after` | the block's own size |
| `prefix_tokens_before` / `prefix_tokens_after` | aligned totals, both `% 1600 == 0` when the tier answered |
| `padding_before` / `padding_after` | filler tokens |
| `aligned` | the re-align reached a block boundary |
| `warmed` | the synthetic turn completed |
| `warm` | the warm result dict (`prompt_tokens`, `cached_tokens`, `completion_tokens`, `ms`, `error`) or `None` |
| `ms` | wall time of the whole rebuild |
| `error` | the first failure's `Type: message`, or `None` |

`result.ok` is `aligned and error is None`. A rewarm whose prelude did not
change still re-aligns and re-warms (cheap, and the boundary is the point at
which the memory files on disk are re-read).

## Ordering against the store boundary

The job must call `Store.day_boundary(...)` **before** this, in the same
04:00 handler: the prelude is seeded from `state.day_boundary`, so a rewarm
that runs first renders yesterday's prelude. `docs/rules/brain-core.md`
section 9: "abort in-flight run -> store boundary -> fresh session (prelude
re-arms)".

Cost: one Tier A `/tokenize` call plus one 8-token generation. Expect
seconds, not minutes; a wall-clock cap of 120 s is generous (the warm turn's
own deadline is `brain.app.WARM_DEADLINE_S`, 120 s).

---

## Delivered (Part D, 2026-09-06 12:20 UTC)

The signature above held; nothing moved. What shipped:

- `brain.context.prelude.rebuild_prelude_and_rewarm(app_state, *, now=None,
  warm=True, memory_root=None) -> PreludeRewarm` — one extra keyword,
  `memory_root`, which the brain passes from `BRAIN_MEMORY_DIR`. Callers that
  omit it get `memory/` beside the store file.
- `Brain.rewarm_prefix()` in `brain/src/brain/app.py` — `rebuild_prelude_and_rewarm(self)`
  with the config's memory dir, and it also re-renders `SELF.md` / `ROOM.md`.
  It stashes the result on `brain.rewarm`, which `/health` surfaces.
- `PreludeRewarm` with every field this note listed, plus `.ok` and `.as_dict()`.

Measured, so the wall-clock cap can be set from a number rather than a guess:
the whole rebuild is one Tier A `/tokenize` round (two calls) plus one 8-token
generation. The re-warm turn re-prefills **one 1,568-token cache block** —
that is the engine's block, not the 1,600 the prefix is aligned to; see
`bench/08/live/*/prelude-cache.txt`. About 1.6 s of prefill once a day.
