# Task 103: STT quality levers (gx10-2, stand-in; QUEUED, not started)

Box: **gx10-2**. Written 2026-09-24 by the planning session from Ryan's
words: "I'm not entirely happy with the STT, are there any quality levers
there? are we using a quantized version of the model?" and "don't start
anything right now but let's add a STT quality task after the current
performance optimizations are done". Runs after tasks 94, 96, 100, 101 and
102 are closed.

## What is established

The live transcriber is `nvidia/nemotron-speech-streaming-en-0.6b` as an
8-bit GGUF (`nemotron-speech-streaming-en-0.6b.q8_0.gguf`) with the
`diar_streaming_sortformer_4spk-v2` diarizer, also q8_0, on
nemo-speech.cpp 0.1.0 (`deploy/gx10-2/stt-nemo-speech.service:416-423`),
chunk 0.16 s, right context 1, endpointing off. Results 82 and 87: the
service's commit-to-final is a constant ~41 ms; WER 0 on the twelve
clean test utterances at every setting; the last word arrives only with
the final on 4 of 12, a property of the model; right context 2 recovers
one utterance at ~80 ms a step. Ryan's earlier misrecognitions this week
were room noise from another room.

## Part A: what kind of error (Ryan, on his own time)

A.1. Ryan flags a handful of bad transcripts from the console's turns
view with what he actually said, in his own time; the planning session
sorts them by shape (noise, proper names and house words, homophones,
cut-offs, punctuation) without the text leaving the store. The audio for
flagged turns is under `~/bench-archive/` on gx10-2 only if a capture
path exists (say whether it does); otherwise Part B's set is the twelve
plus new invented utterances in the flagged shapes, read by the same
speaker path task 82 used.

## Part B: the levers, on the stand-in STT (task 87's recipe, :18802)

B.1. Quantisation: the same model as f16 (about 1.2 GB) against q8_0 on
the set, WER and commit-to-final; the diarizer likewise if the flagged
shape is speaker attribution.

B.2. A second pass: the committed utterance re-transcribed by a stronger
offline model (Parakeet TDT 0.6B v3, Canary 1B; whichever this box's
runtimes serve) before the reply is generated; WER against the streaming
final, and the added latency per utterance on the second box's GPU, so
the cost is stated in ms per turn beside the gain.

B.3. Lookahead: right context 2 as a standing setting, its 80 ms a step
against the recovered last words, if Part A's shapes include cut-offs.

B.4. Vocabulary biasing: whether nemo-speech.cpp exposes a hotword or
context list; if so, the names and house words from Part A's shapes, and
the WER on utterances carrying them.

B.5. The audio path: the Pi's mic gain and any noise handling, read from
body's audio path and results 40; a room-noise shape is not a model
question.

## Part C: the statement

Which lever moves which error shape, at what cost in ms per turn; a
recommendation per shape; nothing lands without its own gated deploy
brief (the STT unit is the robot's; a swap of its model or a second pass
is a publish on the speech box, with the way back named).

## Part B closed (2026-09-25 05:33Z, gx10-2, results 103 at 7bb00c0a); Part C waits on Part A

INCIDENT FIRST: the live STT was down 22 s at 05:28:10Z during cleanup.
`pkill -TERM -x nemo-speech` on one line with an echo saying "(not used --
stopping by PID instead)": both halves ran, the stand-in and the live
service are the SAME BINARY, `-x` killed the robot's transcriber, and the
echo asserted the opposite of what the line had done. Started by hand
05:28:24Z, /health 200 at 05:28:32Z. Impact unknown (the turn store is on
gx10-1; gx10-1 reads the window). Two unit properties found, unchanged:
`Restart=on-failure` does not fire on SIGTERM (clean exit), so a kill
leaves the robot deaf with NRestarts 0; and the unit reads `active` ~8 s
before /health answers (no ExecStartPost barrier), so active is not
serving. Both go to task 107.

B.4 IS A TRAP: `speech_contexts` is accepted and PARSED on /v1/realtime
(malformed payloads refused by name) and changes nothing: 10 of 10
transcripts byte-identical to the unbiased arm at boost 1/5/20/100/1000,
on the batch route and via the CLI's own flags, with the errors it should
have fixed being exactly the boosted house words (Sortformer -> "Sort
former", Nemotron -> "Nematron", coxa -> "cocca", tripod gait -> "tripod
gate"); the boosting knobs exist as strings in the binary and no
subcommand accepts them. Present, not wired, not a lever on 0.1.0; a
per-session request field, so if a release wires it the change is the
gateway's, no STT restart. Parsing is not applying.

B.1 BLOCKED upstream: no f16 GGUF exists for the repo, `pull` takes no
quantisation argument, no converter ships. Two facts worth more than the
bench: the GGUF is MIXED precision (272 q8_0, 351 f32, 30 f16 of 653
tensors; under half quantised), and NVIDIA publishes no WER for the GGUF
against full precision, so the quantisation's cost is unmeasured upstream
too. That is the answer to Ryan's "are we using a quantized version":
partly, and nobody has measured what it costs.

B.2 works and is thin: Parakeet TDT 0.6b v3 (already on the box) fixes one
word in ten utterances (coxa) and breaks none, WER 0.0779 -> 0.0679 with
numbers normalised, 21 ms warm; cost understated (warm server, committed
audio, a second model resident beside Tier B); re-measured on the real
path before Part C names it. B.3 NOT answered: rc2 error-for-error
identical to rc1 on a set whose "cut" utterances were complete sentences;
needs Part A's real cut-offs. The harness's commit-to-final is not
latency (frames faster than real time) and is never read against results
87's 41 ms. Two self-corrections: a BETTER label on equal WERs (unrounded
against rounded); c01's "worse" was ITN (seventeen vs 17).

