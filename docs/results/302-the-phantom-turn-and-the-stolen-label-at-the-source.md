# 302: how a two-word phantom becomes a turn, and how a phantom steals his label, read at the source

Box **gx10-2**, 2026-10-29. Brief `docs/tasks/302-the-phantom-turn-and-the-stolen-label-at-the-source.md`.
Serves `docs/architecture/personality.md` section **2.5** (Hearing). Raw material
under `bench/302/`. Third person. **No production change: this is a code reading
with tests that PIN what the gateway does today, so brief 303's fix has a
before-picture that is not a lie.**
no-row-moved: this landing is tests and docs only; 2.5's audit row is 301's to
move and 303's to move again, and nothing here changed a faculty.

Sites are cited **by symbol**: the gateway is under concurrent edit.

## 0. The three answers, one line each

1. **Which gate admits a two-word final with music on?** None of them, because
   none of them is asked. The barge table's first gate (`audible`) suppresses
   with the robot silent, so gates 2-6 never decide; `ECHO_MIN_WORDS` 3 is a
   floor on *suppression*, so two words are below the threshold at which the
   gateway will call anything an echo; and the only predicates between a final
   and a `chat.send` are `self.drive`, the endpointer's `rejected` (always
   False: the shipped filter is `NoHallucinationFilter`) and `has_speech`,
   which counts alphanumeric characters in a string.
2. **The second pass's replacement rule on a short final?**
   `second_pass.transcribe` adopts **any non-empty answer that arrives inside
   the deadline**, whatever its length. There is no comparison between
   `streaming_chars` and `second_pass_chars` anywhere in the function; both are
   recorded and neither is read.
