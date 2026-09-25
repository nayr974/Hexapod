import io, re, sys, pathlib

CONST_DOC = '''
#: TASK 106 PART D.1. ONE ROW PER DESCRIBE, NOT ONE PER EVENT -- and the
#: distinction is the whole of results 106 B.2. `sev_event` is written only
#: when a describe survives the four filters, so 76 % of SEV's engine calls
#: left no row at all: the gateway ledger under-reported SEV's Tier A calls
#: **4.14x** and the engine's total Tier A call count **7.50x** over the
#: 21.7 h epoch of 2026-09-24/25 (results 106 A.1.1, B.2). `sev_call` is the
#: call's own record: what it cost, what class of answer came back, and --
#: the field the part exists for -- WHICH of the two conditions behind
#: `FILTER_NON_EVENT` fired.
#:
#: IT CARRIES CHARS AND NEVER THE SCENE TEXT, modelled key for key on
#: `perception/gist.py:GistStage._call_row`, whose docstring is the argument:
#: `ledger` is never pruned (`docs/contracts/store.md` rule 2), a perception
#: row is recall's corpus and `ledger_fts` indexes the whole `json`, and the
#: live descriptions are of Ryan in his own house. `raw_chars` and
#: `event_chars` are lengths; the sentence stays in `perception.log` and on
#: `state.room_now`.
SEV_CALL = "sev_call"
'''