RULED: every lever tested leaves the house-word errors untouched, so Part
C promises nothing until Part A says what Ryan's errors are. Part A is
his: a handful of bad transcripts from the console's turns view with
what he actually said, when he has a moment; the shapes sort from there.

## Part A, first sample (2026-09-25 05:40Z, from Ryan directly, his words as he chose to give them)

Said: "Yeah, you do well with the name Robot." Heard: "Yeah, you do well
with the Nimrod." Shape: a house word / proper-name substitution ("the
name Robot" collapsed to a single dictionary word), the same family as
B.4's Sortformer -> "Sort former" and coxa -> "cocca", which no lever in
Part B reached. The turn is in the store on gx10-1 (his turn just after
05:4xZ); gx10-1 records its `turns.id`, the STT session's timing and the
final's char count beside this line, never the text again. More samples
from him sort the shapes; this one says the shape he notices is the one
the bench already found unreachable by a setting, which makes the
second-pass model (B.2) the only candidate with any evidence, and its
cost on the real path the next measurement.

## Part A, second sample (2026-09-25 05:43Z, from Ryan directly)

Said: "Did you find Waldo?" Heard: "Did you find Wad? Oh". Shape: a
proper name again, this time SPLIT across an end-of-utterance boundary
("Waldo" -> "Wad?" + "Oh"), so the endpointer or the streaming commit
cut inside the word and the second syllable became its own utterance.
That is the cut-off shape B.3 could not test for want of real cut-offs;
right context 2 (results 87: recovers a last word at ~80 ms a step) is
now a candidate with a real case, beside the second pass. gx10-1 records
the turn's id, whether the store holds one turn or two for it, and the
STT session's commit timing, never the text again. Two samples, both
proper names; the shapes so far are name-substitution and name-split.

## The split's mechanism (2026-09-25 05:48Z, gx10-1, cfd78c33)

The split is NOT in the store as two turns: no adjacent pair of his user
turns between 05:39 and 05:45Z is closer than 16.250 s, so either the
STT's own boundary handling merged it before the store saw it, or it fell
after the 05:45:02Z read; the nearest candidate by shape (7559, 3 chars)
sits 20.672 s after its predecessor and was not force-fitted. THE
FINDING FOR B.3: the commit timing is 511.96 to 511.98 ms on every
sampled turn, so `BRAIN_VOICE_MIN_SILENCE_S = 0.5` fires on SILENCE, not
content: a name split across a boundary is a boundary drawn by half a
second of pause inside the name, by something that never looks at the
word. Right context 2 is one lever for it; the min-silence constant and
any word-aware endpointing the STT exposes are the others, and all three
are measured together on the real cut-off shape when B.2's cost is taken.
Read again after 05:45Z for the split's own turn(s).

## B.2 and the cut-off levers: how measured (ruled 2026-09-25 06:11Z)