3. **How does `speaker_N` become `you`?** It does not. `you` is the console's
   fallback for a user row whose `speaker` is NULL (`row.speaker || "you"`, one
   expression in `console/index.html`'s `onRow`). The raw diarizer tag renders
   as itself. `you` does not mean "bound to Ryan" and does not mean "the turn
   that produced a reply".

**301 landed mid-reading** (origin `ccb054e09`, then `1994446cc`) and its cause
falls inside this code: the 18:40:25Z clip was 2.944 s of silence,
`streaming_chars` 0, VAD peak 0.0018 against a 0.5 threshold, and Granite wrote
"thank you" into it. Section 4 folds that in and pins it. Nothing was fixed.

## 1. How the gates were enumerated

A grep is not an enumeration (CLAUDE.md; a brief named two writers this week
where a walk found six). `bench/302/enumerate_gates.py` walks the AST and
prints seven lists with their counts; `bench/302/enumeration.txt` is its output
on this tree. The counts:

| list | n | what it is |
| --- | --- | --- |
| `BARGE_GATES` | 6 | the gateway's partial-leg table, read from the module tuple |
| finalize paths | 11 call sites | every way `turn_end.py` ends a turn |
| `Ruling(True, ...)` | 5 | every drop in `brain/turn/gates.py` |
| `speaker=` writers | 21 | every call under `brain/src` naming a speaker |
| console label choosers | 1 | after JS comments are stripped; a bare regex says 2 |
| second-pass conditions | 7 | every branch on the second-pass path (section 4) |
| `mark_onset` sites | 1 | deduped on position (section 4) |

Two of those counts are traps worth naming. The console's default is
**discussed in a comment two lines above the line that applies it**, so an
undeduped text search reports two sites and the sentence "one chooser" would be
wrong by the same amount. And `self.buf.mark_onset()` is **both** a `Call` and
an `Attribute` in one `ast.walk`, so an undeduped walk reports two sites for
one line -- the grep's error, arrived at from the other side.

## 2. The path of a two-word final

Every clause a final crosses, in order, with what it would have said about
"thank you" at 18:40:25Z with the robot silent and music on the room speaker.

| clause | symbol | what it reads | on 18:40:25Z |
| --- | --- | --- | --- |
| min-turn guard | `turn_end.complete` | `voiced_s` vs `VAD_MIN_TURN_S` 0.45, and `engine_eou` | **the only clause in the whole path that asks about speech energy.** Reached only from `_on_pause`; `engine_eou=True` returns complete at any length |
| the other finalize paths | `_on_stall`, `_arm_fallback`, `client_commit`, `_on_watchdog`, `commit_failed`, `turn_timeout` | a timer, and for `_on_stall` whether the partial is non-empty | finalize without consulting the VAD at all |
| hallucination filter | `turn_end.NoHallucinationFilter.rejects` | `TurnEvidence` (text, reason, `partial_growth`, `voiced_s`, `partials`) | **returns False unconditionally.** It is the default the endpointer installs |
| the gateway's own guard | `VoiceSession._emit_final` | `self.drive`, `rejected`, `has_speech(text)` | admits: driven, not rejected, and the text has letters in it |
| barge `audible` | `gates._gate_audible` | the body's `playback` frame | **suppresses** -- the robot is silent, so the barge table decides nothing about this final |
| barge `echo` | `gates.echo_check` | `ECHO_MIN_WORDS` 3, freshness, position | not an echo: two words is below the floor |
| barge `trust_words` | `gates._gate_trust_words` | `BARGE_TRUST_WORDS` 3 | **exempts a FINAL by its first line** ("no partial to distrust") |
| presence | `GateStack._presence` | the room snapshot | admits |
| rest | `GateStack._rest` | depth, trigger | admits (awake) |
| floor | `GateStack._floor` -> `floor_score` | `name_hit`, `n_present`, `n_speakers`, engagement, gaze | `n_present <= 1` sets `solo`, which returns `floor:solo` before the classifier is asked. Word count is not an input |
| addressing | `GateStack._addressing` -> `addressing.step_voice` | state, name token, dismissal, roster | the state was OPEN (he had been talking since 18:12Z), so clause 4 admits on the STATE, never on the utterance |

**Nothing asks "did the VAD hear speech energy for these words".** 297's
`second_pass_lead_s` describes the clip; the final is never asked. The one
clause that could -- `complete()` -- governs whether the *pause* path
finalizes, not whether the resulting text is a turn, and an engine EOU
overrides it on any length including zero.

The cheapest reading of the table: **music on the room speaker reaches none of
these objects through any field.** `BargeInput` has no room-audio input;
`TurnEvidence` has `voiced_s` and nobody weighs it; `floor_score` and
`step_voice` take text and state.

## 3. The second pass on a short final

`second_pass.transcribe`, as code, is one rule:

- `not pcm` -> no request, streaming text stands.
- timeout / `URLError` / `OSError` / `ValueError` -> streaming text stands.
- `not (text or '').strip()` -> streaming text stands.
- **otherwise the answer replaces the final, whole.**

`differs` is computed on the normalised strings and goes on the row; it gates
nothing but a log line. `streaming_chars` and `second_pass_chars` both go on
the row and **are never compared**: `test_transcribe_never_compares_the_two_char_counts`
reads every `Compare` node in the function and asserts none touches both, and
counts `n_stream`'s five Load sites, all of them arguments to a constructor.

So on a short final the second pass accepts text **four times longer** as
readily as text a third as long. A final the streaming pass produced entirely
from non-speech **cannot be told apart from a real short reply** by anything
`SecondPassResult` carries: two calls with the same streaming text and the same
engine answer produce byte-identical results across all seven fields, pinned by
`test_a_phantom_final_and_a_real_short_reply_leave_identical_evidence`.

On the clip: `_maybe_second_pass` reads `lead_s`, `seconds` and `truncated`
**before** `take()`, and takes **above** its own `if not self.config.second_pass`
(pinned from the AST as an order, not a value). So the right bound -- the
buffer reset at each final -- always holds. The left bound is section 4.

## 4. What 301 adds, pinned and not fixed

gx10-1's rows say the 18:40:25Z clip was 2.944 s of silence with
`streaming_chars` 0 and an empty partial, 113 ms after an unmute, and that 297
**does** fire (16 rows, 11 with `lead_s` > 0, two at 59.5). So clip length was
never the whole cause. Two things follow in this source, and both are pinned.

**(a) Nothing on the second-pass path tests for speech being present.** The
path is three functions -- `VoiceSession._maybe_second_pass`,
`second_pass.transcribe`, `second_pass._post`. Their branch conditions,
collected from the AST and asserted as a list so the denominator is in the
failure message, are exactly seven:

    _maybe_second_pass: not self.config.second_pass
    _maybe_second_pass: result.used_second_pass and result.differs
            transcribe: not pcm
            transcribe: not (text or '').strip()
            transcribe: status            (x2, the HTTP-status ternaries)
                 _post: key

Two touch the data. `not pcm` is "are there any bytes", and 2.944 s of silence
is 94,208 of them. `not text.strip()` is about the answer. **No name the
gateway has for speech energy** -- `speech_run_s`, `voiced_s`, `_voiced_span`,
`_speech_start_at`, `vad`, `speech_start`, peak, rms, `silence_s`, `min_turn_s`,
`audible` -- appears in any of the seven. The only predicate in the path named
for speech is `has_speech`, and it is a test on a *string*.

And `_emit_final` runs the second pass **before** the `has_speech` guard, so a
streaming final of zero characters -- which would not have survived that guard
-- is replaced by the engine's invention, which does.
`test_a_silent_clip_and_an_empty_streaming_final_still_become_a_turn` drives
exactly that shape.

**(b) `mark_onset` has one production call site, so the trim is inert when the
VAD never opens.** Walked, not grepped, over the four src dirs and `tools/`,
deduped on position: **one** site, in `VoiceSession.on_binary`, inside
`if self.config.second_pass:` inside `elif event.kind == 'speech_start':`. The
guard chain is the assertion, not just its innermost link. So on a turn whose
audio the VAD never opened on, nothing marks, `take()` returns everything since
the previous final, `lead_s` stays 0.0 and `truncated` reports the cap. That is
gx10-1's two turns tonight at the 60 s cap with `lead_s` 0.0, and it is a
property of the **wiring**, not of 297's code: `UtteranceBuffer`'s own docstring
says "with no onset the old behaviour stands".

`UtteranceBuffer.__slots__` is `("_chunks", "_bytes", "_onset_marked",
"lead_s", "truncated")`. A second of digital silence reads exactly as a second
of his voice. **A speech test on this path cannot be written from what the clip
carries today** -- that is a cost for the fix brief to price, not a complaint.

## 5. The label

`you` is not a binding. It is `row.speaker || "you"`, the **one** user-label
chooser in `console/index.html`'s `onRow`, applied after a `ROBOT_SOURCES`
branch that catches `social`, `presence`, `iv_proposal` and
`iv_proposal_deliver`. A user row with a NULL `speaker` renders `you`; a row
with `speaker_1` renders `speaker_1`.

How a tag gets there: the STT stream mints `speaker_epoch` per socket
(`secrets.token_hex(4)` in `NemoSpeechWsStream`); per-word tags are normalised
to `speaker_N` by `diarization.normalize_speaker_id`; `reduce_words` binds by
majority on word count keyed on `start`; `frame_fields` emits **all four fields
or none** -- empty when the turn is untagged, when the socket minted no epoch,
or when the words carry no timings. `submit_turn` passes `fields.get("speaker")`
to `Turn.speaker`, and `RunEngine._persist_user_turn` writes it to
`turns.speaker` unchanged.

Three things this rules out:

- **`speaker_N` never becomes `you`.** They are two different renderings of two
  different column states. The phantom showed `you` because its final carried
  no tagged words; his real words showed `speaker_1` because theirs did.
- **A phantom cannot steal a binding.** `speaker_bindings.key` is
  `<speaker_epoch>:<turn_seq>:<speaker_N>`; `binder.binding_key` returns None
  without the epoch **and** the turn, and both `RunEngine.bind_speaker` and the
  console's relabel route refuse a short key. Nothing privileges the first
  tagged turn of an epoch.
- **The resolution exists and the chat panel does not use it.**
  `RunEngine._speaker_label` resolves `speaker_bindings` into a `label` for the
  model and the `user_message` frame; `bind_speaker` writes exactly one
  collection, `speaker_bindings`, and never `turns.speaker` (read from the AST).
  The chat panel renders the raw column, so a speaker the robot has bound still
  shows as `speaker_N`. That half is gx10-1's and brief 303's.

A contested turn that binds nobody also renders `you`, by the same fallback
down a different road.

## 6. The tests, and that they are fuses

`tests/rules/test_302_phantom_turn_and_stolen_label.py`, 23 tests, all passing
on this tree, all `not live`, none touching a socket, a model, the store or the
GPU. Four sections matching sections 2-5 above.

Three assertions are taken from **source** rather than behaviour, so each was
seen to **move** before it was trusted (`bench/302/pin_mutations.py`, output in
`bench/302/pin-mutations.txt`; mutations are applied to copies of the text and
nothing is written to the tree):

| pin | unmutated | mutated |
| --- | --- | --- |
| `_emit_final`'s admission clause | 3 terms | 4, after a word-count term is added |
| the console chooser reads `label` | False | True, after a label is wired in |
| `bind_speaker`'s written collections | `{speaker_bindings}` | `+ turns`, after a `turns` write is injected |

The one that matters most for 303: the admission clause is pinned as an exact
three-term set, so the natural shape of the fix -- a fourth predicate -- reds
this test and names itself.

## 7. Candidate fixes, with their cost. **None built.**

- **A speech gate on the second-pass clip.** The cheapest site is
  `_maybe_second_pass`, which already holds `lead_s`, `clip_s` and the pcm.
  Cost: `UtteranceBuffer` carries no measure of speech, so the gate needs
  either a new field fed from the VAD's events (the endpointer already has
  `_voiced_span`, one object away) or an energy pass over the clip. The second
  is cheap in CPU and is a *second* speech detector disagreeing with Silero.
- **Refuse to replace an empty streaming final.** One clause in `transcribe`:
  with `n_stream == 0`, do not adopt. Cost: it is exactly the case the second
  pass was built for when the streaming model drops a quiet first word, so this
  trades one failure for another and needs 301's rows to size.
- **Move the second pass below the `has_speech` guard.** Cost: a final of zero
  characters would then never be re-read at all; same trade, further upstream.
- **Give the clip a left bound that does not need a VAD edge.** The onset mark
  is the only one today and has one caller. Cost: whatever bound replaces it is
  a new quantity, and the pre-roll's two errors are not symmetric.
- **Render the binding in the console.** The resolution already exists
  (`_speaker_label`); the chat panel needs the field on the row. Cost: a
  console change plus whatever puts `label` on the turn row. gx10-1's.

## 8. What this reading does not say

It does not say the phantom's author is Granite -- 301 says that from the rows.
It does not say the gates *should* have rejected the final; it says which
clauses exist and what each one reads. And "no gate rejects this" is a claim
about the lists in section 1: six barge gates, eleven finalize call sites, five
drops, seven second-pass conditions, one onset site, one console chooser, each
read from the AST by a tracked tool whose output is in `bench/302/`.
