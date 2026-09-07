# The eight integration deadlines, sized (task 20 D.1)

F.8.7's formula, with the rules' own constant as the FLOOR:
    floor + input_tokens x 0.0006 + max_tokens x 0.13, clamped to 780 s

| call | rules' floor | max_tokens | input | sized | change | source of the input |
|---|---|---|---|---|---|---|
| `becoming.mood` | 90 s | 400 | ~222 | **142.2 s** | +52.2 s | F.8.5 measured: 222 prompt / 43 completion |
| `episodic.curate` | 90 s | 900 | ~645 | **207.5 s** | +117.5 s | F.8.5 measured: 645 prompt / 536, 49.9 s used |
| `episodic.merge` | 90 s | 900 | ~400 | **207.3 s** | +117.3 s | shape estimate: the state's threads |
| `intentions.mint` | 60 s | 500 | ~400 | **125.3 s** | +65.3 s | shape estimate: today's lived plans |
| `intentions.reconcile` | 60 s | 500 | ~500 | **125.4 s** | +65.4 s | shape estimate: digest + open rows |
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