ROW_DOC = '''

# =====================================================================
# the `sev_call` ledger row -- `perception/sev.py:SevStage._call_row`
# =====================================================================

#: TASK 106 PART D.1, AND `SEV_CALL_NON_EVENT_REASON` IS THE FIELD THE WHOLE
#: ROW WAS ADDED FOR.
#:
#: `sev.filter_event` returns `FILTER_NON_EVENT` from TWO different
#: conditions, `sev.py`'s `if not event or not event.strip()` (the reply
#: carried no EVENT line at all) and `_NON_EVENT.match(text)` (the model
#: answered "none"/"nothing"/"no change"). They were labelled identically, so
#: the 3,925 non-events of the measured epoch -- 71.8 % of every describe and
#: 3.49 h of engine inference a day -- were one number holding two findings
#: (results 106 B.1). **The two say opposite things about what to fix:**
#:
#:   `no_event_line`  the model did not answer in the asked-for shape at all.
#:                    `form` says which rung of `parse_reply` answered and
#:                    `finish_reason='length'` says the 256-token ceiling cut
#:                    the reply before the EVENT line. THE FIX IS THE PROMPT
#:                    (or the ceiling), and no trigger change touches it.
#:   `model_none`     the model looked and said nothing had changed. The call
#:                    was well-formed and the room was simply quiet. THE FIX
#:                    IS THE TRIGGER -- fire less, or fire on a better
#:                    predicate -- and no prompt change touches it.
#:
#: A reader decides between B.1's levers by one query: the ratio of these two
#: over a window. Results 106 B.1 could not run it, which is why its verdict
#: on every trigger lever is "unknowable today".
SEV_CALL_RESULT_CLASS = "result_class"
SEV_CALL_NON_EVENT_REASON = "non_event_reason"
#: The LENGTHS, never the text. `raw_chars` is `Reply.raw_chars` (the whole
#: reply, already computed and dropped on every filtered describe today);
#: `event_chars` is the EVENT line that was filtered, so "the model said
#: NONE" and "the model wrote a sentence the camera filter caught" are
#: different rows without either sentence being recorded.
SEV_CALL_RAW_CHARS = "raw_chars"
SEV_CALL_EVENT_CHARS = "event_chars"
#: THE ENGINE'S OWN WORD FOR WHY IT STOPPED. `length` means `MAX_TOKENS` cut
#: the reply, which is a leading candidate for `no_event_line`: the model
#: emits DOING, then EVENT, then SIGNIFICANCE, so a truncation loses the last
#: two. Carried rather than inferred from `completion_tokens`, task 88's rule.
SEV_CALL_FINISH_REASON = "finish_reason"
#: THE NUMBER THE GATE ACTUALLY COMPARED against `MOTION_THRESH`, which is
#: written nowhere today. Results 106 B.1 could not replay a frame-diff
#: threshold for exactly this reason, and used `sev_event.motion` -- the CLIP
#: score over ~8 grays spanning 4.0 s -- as the only motion column that
#: exists; 58 % of the day's real events read below the gate's own threshold
#: of 8.0 in that column, because averaging a 0.2 s movement over 4 s divides
#: it down. The two are different quantities on different windows and must
#: never be used for each other, so both are on the row.
SEV_CALL_GATE_MOTION = "gate_motion"
#: THE RECONCILIATION, AS ONE INTEGER. `described` is incremented once per
#: describe (`sev.py`, after the reply and before any filter) and this is its
#: value for this call, so a reader holds the identity directly:
#: `count(sev_call rows in an epoch) == max(describe_n) - min(describe_n) + 1`
#: and the per-class counts sum to it. It is also what makes `rows_lost`
#: visible from the rows themselves -- a gap in the sequence.
SEV_CALL_DESCRIBE_N = "describe_n"
#: The clip, as two numbers rather than `sev_event`'s whole `clip` block: a
#: call row is the SMALL row (results 106 B.2 prices it at 439 bytes mean on
#: `gist_call`'s shape against 1,352 for a full `sev_event`), and the frame
#: count and the mp4's size are what the cost model needs -- prompt tokens
#: take exactly three values, one per clip frame count, at ~259 tokens a
#: frame (results 106 A.1.2).
SEV_CALL_CLIP_FRAMES = "clip_frames"
SEV_CALL_CLIP_BYTES = "clip_bytes"
#: When the gate fired, so the row joins to the trigger that caused it and to
#: the `sev_held`/`sev_aborted` rows, which carry the same key.
SEV_CALL_FIRE_AT = "fire_at"

#: What `result_class` can be: `event` for a describe that survived the four
#: filters, else the filter that dropped it -- exactly `by_filter`'s keys, so
#: a count of rows per class reconciles against the `tick_summary` counters
#: without a translation table. Results 106 B.2 proposed folding the
#: non-event split into this enum; it is a separate field instead, so this one
#: stays 1:1 with the counters and the split is queryable on its own.
SEV_RESULT_EVENT = "event"

#: The two conditions behind `FILTER_NON_EVENT`, named once so a reader and a
#: writer spell them alike -- `pcm_sec` against `pcm_seconds` (task 34) is
#: what the rule is made of.
SEV_NON_EVENT_NO_LINE = "no_event_line"
SEV_NON_EVENT_SAID_NONE = "model_none"
SEV_NON_EVENT_REASONS: tuple[str, ...] = (SEV_NON_EVENT_NO_LINE,
                                          SEV_NON_EVENT_SAID_NONE)

SEV_CALL_WRITES: frozenset[str] = frozenset({
    EVENT, "at", SEV_ID, SEV_TS, SEV_STARTED_AT, SEV_CALL_MS,
    SEV_CALL_DESCRIBE_N, SEV_CALL_RESULT_CLASS, SEV_CALL_NON_EVENT_REASON,
    SEV_FORM, SEV_CALL_RAW_CHARS, SEV_CALL_EVENT_CHARS,
    SEV_PROMPT_TOKENS, SEV_COMPLETION_TOKENS, SEV_CALL_FINISH_REASON,
    SEV_TRIGGER, SEV_CALL_FIRE_AT, SEV_CALL_GATE_MOTION, SEV_MOTION,
    SEV_CALL_CLIP_FRAMES, SEV_CALL_CLIP_BYTES, SEV_EMITTED,
    SEV_TIER, SEV_PRIORITY,
})

#: DECLARED AND UNEXERCISED, the same state `SEV_EVENT_READS` was in between
#: task 42 Part B and Part C, and recorded as such rather than left to be
#: inferred. The reader is the Part B.1 query this row was built to make
#: possible (`result_class` x `non_event_reason` over a window) and the cost
#: model of results 106 A.1.2; until one lands in the tree nothing outside
#: `perception/sev.py` names these.
SEV_CALL_READS: frozenset[str] = frozenset({
    EVENT, SEV_ID, SEV_TS, SEV_STARTED_AT, SEV_CALL_MS,
    SEV_CALL_DESCRIBE_N, SEV_CALL_RESULT_CLASS, SEV_CALL_NON_EVENT_REASON,
    SEV_FORM, SEV_CALL_RAW_CHARS, SEV_CALL_FINISH_REASON,
    SEV_TRIGGER, SEV_CALL_GATE_MOTION, SEV_PROMPT_TOKENS,
    SEV_COMPLETION_TOKENS, SEV_EMITTED,
})
'''

