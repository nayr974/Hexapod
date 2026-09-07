# The eight integration deadlines, sized (task 20 D.1)

F.8.7's formula, with the rules' own constant as the FLOOR:
    floor + input_tokens x 0.0006 + max_tokens x 0.13, clamped to 780 s

| call | rules' floor | max_tokens | input | sized | change | source of the input |
|---|---|---|---|---|---|---|
| `becoming.mood` | 90 s | 400 | ~222 | **142.2 s** | +52.2 s | F.8.5 measured: 222 prompt / 43 completion |
| `episodic.curate` | 90 s | 900 | ~645 | **207.5 s** | +117.5 s | F.8.5 measured: 645 prompt / 536, 49.9 s used |
| `episodic.merge` | 90 s | 900 | ~400 | **207.3 s** | +117.3 s | shape estimate: the state's threads |
| `intentions.mint` | 90 s | 300 | ~400 | **129.2 s** | +39.2 s | shape estimate: today's lived plans |
| `intentions.reconcile` | 90 s | 300 | ~500 | **129.3 s** | +39.3 s | shape estimate: digest + open rows |
| `people.curate` | 60 s | 500 | ~600 | **125.5 s** | +65.5 s | shape estimate: one person's record |
| `rituals.author` | 60 s | 300 | ~250 | **99.2 s** | +39.2 s | shape estimate: arrival candidates |
| `rituals.relational` | 60 s | 300 | ~250 | **99.2 s** | +39.2 s | shape estimate: the lines said |

Every row is longer than the rule, none is shorter, and that is the whole
safety argument: the floor IS the rules' number, so sizing can only ever
give a call more room than s4 or s5 allows it. Nothing was re-measured --
the two rates are task 12's and task 14 D.10's measurements of this box's
Tier A, and all eight calls run on that tier.

The one measured row is the reason this part exists: `episodic.curate`
spent 49.9 s of its flat 90 on the first real digest (F.8.5), which is
55% of a deadline task 18 F3 had reasoned was generous for a small call.

**Correction, 2026-09-07 (gx10-1, task 21 Part B).** The two `intentions` rows
above read `60 s` / `500` when this table was written; the code passes **90 s**
and **300** -- `mind/src/mind/intentions.py:106-107` (`MODEL_TIMEOUT_S = 90.0`,
`MODEL_MAX_TOKENS = 300`), used by both call sites (`:394-395` the mint,
`:500-501` the reconcile). The live evidence is
`bench/21/partA/02-sized-deadlines.txt`, which ran the real call sites against
the live store: `intents.reconcile` came out at **129.1 s** for 232 input tokens
with `max_tokens: 300`, and `intentions.mint` at 90 s + 0.13x300. The two
`sized` and `change` cells are recomputed here with the same formula and
nothing else in the file is touched. A `bench/NN/` file is a raw record and is
not rewritten; this is the exception the planning session asked for by name --
a correction of a documentation defect in the table's own inputs, dated and
signed here rather than left to mislead the next reader. The safety argument is
unchanged and stronger: both rows are still longer than the rules' floor.
