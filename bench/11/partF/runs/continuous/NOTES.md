# Arm 1, `continuous` (`BRAIN_DECODE_PACING=off`): what the rows say

Window 13:07:44 – 13:14:55Z, brain `MainPID=509585` (restarted 12:59:22Z),
baselines `ledger` 330 / `runs` 243 (`box-before.txt`). Ten of ten utterances
produced a run and all ten reached `FINAL` (`ledger-audit.txt`).

**Three endpointer splits.** Utterances 2, 4 and 8 were each cut in two by the
VAD, so the window holds **13** runs, not 10: `rf45f09228b76`
("Why should I rust and be stupid?"), `rb12e3601b1e4` ("Thinking of all
this. I") and `r7309288a5a41` ("Seeing that I am so fine.") are the first
halves and are marked `*** NOT ONE OF THE TEN ***` by the audit. The harness
kept the *second* half's run id in each case, and those three mic rows are
anchored on `first_delta` rather than `speech_end`, which is why the table
marks them `**n**` and excludes them from the eos-anchored percentiles — task
10's rule, unchanged.

**Three `runs.gate` rows read `queued`, and that is a defect worth a line.**
The gate stack runs for every turn, including a queued one: `submit` calls
`_gate_decision` before it ever looks at the session
(`brain/src/brain/turn/engine.py:324`), and the `ledger` row is written there.
But when the turn is promoted off the queue, `_promote_locked` starts the run
with `GateDecision.admitted("queued")` (`engine.py:1498`), which **overwrites
the `runs.gate` column** with the string `queued`. Part B's design sentence is
"each gate records its decision on the `runs` row (`gate` column)"; for a turn
that arrived while another reply was still running, it does not. The decision
itself is not lost — the `gate` ledger row has the full trace and its modes —
so `arm_summary.py` joins the two on time and prints both columns. Nothing was
changed here; this is a finding for the planning session.

**The floor classifier costs ~0.83 s of the ~2.9 s to the first TTS request.**
Every turn whose room read as occupied ran the Tier B classifier:
`tier=b consumer=(none) ... total_ms=825–829, prompt≈280, completion=15`,
one per turn, inside the 1.0 s deadline every time in this arm.

**Structural silence did not fire on the model's own grammar.** Turn 4
("Went to sleep.") produced the reply **`SAY: STAY_SILENT`** and the run ended
`FINAL`, not `SILENT`: `turns` row 178, and the Pi's driven row for
`re94a637bd4ae` carries `first_audio` and 2.32 s of PCM, so the robot said it
out loud. The head-hold's `strip_lead` removes bracketed tags
(`[EMOTION:…]`, `[LOOK:…]`) but not the persona's `SAY:` cue
(`prompts/AGENTS.md:175`, "`SAY: STAY_SILENT` — say nothing aloud"), so
`classify_head` sees `SAY: STAY_SILENT`, calls it prose, and releases the hold
on the first delta. The cue stripper *does* know the cue — the same run has a
`{"event": "stripped_cues", "cues": ["SAY:"]}` ledger row — but it runs after
the hold has already decided. Reproduced identically in arm 2
(`r1a3d65c9ecaf`). Not fixed here: it is Part B's code and fixing it mid-arm
would have invalidated the comparison.

**One reply finished `tool_calls`.** `r1500bec76172`'s Tier A row reports
`finish=tool_calls` with 179 completion tokens; tools are out of this slice's
scope and nothing consumed them, so the reply is simply what the model said
before it tried to call one.
