# Results 130: arming phase A on the robot, one knob per restart

**Box:** gx10-1. **Brief:** `docs/tasks/130-phase-a-arming.md` (55e9eec0).
Started 2026-10-02T05:43Z on Ryan's word, *"autonomy is the next effort, start
that next"*.

## 1. A4's measure: `person.attentive_flip`, no restart

**It is live and emitting, and the measure is a FINDING rather than a pass.**

### The census first, as the brief requires

    SELECT DISTINCT json_extract(json,'$.event') FROM ledger
     WHERE source='perception' AND id >= 887101

**24 distinct events**, `person.attentive_flip` among them. The bound is the
perception child's **own** `tick_started` -- id **887101**,
**2026-10-01T23:06:52.796Z** -- found with `LEAD(ts) OVER (ORDER BY id)` so a
later boot cannot be borrowed; its `next` is NULL, so this boot is still open and
the upper bound is the read's own instant, **2026-10-02T05:43:07.846Z**.

### The count

    SELECT COUNT(*), MIN(ts), MAX(ts) FROM ledger
     WHERE json_extract(json,'$.event')='person.attentive_flip' AND id >= 887101
    -> 230   23:06:55.187Z -> 05:42:11.553Z

**230 flips**, every one on `key='id:Ryan'` (`identity='Ryan'`, `pid='450ed9'`),
**116 to `attentive=false` and 114 to `attentive=true`** -- balanced to two, which
is what a transition counter should look like and is also what rapid oscillation
looks like.

### The rate, on two presence bases that disagree

| basis | present time | flips/present hour |
|---|---|---|
| `person.enter`/`person.leave` pairs on `id:Ryan` (48 rows, one interval still open) | **2.31 h** | **99.7** |
| sum of the flips' own `prior_s` (needs no pairing) | **1.99 h** | **115.3** |
| wall span, for scale | 6.59 h | 34.9 |

**Both are reported and neither is preferred**; they agree within 14%, which is
the useful part -- the rate is ~100/present hour either way.

### The dwell distribution, which is the number that matters

`prior_s` over all 230 flips: **min 0.429, p25 6.58, median 13.86, p75 32.13,
max 405.6 seconds.**

**So the median attention state lasts fourteen seconds and a quarter of them last
under seven.** Ryan sat at a desk. **A person at a desk does not change what he is
attending to a hundred times an hour**, so on its face this channel is measuring
head-pose jitter at least as much as attention.

The writer has hysteresis and it is not enough: `people.py:607` emits once per
transition of `attention_state`, and `:270-278` records that this is deliberately
**not** the published roster flag, with `Track._update_attention` holding the flag
below `ATTENTION_MIN_SAMPLES`. That floor exists; the dwell distribution says it
is set for a different question than "is he attending to the robot".

### Why this is worth raising NOW

    grep -rn "PERSON_ATTENTIVE_FLIP|attentive_flip" brain/src mind/src body/src
      minus row_keys.py  ->  0 references

**Nothing reads it.** It is declared in both row-key vocabularies, written by
perception, and consumed by no one. **So the rate is free to question today and
expensive to question once a gaze policy or a wake rule is hanging off it** --
which is exactly what task 130's next steps arm. A signal that flips every
fourteen seconds will chatter through any consumer that treats it as a state.

**Recommendation, not a change:** before anything consumes A4, decide what dwell
a consumer needs and give the flip a hold to match -- or have the consumer read
the roster's `attentive` with its own hysteresis and leave this row as telemetry.
**Not a decision for this session**, and no code was touched.

### Not established

- Whether 100/present hour is *wrong* rather than merely surprising. There is no
  acceptance line for A4 in the brief and no consumer to disappoint yet.
- Whether the flips cluster (a few bursts of jitter) or spread evenly. The
  quartiles suggest both regimes are present -- a p25 of 6.6 s beside a max of
  405.6 s -- but the burst structure is unread.
- "At his desk" is taken from presence on `id:Ryan`, not from any desk-specific
  reading. The brief's phrase is honoured by the presence filter and nothing more.

### One thing in the census that is mine, not A4's

`swallowed_exception` appears since this boot: **126 rows at
`site='ingest_head.fetch'`, 02:09:11.660Z -> 02:09:20.871Z**, 125
`ConnectionRefusedError` and one `ConnectionResetError`. **That is the body 0.8.6
deploy window** (02:09:02 -> 02:09:20), when I had the Pi's app stopped and
perception's camera ingest was refused. Benign, caused by me, and recorded so the
next reader of this boot's swallow census does not chase it.
