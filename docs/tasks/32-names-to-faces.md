# Task 32: names to faces (Phase 4, slice 2)

For `gx10-1`, after task 31 Part C is recorded. Ryan's question on
2026-09-12 (02:50Z): "should it not have registered my face with my
name?" It should, and it could not: slice 1 runs identity anonymous
because the store has nowhere to keep a face embedding and nothing
binds a spoken name to a seen face. The result that night: the robot
greeted him, he said "I'm Ryan", and it asked again on every turn
because the room render kept saying one unidentified person was
present (results 31, the B.6 check and its aftermath). This slice
gives the robot a way to learn who it is looking at, and satisfies
task 31 Part E's second gate, which must hold before the perception
unit is enabled with wakes on.

Sources: `docs/rules/perception.md` sections 5 (the anonymous ledger:
`ANON_THETA` 0.48 assignment, absorb at cosine 0.6, bank of 12
prototypes per person by brightness, yaw and roll bucket, consolidate
every 60 s, drop after 14 days unseen, one wake per person at 20 s
dwell, `ABSENT_RESET_S` 3600), 6 (identity linger 600 s), 12 (the
DoA-to-face speaker naming, stale 1.5 s), 13 (`state/persons.json`, the
512-d prototypes), 14 (FRS dropped as a service: `/identify`,
`/enroll/{name}` become perception over the socket and a brain tool);
`docs/contracts/store.md` (`speaker_bindings` keyed by speaker id with
`name`, `face_id`, `confidence`, `bound_by`; `entities` of kind person;
`embeddings` is the 384-d text index and is not used here);
`docs/contracts/voice-protocol-v1.md` (`chat.bind`).

## Part A: somewhere to keep a face

1. Migration `0011_face_prototypes.sql` (the brief said 0009 off a
   stale line in `store.md`; 0009 and 0010 were taken by tasks 18 and
   20 and the contract's "next migration" line was not updated; gx10-1
   corrects the line in the same commit): a table `face_prototypes`
   (person entity id, prototype index 0 to 11, the 512 floats as a
   blob, bucket key, quality, first and last seen) and a column on
   `entities` of kind person for `face_person_id` (perception's pid)
   and `enrolled_by` (`conversation`, `console`, or null). Written only
   through the store socket by perception and by the enrolment tool;
   the ACL from task 31 B.6 extended to exactly those writes. `store.md`
   gains the rows; the contract's migration list and the next number
   updated.
2. The anonymous ledger persists: what `state/persons.json` held in the
   old service (rules 13) lives in `face_prototypes` and the person
   rows, loaded at tick start and saved on the 60 s consolidate pass
   and at stop. This is also task 31 Part E's first gate: a perception
   restart no longer forgets the room, so it does not re-greet it. The
   warm-up alternative is recorded as not needed if this holds;
   measure one restart with a person present and show no second wake.

## Part B: enrolment by conversation, with a confirmation

1. The brain tool `enrol_face(name)`: when the model has asked an
   unknown person's name and received one, it calls the tool; the tool
   asks perception over the socket for the pid of the single unknown
   person currently attentive (rules 3's yaw ratio) and in frame; if
   there is exactly one, perception banks that person's current
   prototypes under an `entities` person row labelled with the name,
   `enrolled_by: conversation`, and returns what it did; if there are
   none or more than one, the tool returns that and the model says so
   rather than guessing. The old service's `/enroll/{name}` logic
   (rules 14, `main.py:128-275`) is the reference for what counts as a
   usable crop.
2. The confirmation: the name is written as provisional until the
   model has confirmed it back ("Ryan, is that right?") and the person
   has assented in the next turn, or until the console's enrolment
   view (Phase 7) confirms it; a mis-heard name ("Rich" for "Reachy"
   on 2026-09-11) must never become a permanent label from one
   utterance. Provisional labels render as "probably Ryan" and are
   dropped if not confirmed within the session.
3. Identity afterwards: the tracker's identity entry and hysteresis
   (rules 2: 2 s, 0.70 and 0.40 entry, 0.50 and 0.30 hold) apply
   against the banked prototypes, so the next time Ryan walks in the
   wake is `arrival:ryan`, not `unknown:<pid>:dwell`, and the render
   says his name.

## Part C: the speaker binder

1. When a voice turn arrives while exactly one person is in frame and
   attentive, the turn's `speaker` is bound to that person's pid in
   `speaker_bindings` (`bound_by: face`), with the confidence from
   rules 12's staleness rule (the face snapshot no older than 1.5 s).
   When the person is enrolled, the binding carries the name and the
   turn's `speaker` field reads it; when not, the binding carries the
   pid, so that "I'm Ryan" from that speaker is the evidence Part B's
   tool uses. Two people in frame: no binding from the face alone; the
   old DoA-to-face rule needs the microphone's direction of arrival,
   which the Pi does not send today, so the two-person case is
   recorded as the Pi-side list's and left unbound.
2. The room render names known people, says "one person not yet
   introduced" for an unknown, and never instructs the model to ask;
   the asking belongs to the dwell wake alone (task 31 Part E's second
   gate). A test drives three turns from an unknown who gives a name
   and asserts the model's context never carries the unidentified
   count as a standing prompt after the wake.

## Part D: the checks

1. Tests: the migration up and down on a fixture store; the ledger
   persisted and reloaded with identical prototypes; the enrolment
   tool with zero, one and two unknowns; provisional to confirmed and
   provisional dropped; the binder with one and two people; the render
   before and after enrolment.
2. Live, on reachy, in a window Ryan gives because it speaks to him:
   wakes armed, tick started fresh; Ryan enters and dwells, the robot
   greets the unknown once and asks; he answers; the tool enrols him
   provisionally and the robot confirms the name back; he assents; the
   render shows his name on the next turn. Then he leaves for over the
   linger and returns: the wake is `arrival:ryan` and the robot greets
   him by name, once. Then a perception restart with him present: no
   second greeting. Every step from the rows, with the run ids.
3. The tick's cost with the gallery loaded (one enrolled person, then
   a fixture of twenty) against task 31 C.1, so identification does not
   eat the headroom.

## Out of scope

The console's enrolment and gallery views (Phase 7), the two-person
binding that needs direction of arrival from the Pi, any change to the
wake vocabulary or the four event types, and any behaviour rule about
whether to answer someone (deferred by Ryan until the complete stack).

## Rules

Everything in CLAUDE.md and task 31's rules; the brain restarted by its
unit only, announced; wakes armed only for Part D.2 and disarmed after
unless Part E of task 31 has enabled the unit by then; the store
migration is the one schema change and is named in `store.md` before
it runs; no enrolment of anyone but Ryan without his word; results
`docs/results/32-names-to-faces.md`, raw under `bench/32/`.
