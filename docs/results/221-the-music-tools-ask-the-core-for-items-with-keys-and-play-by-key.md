# Results 221: Roon search and play, against the library the robot actually has

Box: gx10-2. Brief: 221 (the planning session, 2026-10-18, amended the same night
on this box's step 0 reading). Worker: the gx10-2 session.

**Serves `docs/architecture/personality.md` section 9** (the tools the robot is
offered) and **section 4.4** (its own activities). **Audit rows 9 (Roon play) and
4.4 moved**, and the audit is re-dated 2026-10-18.

---

## 1. Step 0: the brief's premises, re-read against the installed package

`roonapi` **0.1.6** in this box's venv, surface enumerated with
`inspect.getmembers(RoonApi)`: **41 public members**.

| the brief said | measured | verdict |
|---|---|---|
| no `search_media` on `RoonApi` | absent from all 41 | **holds** |
| so `RoonAdapter.search` raises `AttributeError` on every call | `roon.py:437` called it | **holds** |
| `play_media(zone, path, ...)` wants a browse path from the root | its own docstring and source | **holds** |
| `play` hands it `[kind, query]` | `roon.py:442` | **holds** |
| the four other tools call methods that exist | `zones`, `playback_control`, `change_volume_percent` all present | **holds** |

**And one the brief did not have, which is why it shipped.** No test in the tree
names `search_media`, `_first_zone_id` or `play_media`. Every fake imitated
**our** `RoonAdapter`; nothing ever faked `RoonApi`. The stub was one level too
high, so two tools that could not work were green through 20 arms and a
publish — CLAUDE.md's hand-written-stub rule (2026-09-27) and its
build-the-fixture-by-calling-the-writer rule (2026-09-26) arriving together.

## 2. The correction to the brief, accepted before building

The brief offered "`play_id` with the item's media_id, **or** the item's Play Now
action, whichever the installed library supports, read not remembered". Read:
**`play_id`'s own source hardcodes `"hierarchy": "browse"`**, while a search must
browse under `"search"`, and **an `item_key` is scoped to the hierarchy and
session that issued it**. A search key handed to `play_id` is a cross-hierarchy
key: it may resolve, and when it does not it fails exactly like a stale key,
which is the worst failure to read afterwards.

So `play` does the action walk itself in the hierarchy the key came from — the
same walk `play_id` and the tail of `play_media` do, pointed at the right place —
and the key search hands back **names its hierarchy** (`search:<item_key>`)
rather than being a bare opaque string. Put to the planning session at 01:06Z and
accepted as a dated amendment to the brief at 01:1xZ.

## 3. What changed

**`brain/src/brain/integrations/roon.py`**

- `search(zone, query, kind, limit)` — the core's own search:
  `browse_browse({hierarchy: "search", search_input, pop_all: True, zone_or_output_id})`,
  load the category headings, enter the one for `kind`
  (`SEARCH_CATEGORY`), load its items, return `{key, title, subtitle}` per row.
  **The zone is resolved BY NAME.** `_first_zone_id` is **removed**: it was
  `next(iter(api.zones or {}), None)`, a positional pick out of a listing of
  everything, which CLAUDE.md rates worse than a pattern (2026-09-26, the first
  pid of every listening socket). Which zone a search runs in decides which
  outputs its play actions offer, so an arbitrary one is a silent wrong answer.
- `play_key(zone, key)` — splits the hierarchy off the key, browses it, loads,
  and walks `action_list` → `action` → play. A result whose first item is a
  **list** is refused, not browsed into: browsing a list navigates, and a `True`
  there would be the tool answering "done" to something that never started.
- `play_path(zone, path)` — `play_media` kept for what it is for, behind its own
  argument, never reachable from a search.
- **An absent category names what the core DID offer** rather than returning an
  empty list. The headings are Roon's words and this box has no core to read them
  from; an empty list reads identically to "no matches" and the mistake would be
  unfalsifiable afterwards. The first live call is therefore diagnostic.

**The two tools' schemas.** `roon_search` gains a required `zone`. `roon_play`
takes `key` **or** `path`, exactly one, with the refusal explicit — the pre-221
tool took `query` and `type` and built a pretend path, so the model could never
say what it meant. A key comes from a search whose titles it has already seen,
which is the only route on which it knows what it is about to play.

## 4. The row: one `ledger` row per tool call

At `ToolRegistry.execute`, the one run site. Keys declared in
`brain/row_keys.py` as `TOOL_CALL_*` with `TOOL_CALL_WRITES` asserted equal to
what the writer writes.

**Why it exists.** This defect's only symptom was an **absence**. `_refusal` turns
every exception into a well-formed `{"ok": false, "error": ...}` body and returns
it cleanly — which is the designed behaviour, and correct: a Roon outage must
cost a refusal and never the turn. So nothing raised, nothing logged above INFO,
and no row named the tool. Ryan's question could not be answered from the store.
That is CLAUDE.md's fail-open family, five instances already recorded, each
closed the same way: the path writes something a census can read.

**It is deliberately not built on `ToolResult.ok`**, which means only "the
executor did not raise". A row keyed on that would have recorded a month of
impossible Roon calls as fine — the instrument agreeing with the defect it exists
to find. It reads the result **body** the model reads.

**Argument KEYS, sorted, never values**, and the **error CLASS, never the
message**: a query is Ryan's words and a message can carry a path, a host or an
argument. A free-text refusal gets `Refused` rather than its first word, so a
census cannot be grouped by whatever the wording happens to start with.

**The population is stated**: every call that named a real tool — successes,
refusals, timeouts and read-only refusals alike. A name no tool answers to writes
nothing (no family to file it under, and the model's spelling mistakes are not
tool failures).

## 4a. The key's lifetime, and what a stale key returns (brief step 1)

**A browse `item_key` means nothing outside the session that issued it.** The
next search in the same session sends `pop_all` and resets the stack, after
which the same `item_key` may address a different item — the probe arm shows the
core handing back `k1` for *Harvest* and then `k1` for *Ragged Glory*.

So the key carries the **generation** of the search that issued it:
`search:<n>:<item_key>`. The adapter keeps one generation per zone
(`multi_session_key` is the zone id, so a search in the kitchen does not
invalidate the office's key), and `play_key` refuses an older generation
**before any browse**, as `StaleKeyError` with the reason slug `stale_key`.

**The lifetime, named:** a key is good until the next search in the same zone,
or until the brain restarts. Both ends are refusals, not surprises.

**Why a refusal and not a best effort.** The failure mode of browsing a recycled
key is *music starting that nobody asked for*, in Ryan's house, at whatever hour
the model tries it. A counted refusal naming the search tool is the only safe
answer, and it is `StaleKeyError`'s own class rather than a bare `LookupError`
so a census can tell "played a key from two searches ago" from "the core could
not find it" — different fixes.

## 4b. The refusal reason (brief step 3)

The row carries `error_class` (what the library did) **and** `reason` (what we
refused and why). `reason` is a **slug from a closed, declared set**
(`REFUSAL_REASONS`, ten members) and never a sentence: a sentence carries
whatever the sentence carries — a zone name, a path, a query that is his words.
The writer records the key only when it matches `[a-z][a-z0-9_]{0,39}`, so a
tool returning prose there contributes nothing rather than smuggling a sentence
into a service record. Driven with the shapes that would defeat a looser guard
(a sentence containing a zone name, spaces and capitals, an over-long string, an
integer, `None`, a dict).

## 4c. The census query (brief step 3)

For the publish, against the brain's store on gx10-1. **gx10-2 has no
`hexapod.db` and must never have one**, so this is written here and run there:

```sql
SELECT json_extract(json,'$.tool')        AS tool,
       json_extract(json,'$.ok')          AS ok,
       json_extract(json,'$.reason')      AS reason,
       json_extract(json,'$.error_class') AS error_class,
       COUNT(*) AS n, CAST(AVG(json_extract(json,'$.ms')) AS INT) AS avg_ms
  FROM ledger
 WHERE source = 'gateway'
   AND json_extract(json,'$.event') = 'tool_call'
   AND ts >= '<the restart's ISO stamp, no trailing Z>'
 GROUP BY tool, ok, reason, error_class
 ORDER BY n DESC;
```

Three things about its shape, each one a trap this repo has paid for. It uses
`json_extract` and not `LIKE '%"event": "tool_call"%"'`, which cannot use an
expression index (16,000x, 2026-10-14). The bound is **ISO text without a
trailing `Z`**, because `'…41.475Z' < '…41Z'` drops every row in the boundary
second. And the first reading is **`n` by key shape, not a rate**: this row is
*arriving*, so every count before the publish is structurally zero and a window
spanning the restart branches on key presence, never on 0.

**The row's first reading is itself the answer to the question that started
221** — "is search working" — which on 2026-10-17 could only be settled by
inspecting a package.

## 5. Arms

| file | arms | what they pin |
|---|---|---|
| `tests/rules/test_roon_adapter_against_the_library.py` (new) | 22 | the adapter against a fake **generated** from the installed `RoonApi`, the key's generation, the stale-key refusal |
| `tests/rules/test_tool_call_row.py` (new) | 19 | the per-call row, the reason slug and its guard, including the Roon defect as the row would have recorded it |
| `tests/rules/test_roon_transport.py` | 24 (was 23) | the six tools' shapes and refusals, plus a new arm asserting the hand-written fake carries every method the real adapter has |

**The generated fake is the repair, not a nicety.** Its attribute surface comes
from `inspect.getmembers(RoonApi)` at import; asking it for a name the installed
class does not have raises `AttributeError` as the real object would, and a name
that exists but is unscripted raises rather than returning a mock's default.
**A method that does not exist cannot be called green in that file.**

Two arms are there to keep the hole shut rather than to test today's code:
`test_search_media_IS_NOT_ON_THE_INSTALLED_LIBRARY_AT_ALL` goes red if a future
`roonapi` adds the method, so the routing-around is re-read deliberately instead
of silently kept; and `test_THE_FAKE_ADAPTER_CARRIES_EVERY_METHOD_THE_TOOLS_CALL`
compares the hand-written fake in the older file against the real adapter,
because nothing compared them and that is how the drift lived.

## 5a. The reverse-apply (`bench/221/reverse_apply.py`), the seventh hand copy

Brief step 2 asks for it by name. `tools/reverse_apply.py` is task 199; that this
is the seventh copy is the argument for 199 and not an excuse to skip the arm.

```
CONTROL: the arms that predate 221, on the POST-221 tree      PASS  3 passed
BASELINE: every arm's tests on the POST-221 tree              PASS  18 passed

THE PROBE: can the PRE-221 adapter search or play at all?
  PRE-221 search  AttributeError: "'search_media' is not on the installed RoonApi"
  PRE-221 play    play_media was handed ['album', 'x']
  REPRODUCES: search calls a method the library does not have, and play hands a
              kind as the first element of a path

ARM 1  the adapter alone
  sanity `grep -c play_key`     post-221 3   ->  pre-221 0
  REPRODUCED  12 failed
ARM 2  the row's writer and its declaration
  sanity `grep -c TOOL_CALL_`   post-221 27  ->  pre-221 0
  REPRODUCED  6 failed

3 arm(s), 3 reproduced, 0 still green     (both sets restored bytes-equal)
```

**The probe is the load-bearing arm and it OBSERVES both halves** — the exception
and the literal `['album', 'x']` handed to `play_media` — rather than inferring
them from a red suite. It loads the pre-221 `roon.py` as its own module (never
installed in `sys.modules` under the live name) and drives it against a fake
generated from the installed `RoonApi`.

**And the harness now refuses to score a collection error as a reproduction.**
209's first attempt restored a source and its test file together and read twenty
`ERROR: not found` lines as a red; here an arm whose reds are *all* `ERROR` and
none `FAILED` is counted as still green, with the reason printed. Both arms above
are `FAILED` throughout.

## 6. What this box cannot certify, said plainly

**There is no Roon core reachable from gx10-2.** Every arm here asserts the CALL
SHAPE — the hierarchy, the zone id, the item keys, their order — against the
generated fake. Whether Roon's search hierarchy answers with the category
headings the API documents (`Tracks`, `Albums`, `Artists`, `Playlists`) is
**unverified**, and a green suite here does not imply it.

**Owed: one bench `roon_search` on gx10-1, by its hand, at the publish.** If the
headings differ, the adapter raises a `LookupError` naming what the core did
offer, so that single call settles it. **No music is played in his house to prove
a tool**; `roon_search` with a bench query is the most that is driven, and
`roon_play` is exercised only by Ryan.

The socket churn gx10-1 measured (31 losses in 14 minutes against a cached
client) is **not touched here** and stays gx10-1's to measure across the landing,
as the brief says.

## 7. The receipt

Classified by `tools/receipt_mode.py`. Rides the same FULL receipt as 209 and its
rider, taken on the union after gates219 lands — one receipt for the three rather
than three receipts, and a FULL receipt on gx10-2 stops nothing of the robot's.

*(figures appended when it closes)*

## 12. The per-call row's `ok` against gx10-1's census (asked 2026-10-19 00:5xZ, answered from the writer)

**NO FINDING AGAINST 221: the row already carries the result's own `ok`, and
it was built for exactly the blindness gx10-1 measured.**

The census: eight roon tool calls in `tool_calls` from 2026-10-18 00:09-00:23Z
on pre-221 code (`roon_play` x4 ok=false, `roon_search` x2 ok=false at 0-1 ms,
`roon_zones` x2 ok), with `tool_calls.error` NULL on all eight. That column is
pre-221 and is blind for the reason the ruling gives: a column that reads
clean over six failed calls is not the instrument.

221's row is a different row -- a `ledger` row, `source='gateway'`,
`event='tool_call'` -- and it carries three fields the old column does not:

| field | `registry.py` | what it answers |
|---|---|---|
| `ok` | `:191` | did the call DO it |
| `error_class` | `:192-198` | what kind of failure |
| `reason` | `:209` | our own refusal slug |

The discriminator the ruling is really about is one line, `registry.py:191`:

    body_class = _body_refusal(res.result)
    ok = res.ok and body_class is None

`ToolResult.ok` alone means only "the executor did not raise", which is
precisely what the Roon tools did for a month: `_refusal` turns every
`AttributeError` into a well-formed `{"ok": false, "error": "..."}` body and
returns it cleanly, so a row built on `res.ok` would have recorded those six
failures as successes -- the instrument agreeing with the defect.
`_body_refusal` (`:144-158`) reads the BODY the model reads, and its docstring
records that reason. So the eight calls above, replayed on 221's writer, would
read `ok=false` on six with an `error_class` of `AttributeError`.

Pinned by `tests/rules/test_tool_call_row.py::test_A_REFUSAL_BODY_IS_NOT_A_
SUCCESS_AND_CARRIES_THE_EXCEPTION_CLASS`, which is one of the six arms the
reverse-apply harness drives red against the pre-221 tree
(`bench/221/reverse_apply.py`, arm 2).

Nothing to fix, in 221 or inside 222. The two pre-221 searches stand as 222's
control row unchanged, and a 222 read classifying by `result.ok` and the
signature of `result.error` is reading the same quantity this row already
stores.
