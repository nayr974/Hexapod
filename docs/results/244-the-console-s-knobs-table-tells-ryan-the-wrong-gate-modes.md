# 244: the console's knobs table tells Ryan the wrong gate modes

Box: **gx10-2** (the console; gx10-1 publishes and reads step 3).
Brief: `docs/tasks/244-the-console-s-knobs-table-tells-ryan-the-wrong-gate-modes.md`.
Serves `docs/architecture/personality.md` **section 11** (the console shows the
mind as it is).

**Audit row moved by this push: 11**, annotated IN THE TREE, NOT YET LIVE,
because gx10-1 holds the robot and publishes.

---

## 1. Step 0: the premises, and the three that do not reproduce

The brief's fault is real and its figures reproduce: `knobs` seeded
`gate.rest|shadow` against a live `BRAIN_GATE_REST=enforce`, and
`gate.floor_theta0|0.5` against `FLOOR_THETA0 = 0.35` (`gates.py:234`, read
here). `GateConfig.from_env` reads the environment at the brain's build and
never this table. Three premises around it do not hold as written, and two of
them changed what step 1 had to do.

### 1.1 The rows are NOT a dead mirror: a knob write reaches the live gate

`knobs.APPLIERS` maps each gate knob to `_gate_field`, which does
`gates.config = dataclasses.replace(gates.config, **{field: value})` on the
LIVE `GateStack` (`console/knobs.py`, its own docstring: "GateStack re-reads
`self.config` on every decision, so replacing that frozen dataclass is a live
change to the three gate modes"). So the console's write path is live and only
its READ was wrong.

That makes a wrong display worse rather than harmless, and it is the reason
step 1 is an overlay rather than a write-back: **the figure Ryan reads is the
figure a reader would type back**, and a write-back at boot would be true
until the first applier ran, after which the row and the running config part
again with nothing holding them equal.

### 1.2 "`knobs`' only readers are the three console modules" is false

Two users outside the console, both found by call graph rather than by a grep
of one file:

* `store/store.py:572`, `_check_knob_bounds`, reads the row to validate a
  write against its own `min`/`max`/`choices` -- the store enforcing the
  contract, not a console module.
* `body/mute.py:222` **WRITES** `knobs.robot.mute` on every mute change, in a
  `try/except` whose comment calls it "the console's view, not the state".
  So `docs/contracts/store.md` rule 3 ("the console API is its only writer")
  is stale too; the write is a declared mirror with a named owner, which is a
  different thing from an undeclared second writer, and it is recorded here
  rather than changed.

### 1.3 The `writer` column census is not readable on this box

The brief asks for the writers "by call graph AND by the table's `writer`
column". **gx10-2 has no `hexapod.db` and must never have one**, so the column
half is gx10-1's and is named here as owed rather than guessed. The call-graph
half is above, and the rule that makes it necessary is this project's own: a
call-site census cannot see a write through a store method, and the `writer`
column cannot see a row nobody has written yet, so the two answer different
halves and a "no writer" table carries both.

### 1.4 What the console labels, and what it did not

`public()` labelled `live` (does this knob have an applier) and
`restart_required`. It labelled **nothing about where the value came from**,
which is exactly the field a reader needs when the mirror and the robot
disagree. Step 1 adds `source`.

---

## 2. The finding step 0 produced that the brief could not: the fourth gate

**228 landed `addressing_mode` four hours before this task started, and the
catalogue listed three gates.** So Ryan's console could neither show nor set
the one gate that ships in `enforce` -- the gate that decides whether the robot
answers him at all. A mirror that cannot know about a new gate is this task's
fault one level up: 244 as written repairs the VALUES, and the same week would
have produced a fourth wrong row.

The repair is not another row typed by hand. `LIVE_FROM_CONFIG` is one
declaration of which knobs are a view of the running config and which
`GateConfig` field each shows, and
`test_EVERY_GATE_MODE_ON_THE_CONFIG_HAS_A_KNOB_AND_EVERY_KNOB_A_FIELD`
asserts it in BOTH directions against `dataclasses.fields(GateConfig)` -- so a
fifth gate cannot reach the tree without a catalogue row, an applier and a
place in the map. Asserted against the dataclass and never against a count,
because a count rots on the next commit and teaches a reader to check a number
instead of listing the keys.

---

## 3. Step 1: the console reads the running configuration

| piece | what it does |
|---|---|
| `LIVE_FROM_CONFIG` | the one map: knob name -> `GateConfig` field (five entries) |
| `live_values(brain)` | `{knob: running value}`, or `{}` when there is no gate stack |
| `public(row, live=)` | `value` becomes the running value, `source` says `live`, the table's own figure is kept as `stored_value` |
| `seed(store, live=)` | a FRESH row for a mirrored knob is seeded from the running config, not the catalogue default |
| `GET /api/knobs` | reads the live values ONCE for the whole list and carries `live_source` on the envelope |
| `GET /api/state/knobs/{key}` | the same overlay, so two routes cannot disagree about one knob |

Four decisions worth their reasons:

1. **The stored value is kept, never dropped.** `value: enforce,
   stored_value: shadow` lets a reader see that the mirror was wrong; a
   silently corrected row looks like a table that was always right and
   teaches nobody. It is also what makes step 3's publish read a comparison
   rather than a reading.
2. **`source` distinguishes three states, not two.** `live` (read from the
   running config), `stored` for a knob that is not a view of it, and
   `stored` with `live_source: null` on the envelope for a brain with no gate
   stack -- which is a different silence from a disagreement and would
   otherwise be one blank.
3. **The list route reads the live config ONCE.** Two reads could straddle an
   applier and publish two gate modes from different instants.
4. **Seeding still never touches an existing row.** `seed`'s contract is
   unchanged: the catalogue is a declaration of what exists, not an assertion
   of what it should be set to, so a bound Ryan edited stays edited and the
   truth reaches him through the overlay rather than by a write-back fighting
   his edit.

The floor bar's default is now `gates_mod.FLOOR_THETA0` rather than a second
number, so the two cannot drift again.

---

## 4. The census: every knob row classified

Sixteen rows, by what actually reaches a running object (`APPLIERS`, the
routes, and the call graph), not by `restart_required`:

| class | knobs | reaches |
|---|---|---|
| a view of the running config (new) | `gate.presence`, `gate.rest`, `gate.floor`, `gate.addressing`, `gate.floor_theta0` | read from `GateStack.config`; written through `_gate_field` |
| live applier onto the engine | `turn.max_tokens`, `turn.tool_max_iterations`, `turn.recall_deadline_s` | `RunEngine` attributes, read per run |
| live applier onto TTS | `tts.voice` | `_tts_attr` |
| route-applied mirror | `robot.mute`, `robot.beeps`, `robot.volume`, `tts.instruct` | pushed by `POST /api/robot/{action}` and the voice route (`console/voice.py:277` maps `instruct`); the knob row records the intent |
| restart required | `turn.decode_pacing`, `tts.speed`, `tts.volume` | the env at the next start |

None is dead. One loose sentence found and left as prose rather than changed:
`APPLIERS`' comment says "every name here is `restart_required = False` and
every name not here is `True`", and four names are `False` with no applier --
the three `robot.*` its very next sentence explains, plus `tts.instruct`,
which `voice.py:277` pushes by the same route shape and which the comment does
not name. A candidate, not a change: it is a sentence about TTS's routing, and
this task is about the gate modes.

---

## 5. Step 2: the tests

`tests/rules/test_console_knob_live_modes.py`, 11 arms.

The discriminating fixture is the live robot exactly: the config says
`enforce` and the row says `shadow`. A fixture where both agree would pass on
the mirror and on the overlay alike, and the tidiest input usually does. Its
control is the same row rendered with no overlay, which reproduces the pre-244
reading -- the figure that misreported his robot for the week to 2026-10-22.

Two arms exist because a helper's answer is not the route's: the route is
driven through a mounted console with a `TestClient` and asserts
`value`, `stored_value`, `source` and the envelope's `live_source`, with a
second arm for the no-gate-stack brain. That is 228's console-badge lesson one
task over, where a whitelist would have let an arm on the store pass while the
page published null.

`test_AN_APPLIER_WRITE_CANNOT_MAKE_THE_DISPLAY_STALE_AGAIN` is the one that
justifies the design: it drives the real applier and asserts the display
follows the live object while the row keeps saying what it said.

**The mutation audit** (file snapshotted, sha256 equal after, baseline green,
`.pyc` dropped and the mtime pushed forward on every write):

| mutant | arms red |
|---|---|
| the overlay never fires | 4 |
| the stored value is dropped | 3 |
| the fourth gate leaves the map | 2 |
| the seeder ignores the live config | 1 |

---

## 6. Owed

* **Step 3 is gx10-1's**: the console's gate panel against the child's environ
  after the restart, agreeing on all three modes plus the fourth, and on
  theta. The comparison this landing makes possible is per row: `value` from
  the running config against `stored_value` from the table.
* **The `writer` column census** (1.3), on the box that has the store.
* **Two candidates, neither taken**: `store.md` rule 3's "the console API is
  its only writer" is stale (1.2), and `APPLIERS`' comment contradicts itself
  on four names (section 4).