ALL_NAMES = ['"SEV_CALL"', '"SEV_CALL_CLIP_BYTES"', '"SEV_CALL_CLIP_FRAMES"',
             '"SEV_CALL_DESCRIBE_N"', '"SEV_CALL_EVENT_CHARS"',
             '"SEV_CALL_FINISH_REASON"', '"SEV_CALL_FIRE_AT"',
             '"SEV_CALL_GATE_MOTION"', '"SEV_CALL_NON_EVENT_REASON"',
             '"SEV_CALL_RAW_CHARS"', '"SEV_CALL_READS"',
             '"SEV_CALL_RESULT_CLASS"', '"SEV_CALL_WRITES"',
             '"SEV_NON_EVENT_NO_LINE"', '"SEV_NON_EVENT_REASONS"',
             '"SEV_NON_EVENT_SAID_NONE"', '"SEV_RESULT_EVENT"']

for rel in ("perception/src/perception/row_keys.py", "brain/src/brain/row_keys.py"):
    p = pathlib.Path(rel)
    src = p.read_text()
    # 1. the SEV_CALL constant, after SEV_ABORTED
    anchor = 'SEV_HELD = "sev_held"\nSEV_ABORTED = "sev_aborted"\n'
    assert src.count(anchor) == 1, (rel, "anchor SEV_ABORTED")
    src = src.replace(anchor, anchor + CONST_DOC, 1)
    # 2. PERCEPTION_EVENTS
    ev = "    SEV_HELD, SEV_ABORTED,\n})"
    assert src.count(ev) == 1, (rel, "anchor PERCEPTION_EVENTS")
    src = src.replace(ev, "    SEV_HELD, SEV_ABORTED, SEV_CALL,\n})", 1)
    # 3. the key block + surface, before SURFACES
    surf = "\nSURFACES: dict[str, Surface] = {"
    assert src.count(surf) == 1, (rel, "anchor SURFACES")
    src = src.replace(surf, ROW_DOC + surf, 1)
    # 4. the surface entry
    sev_ev = ('                         SEV_EVENT_WRITES, SEV_EVENT_READS),\n')
    assert src.count(sev_ev) == 1, (rel, "anchor sev_event surface")
    src = src.replace(sev_ev, sev_ev +
                      '    "sev_call": Surface("sev_call",\n'
                      '                        "perception/sev.py:SevStage._call_row",\n'
                      '                        SEV_CALL_WRITES, SEV_CALL_READS),\n', 1)
    # 5. __all__
    a = '    "SEV_CALL_MS",\n'
    assert src.count(a) == 1, (rel, "anchor __all__")
    src = src.replace(a, "".join(f"    {n},\n" for n in ALL_NAMES[:1]) + a
                      + "".join(f"    {n},\n" for n in ALL_NAMES[1:]), 1)
    p.write_text(src)
    print("patched", rel)