Two stages, because they answer different questions. STAGE 1, stand-in
(gx10-2, now, under the watchdog with the 1 Hz record): (a) the second
pass's cost in the shape the live path would pay: Parakeet resident
beside Tier B (its steady memory from the record), per-utterance latency
warm and cold at the utterance lengths of Ryan's turns (the store's char
distribution, from gx10-1, not invented), and what it fixes on the two
Part A shapes; (b) the cut-off levers against CONSTRUCTED ground truth
(the rule: a clip built with a known pause), a proper name with an
internal pause swept 0.3 to 0.8 s in digital silence, at min-silence 0.5
against 0.7 and 0.9, and right context 1 against 2, reading where each
setting splits the name and what each costs in commit-to-final on the
twelve clean utterances (the harness's timing is not latency; only the
deltas between arms are read). STAGE 2, live path (gx10-1's side): only
if stage 1 says a lever is worth building; the second pass is a voice
gateway change with its own gated brief, and a min-silence or right
context change is a knob on the live STT unit taken as an announced
outage with the way back named. Stage 1 first; no live change tonight.

## Stage 1 design notes (ruled 2026-09-25 06:13Z)

CORRECTION to the stage 2 line above: `BRAIN_VOICE_MIN_SILENCE_S` is the
BRAIN's endpointer (the gateway issues `input_audio_buffer.commit` after a
silence run of that length), not a setting on the STT server, so a
min-silence change is a brain knob landed at a gated brain restart, not an
STT outage; right context IS the STT unit's. On the stand-in the
min-silence arms are a client-side reproduction of the gateway's commit
rule, labelled as such; gx10-1's 511.96 to 511.98 ms commit timing is
the evidence the real endpointer fires on silence alone, which is what
the loop does. The stimulus: "Did you find Waldo?" rendered through task
82's ref_voice path, the final voiced region located by energy and split
at its interior energy minimum with digital silence of the swept length
inserted, the splice point and the energy trace reported so a reader can
reject the cut. RULED: BOTH splice points, the energy minimum as the
primary arm and the temporal midpoint as the control (more arbitrary,
more reproducible); if the two disagree on where a setting splits the
name, the disagreement is the finding. 1(a) waits on gx10-1's char and
word distribution of Ryan's user turns (n, p50, p90, max, a week's
window); the invented utterances (2.7 to 3.9 s) are not used for the
second-pass timing because they would understate it.

## Stage 1 closed (2026-09-25 06:42Z, gx10-2, results 103 at a892da88); Part C ruled

1(a) THE SECOND PASS IS CHEAP: Parakeet resident beside a serving Tier B
costs ~1.1 GiB (MemAvailable 56.1 to 55.0, steady over seven runs); at
Ryan's percentiles p50 (32 chars) 17 ms, p95 (187) 37, p99 (575) 97, max
(789) 116 warm / 180 cold. THE HONEST NEGATIVE: neither of his errors
reproduces on clean audio; both sentences rendered through TTS transcribe
correctly on the live model, so the substitution lives in his acoustics
and nothing run says whether a second pass fixes it. Supported: with a
600 ms pause spliced inside the name, streaming gives "Wald?" and the
second pass gives "Waldo" in 14 ms. 1(b) 72 arms: 0 of 72 transcribed
the name correctly at ANY right context, min-silence or pause length,
including 0.3 and 0.4 s pauses that were never cut, so the name damage is
NOT the endpointer's; a pause inside a name corrupts it whether or not a
boundary falls there. min-silence cuts 7/12 at 0.5, 3/12 at 0.7, 0/12 at
0.9. RIGHT CONTEXT 2 ARGUES AGAINST ITSELF: same 10/36 cuts as rc1, but
rc1 loses the tail silently 10 of 10 while rc2 recovers it 5 times AS A
WRONG WORD ("Wal" + "Although"; "wall?" + "Though"), which is exactly
Ryan's "Wad? Oh" shape: a hallucinated second utterance. Not shipped for
this shape. The two splice points disagree in 30 of 36 pairs (the shape
of the error changes, never its presence). rc1 to rc2 on the twelve
clean: WER 0 both, commit-to-final delta median -34.2 ms, which is work
moving earlier under a faster-than-real-time harness, not speed. Three
harness faults fixed before any number (690 ms leading silence firing
the commit rule; empty utterances hiding the cut event; a readiness probe
on the keyed route spinning on 401). gx10-2 pushed once with `make lint`
failing on two merged-in lines it had linted before the merge; fixed in
a892da88 with the AST compared: the gate runs on what is pushed.

PART C, RULED: (1) The second pass goes to its own gateway brief, task
108, as the one lever with evidence. (2) Right context stays at 1. (3)
`BRAIN_VOICE_MIN_SILENCE_S` stays at 0.5: 0.7 would remove most cuts
through a pause and cost every turn +200 ms of wait before the commit,
and the cut names are not fixed by not cutting them (0 of 72), so the
trade buys the split's absence and not the name; put to Ryan as a
latency-against-splits choice, not taken. (4) Biasing, f16 and the
endpointer are closed as levers for the name shape on this evidence. (5)
His substitution error is unreproduced and stays open: the next Part A
sample with its turn id, and task 108's live A/B, are the only
instruments that reach it.

## Ryan's word on Part C (2026-09-25 06:49Z)

"Let's build and enable the second-pass transcriber. Keep the silence
threshold as a future option." Task 108 approved to build and enable; the
min-silence 0.7 s option stays recorded here as a future choice, with its
cost (+200 ms every turn) and what it buys (the split's absence, not the
name), untaken.

## Hazards

Stand-in only until Part C; the live STT, its key file and its unit
untouched; nothing of Ryan's voice or words leaves the store or the box;
the same key handling as task 87; the 1 Hz record beside every arm;
`bench/103/` under 5 MB.

## Record

`docs/results/103-stt-quality.md`; the transcription term in
`docs/rules/turn-latency-invariants.md` updated with any second-pass cost.
