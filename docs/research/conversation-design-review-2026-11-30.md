# Conversation design review

Read-only review of the conversational systems, 2026-11-30. Paths are relative to `C:\Repos\Hexapod`. `B/` is `brain/src/brain/`, `M/` is `mind/src/mind/`. Section 6 lists what I read myself, what three sub-readers read for me, and every guess.

## 1. Diagnosis

Conversation is carried by two paths that share almost nothing. The answering path (`B/gateway_voice/`, `B/turn/engine.py`) is fast and well measured. The initiating path (`B/social/moment.py`, `l4.py`, `M/agenda.py`) was built for a quiet room. What the owner misses sits between them: the robot carrying a talk on from inside it.

| Component | What runs today | Where it structurally cannot do it |
|---|---|---|
| Timing, turn-taking | A fixed silence window decides his turn is over: `turn_end.py: TurnEndpointer`, `VAD_MIN_SILENCE_S` 0.35 in code, 0.5 live by env. The learned vote is a stub (`NoLearnedEou`). `speculate.py: PAUSE_S = 0.128` starts the reply early; adopted on 44 of 57 turns. About 2.1 s to first sound. | The window is the same for "what time is it" and "and then I, uh". Nothing predicts the end of a turn, so the wait cannot shrink on a finished sentence or stretch on a hesitation. |
| Incremental listening | Partials feed the stall timer, the barge gates and the speculative submit. Addressing reads finals only. | Nothing understands his words before the commit. Tier A is idle while he speaks. |
| Backchannels, overlap | While he speaks the eyes go `curious` on the first partial (`body/src/body/shell/app.py: _on_listening`) and the head stays on him. No sound, no antenna, no nod. While the robot speaks, 0.4 s of his voice cuts the reply with no words needed (`gateway_voice/gates.py: MIN_BARGE_SPEECH_RUN_S`, onset leg of `decide_barge`). | His "mm-hm" or laugh is treated as an interruption: the reply is hard-cut, the queue cleared, the final becomes a turn, and `M/engagement.py: move_for` zeroes the liveliness level (`WHY_BARGE_IN`). The most positive listener signal is scored as the most negative. |
| Repair | A cut reply is truncated in the recent messages with `history.py: CUT_NOTE`. A continuation within 12 s merges (`turn_route.py: MERGE_WINDOW_S`). No resume. | The stop is `SpeakerBuffer.clear()`. Once a reply is audible, a mid-thought pause of his becomes two turns and a cut reply. In the older sealed region a cut reply is stored whole, so the robot later reads lines he never heard as said. |
| Initiative, topics | Unasked speech goes: opening, gate (`moment.py: Gate.price`), prefix warm, a separate Tier A "speak first" turn (`l4.py: WORDS_FRAME`) held whole until its end (`turn/gates.py: RemarkHold`), TTS. Inside a talk the earliest spoken opening is `rows.py: PAUSE_AFTER_SPEECH_S = 5.0` after the reply's audio, and only when the level is raised (`engagement.lull_open`). | He answers 3.4 to 4.6 s after the audio; the lull opens at 5.0 s and needs seconds more. The path cannot reach him before he speaks. The his-turn damper (`W_HIS_TURN = 22` fading over 120 s) prices everything under 26 out for the first seconds at level 0. |
| Pacing, length | Prose only: `prompts/AGENTS.md` ("one plain sentence ... then stop"; one more sentence when "lively"). `engine.py: DEFAULT_MAX_TOKENS = 512` on every turn. No code bound. | Replies run 2.65 to 3.8 sentences on the bench against a one-sentence rule (results 633). The same prompt sent twice differs in substance 29 times in 30, and in whether it asks him anything 17 times in 30 (results 708). The rulebook does not control shape. |
| Prosody | One TTS request per clause, text given whole, no earlier text or audio as context (`gateway_voice/tts.py`; `deploy/tts-qwen3-vc/run_server.py`, `non_streaming_mode=True`, one model lock). `EmotionSpan` sets `instruct` per clause. | Each clause is voiced as if it were the only one. 47 percent of first clauses are three words or fewer, and a short clause is all onset (decision 313). Rate and energy do not follow the talk. |
| Memory in the exchange | Up to 16 recent lines as real messages, older turns as a sealed transcript, 160 tokens of recall, a `Just noticed` line. | The prompt carries no state of the talk: time since his last turn, tempo, what the robot has asked and not had answered. The agent that read `B/context/` found only the clock, the lively clause and `CUT_NOTE`. |

## 2. Root limits

1. **Silence thresholds stand in for a model of the floor.** Who holds the floor is decided by constants spread over six modules: 0.128 s (speculate), 0.5 s (commit), 0.4 s (barge), 2.5 s (barge cooldown), 5.0 s (pause opening), 10 s (reply window for an act), 12 s (merge), 25 s (`ENDED_QUIET_S`), 94.3 s (`addressing.py: REPLY_WINDOW_S`), 120 s (his-turn fade). Each was tuned alone. Miscuts, backchannels read as barges, and the late lull are one fault seen three times.

2. **Initiative lives outside the conversation.** The decider is asked only at openings, and inside a talk the only spoken opening comes later than his own reply. In-reply volunteering is licensed by three prose clauses that bypass the decider: the lively clause (`engagement.LIVELY_AT = 0.5`, sealed in `AGENTS.md` and `context/blocks.py: ON_MY_MIND_INSTRUCTION`), the hint suffix (`M/reach_out.py: SUFFIX`, five conditions), and the on-subject held item (`assembly.py`, `render_on_my_mind_on_turn`). So "one part decides" does not hold where conversation happens, and the instructions there are mostly suppressive ("background, not something to say"; "ask a question only when you need the answer").

3. **Weak control over the reply.** The sealed identity text is about 54 KB (AGENTS.md 27.7 KB, TOOLS.md 22.2 KB), and the paragraph that governs how it talks is a few hundred tokens of it. By code the reply sends no sampling fields (`turn/sampling.py`), so it decodes at the checkpoint's thinking-mode defaults (temperature 1.0, top_p 0.95) with thinking off. Downstream filters (`think_filter.py`, `echo.py`, `RemarkHold`) repair what the prompt does not prevent. Every lever that works through tail text inherits that noise.

4. **Text is final long before it is heard, and nothing is prepared in the gap.** Text piles up a median 3.3 s ahead of the voice (results 587). Tier A is idle for most of each reply's playback and all of his speech. The follow-up starts its work after the audio and loses the race for a structural reason.

5. **Every in-conversation judgement is either arithmetic or a large-model call on a shared GPU.** A Tier B check takes about 0.8 to 1.2 s and shares gx10-2 with the voice (first byte 892 ms against 587 with a call in flight, `tier_b_yield.py`). So "is he done", "was that a backchannel" and "is this worth adding" are answered by regex or after the fact.

## 3. Proposals, ranked by expected effect on how it feels

### P1. The reply carries the next move, and the gate decides it at the commit

**Mechanism.** At the speculative submit and again at the commit, run the gate's own arithmetic, with no model call, over three candidates: (a) agenda items on his subject, by the matcher `assembly.py` already runs; (b) the strongest open question for him; (c) a hand-back: one question about what he just said. The rung is new ("in-turn move"), suggested cost 2.0. It pays no his-turn damper, since his turn is the invitation. It pays what the robot has lately said and asked: each in-reply question leaves a pressure (suggest 4.0, halving in 120 s, faster once he answers with content), so a run of questions prices itself out with no counter. A hand-back is worth about 6 when his turn has content by `engagement.contentful` and is no command. The verdict becomes one protected tail line: "After answering, ask him one thing about X", or "After answering, bring this in: <the item's line to him>", or nothing.

**Replaces.** The three licences in root limit 2 and the lively exception text. The level stays an input (`bar_factor`). The raise is booked as today (`W_SAID`, subject pressure, the 0.25 spend).

**Timing.** The move is inside the reply's own audio, so the 3.4 to 4.6 s race does not arise.

**Cost.** No model call. 20 to 50 uncached tail tokens, under 25 ms at 0.47 ms a token. The line becomes an adoption input (`speculation.KEY_FIELDS`), so it must be computed from state alone or adoption falls.

**Risks.** Replies grow again (decision 294): the move takes the place of the "one more sentence". Mundane or repeated raises inside replies (305, brief 716): candidates come only from items that carry a line to him (697 B) and pay subject pressure. The model may ignore the line (708); see P2.

**Measure.** Share of replies that carry a move; his next turn after one, which `engagement` already labels (`CTX_FOLLOW_UP` rise or miss); his turns per exchange; reply words (34/67 median/p90 today).

**First step.** A bench of 60 of his turns, today's prompt against a hand-written move line, five samples each, scored on compliance and length. No gate work until it shows the line is obeyed.

### P2. Rewrite what the reply model is shown, and set how it is sampled

**Mechanism.** (a) Cut `prompts/AGENTS.md` to what is true. It still describes memory files nobody writes, CLI flags (`--verbs`), `[proactive]` wakes "about every 15 minutes", `HEARTBEAT_OK`, group chats and a voice-id stack removed in June. It contradicts itself: one sentence against "tags very often, multiple per reply"; "ask a question only when you need the answer" against "engage (a real thought, a real question)". (b) Describe a conversational turn positively (answer, then at most the move the tail line names) and move per-turn shape into computed tail lines: P1's move, and a stance line (his turn was a question, a statement or a short answer; quick or slow, from `engagement.tempo_factor`). (c) Send sampling explicitly and test the model card's non-thinking values (0.7 / 0.8, `sampling.CARD_NON_THINKING`) against the default. Results 94 tested sampling as a style lever only; the question now is variance and the planning-head rate (23 of 300, results 701). (d) Store a cut reply in the sealed region as what was played.

**Cost.** One re-seal. The prefix shrinks by an estimated 3,000 to 5,000 tokens, which shortens a cold prefill by about 2 s and leaves cache blocks for the inner voice (decision 264).

**Risks.** Removing text changes tool behaviour: in results 94 a style block lost the tool call on 2 of 4 slow-tool prompts, so tool turns are in the bench. A lower temperature may flatten the character; his ear decides.

**Measure.** Resend variance by 708's rule, planning-head rate on 701's set, tool validity, words per reply.

**First step.** 30 of his turns, five resends each, at two sampling settings. One hour of Tier A at priority 2, nothing live.

### P3. A turn-end vote and a silence window that moves with it

**Mechanism.** Fill the existing `EouVote` slot (`turn_end.py`, path 2, `EOU_GRACE_S`). First vote: text completeness of the latest partial by rule (ends on a conjunction, preposition, filler or article reads incomplete). Second, if the first earns it: a small audio end-of-turn model on CPU, or one closed question to the decision engine at the 0.128 s pause. Policy: complete with confidence commits at about 0.25 to 0.3 s; undecided stays 0.5 s; incomplete waits 0.9 to 1.2 s, under `TURN_MAX_SILENCE_S`. The speculative start already runs from 0.128 s, so an earlier commit is an earlier reply.

**Cost.** Rules: none. An audio model: tens of ms of CPU per evaluation by its authors' figures, unmeasured on gx10-1's uneven cores (invariant 13).

**Effect, estimated.** 0.2 to 0.25 s sooner on turns that end cleanly, and fewer cuts into a hesitation. The only measured miscut rate is 9.8 percent as a floor at 0.35 s; none exists at 0.5 s.

**Risks.** An early commit clips a trailing word, the fault that moved 0.35 to 0.5 on 2026-09-24. Far-field audio and his speech habits may not match public models.

**Measure, and first step.** An offline replay over stored utterance clips with the predicate of `bench/83` (still voiced in the 0.5 s after the commit): miscut rate and median time to commit per policy, rules only. Live afterwards: merges per week (`turn_route`) and adoption share.

### P4. The second beat: prepare a continuation while the reply plays

**Mechanism.** When the reply's text is final (`engine._exchange_done`) and the gate holds a move that did not go into the reply, or the check found a correction or addition, start one Tier A request at once: the same prompt plus the reply as the assistant message and a short directive. That is a continuation on a warm prefix, about 250 ms to first token and 1.5 to 2 s for two sentences. Its speakability checks (`l4.check_run`) run on finished text while the reply still plays. Clause 0 is pre-synthesised when the voice queue drains, as `presynth.py` already does for corrections. At the audio's end the gate releases it against a yield term in place of the fixed 5 s: a cost high at the end of the audio and halving about every 0.5 s (suggest 12), so a correction (11) clears near 0.5 s, an addition (9) near 0.8 s, a topic (7) near 1.3 s. His onset withdraws it (`Afterthought.on_onset` exists). This is a fade of the same form as `W_HIS_TURN`.

**Replaces.** The addition's chain (Tier B check, agenda item, tick, warm, words turn, hold, TTS) and `TOPIC_TURN_FRAME`'s "On another subject" in a lively talk. The Tier B check stays for corrections and undone acts. The quiet-room path is untouched.

**Cost.** One Tier A call per reply, only when the gate holds something, at ambient priority and aborted by his onset. No new prefix.

**Risks.** It speaks into the gap he was about to use, and replies feel long again. Guards: it runs only when the reply carried no move; `REPLY_SLOPE` applies; each volunteered line spends 0.25 of the level. This challenges a written rule ("a pause is his to fill first", `moment.py: _offered_at`) for the first second after its own reply, and it needs his word.

**Measure.** Ready time against audio end (target at or before it), released or withdrawn, his next turn's move.

**First step.** A bench on 40 recorded exchanges that starts generation at the text's end and reports when the words and clause 0 would have been ready.

### P5. Tell a backchannel from an interruption, and yield softly

**Mechanism.** Two stages. At the onset the body pauses playback and keeps its buffer. When words arrive: a final of one or two words all in `engagement.ACKNOWLEDGEMENTS`, or no words within about 0.8 s, resumes and submits no turn; three words, content, or "stop", "wait", "no" cuts as today. A resumed backchannel raises the level a little. `spoken_chars` is taken from the body's playback position, which the `playback` frame already carries; today it credits clauses sent, up to about 2 s ahead of what he heard.

**Where.** A third verdict (hold) in `gateway_voice/gates.py`, `session._on_barge_in`, pause and resume in `body/src/body/shell/audio.py`, `engagement.move_for`. A body release.

**Risks.** A pause then a resume can sound like a fault. "Yeah" sometimes means "yes, stop". Later multi-person use: a second voice would pause speech where today it cuts it; the name gate that would address this is inert (`_gate_name`: `faces` is never filled).

**Measure, and first step.** One read: of the roughly 120 barges a week (results 708), how many were followed by a final of one or two acknowledgement words. Under one in ten, this drops to the bottom.

### P6. Show listening with the body

**Mechanism.** Wordless listener feedback: an antenna lift at his onset, a small nod at a mid-turn pause that P3's vote reads as incomplete, a nod at the commit. `ListeningVoice`, `NodVoice` and `nod_acknowledge` exist in `body/src/body/motion/manager.py`; the sub-reader found nothing that calls them from the brain. Each nod leaves a short pressure on the next (halving in about 10 s). No voice, so no echo risk and no clash with decision 313.

**Cost.** No GPU. A body release and one frame type.

**Risks.** Motor noise in the microphones while he speaks; a nod at a pause he meant as the end looks like declining to answer.

**Measure.** His eye and ear; barge and transcript error counts unchanged.

**First step.** The antenna lift on `speech_onset` alone.

### P7. Alternative architecture: a floor manager that owns timing while the large model owns words

**The design.** One pure state machine for the floor: his, his pause, gap to me, mine, mine yielding, gap after mine, open, idle. Inputs: VAD frames, partials, the turn-end vote, playback position, the level. Outputs: the commit, the speculative start, the listening cue, hold, cut or resume, the release of a prepared beat, and opening rows for the gate. It replaces `PauseWatch`, the deciding role of the barge table (its gates stay as votes), `scene.pause_openings` and `afterthought.exchange_closed`, and it gives every constant in root limit 1 one home. P3 to P6 are its transitions built one at a time.

**Can a small fast model own short reactions?** I do not think so on this hardware and by these rules. Tier B answers a short JSON in 0.77 s median on the voice's GPU. The decision engine answers in 250 ms and writes no text. A third model writing one-to-three-word reactions would be a second speaker, voiced in clips of the length the cloned voice handles worst (decision 313), behind a 0.46 s first byte. The fast lane should own timing and wordless reactions.

**Full-duplex speech models.** Open ones exist at 7 to 11 B parameters, with barge yields near 0.5 s by their authors' own figures. None can carry a 24,000-token sealed persona, the tool registry, the cloned voice with tags at exact audio offsets, or the store's rule that only heard speech counts as said, and one would compete for memory with Tier A or Tier B. Worth another look at the Qwen4 migration.

**Cost and risk.** CPU only. The risk is the refactor across `session.py` (5,400 lines), `scene.py` and `moment.py`.

**Measure.** One histogram of floor transfers (his end to its start, its end to his start, overlaps) from existing marks.

**First step.** The machine as a replay-only module over recorded rows, its transitions compared with what the live code did.

### P8. Remove and simplify

| Remove or merge | Evidence | Effect |
|---|---|---|
| Stale sections of `AGENTS.md` | P2 | Shorter prefix, fewer contradictions |
| Three in-reply licences into the gate | P1 | One decider in fact |
| The `question` kind of the after-reply check | Judged on every checked reply, never spoken (`afterthought.LIVE_KINDS`) | A shorter Tier B answer; its use moves to P1's hand-back |
| The speaking damper and the router-only dampers of `M/gate.py` | 708: unreachable, zero records; used only by `route.resolve` per the sub-reader | Fewer terms on a price row |
| `NoHallucinationFilter`, the inert name gate, sfx banks with no caller (`clobber`, `reject`, `face_lock`), `L4_THOUGHT` | Stubs and uncalled code | Less to read; P3 fills `NoLearnedEou` |
| Background Tier B passes during an open, lively talk (replay, loom, reverie, `l4.interpret` where on) | Each call in flight at clause 0 is aborted and re-issued; replay "almost always finds nothing" (README) | Price them with the conversing damper while the level is raised, in place of abort and re-issue. Gain unmeasured: compare voice first byte on turns with and without a Tier B call started in the 5 s before |

Rank eighth for feel, first for cost.

## 4. What I would not do

- **Lower the gate's costs or dampers again to make it talk more.** Rung 4 went from 8 to 5 this week (33 to 54 remarks on 96 occasions). The route those remarks take opens 5 s late, and in the lull bench half of its lines failed as speech (results 632: third person, narration, thinking aloud). More passes through it yield more mundane and mistimed lines, which decisions 305 and 314 and brief 716 are already about.
- **Add spoken fillers, canned openers, or a second model for the first words.** He declined pre-recorded openers (271) and a second-model tag pick (266); short clips are where the voice is least itself (313); a filler adds speech that says nothing.
- **Add another Tier B judge on the reply path**, such as a fifth after-reply kind for "carry on". It costs about a second on the voice's GPU and answers a question the gate can price in microseconds.

## 5. Order of work, first two weeks

1. Three reads and benches that touch nothing live: the acknowledgement share of barges (P5), resend variance at two sampling settings (P2), the offline turn-end replay (P3).
2. The `AGENTS.md` cut with a bench that includes tool turns; one re-seal (P2 a, b).
3. The move-line bench with hand-written lines (P1).
4. Build P1: the in-turn rung, the tail line, the three licences removed. Live at its restart.
5. P3's text-completeness vote, if the replay is clean.
6. The ready-time bench for P4; build it if P1 leaves moves unsaid and he agrees to the first-second rule.
7. P5 or P6, as the read in step 1 ranks them. P7's replay module as time allows; P8's deletions ride with each landing.

## 6. What I could not verify

**Read myself:** `README.md` to line 730; `personality.md` sections 1, 3.1, 3.3 to 3.5, part of 3.6, and the audit table; decisions 262 to 315; the newest block of `CURRENT.md`; results 708 (review branch), 660, 633, 632, 587 and the head of 664; `turn_end.py`, `floor.py`, the constants and gate table of `gateway_voice/gates.py`, `speculate.py`, the header of `presynth.py`; the header and constants of `afterthought.py`; `l4.py` lines 520 to 700; `engagement.py` header and `move_for`; `scene.py` pause code; the lively and held-item code in `assembly.py` and `blocks.py`; `sampling.py`; `RemarkHold`; `AGENTS.md`, `SOUL.md`; the outline of `run_server.py`.

**Taken from three sub-readers and not re-read:** addressing's rules and the 94.3 s window; the history tail constants and the claim that the sealed region keeps a cut reply whole; the subject matcher being word overlap; the submit doors; the TTS client's request shape; the think filter's hold sizes; the damper table; the step list from decision to sound; "no caller" for the listening and nod voices; the absence of timing state in the prompt.

**Inferred:** the miscut sequence (a pause, the reply starts, he resumes, a barge, two turns) was read from frame order by a sub-reader and not traced at runtime. That in-reply volunteering bypasses the decider is my reading of three code paths; no document says so.

**Not read:** any `.env`. Unknown live values: the `BRAIN_TURN_*` sampling knobs (I assume unset), `BRAIN_GAZE_POLICY`, `BRAIN_SOCIAL_INTERPRET`, the first-cut ceiling. Results 700, 711 and 714 were read only through the decision log and `CURRENT.md`. `B/mind_loop/` and most of `B/context/` were not read by me.

**Guesses:** the token size of `AGENTS.md` and the saving from cutting it (bytes over four); P3's 0.2 to 0.25 s and the share of turns it reaches; P4's generation times and the yield term's weight and half-life; P1's cost of 2.0, question pressure of 4.0 and hand-back value of 6; every figure for outside models, which are their authors' own.

**Where docs and code disagree (the code wins):**

- The README says a conversation closes on "an unanswered line"; the reply window is `max(30.0, 94.344)` s.
- `turn/speculation.py`'s docstring reports adoption on 0 of 23; `CURRENT.md` reports 44 of 57 after 683.
- `pacing.py`'s docstring describes two requests; `DEFAULT_ONE_REQUEST` is true.
- `engagement.py`'s header says the level acts in one place; it has at least six readers.
- `CUT_NOTE` says "he heard only what you had said"; the count is clauses sent.
- `think_filter.py` says first audio is not later; a held head can run to 12 words or 160 characters, past the cutter's 8-word rule.
- The audit lists scene interpretation as LIVE; `l4.interpret` defaults off in `mind_loop/loop.py`.

**Outside sources** (searches carried no project text): the Smart Turn model cards (huggingface.co/pipecat-ai/smart-turn-v2), arXiv 2603.13379 (a hierarchical end-of-turn model), Voice Activity Projection (github.com/ErikEkstedt/VoiceActivityProjection; arXiv 2401.04868), F-Actor (arXiv 2601.11329), FLM-Audio (arXiv 2509.02521), and the Qwen3-TTS report (arXiv 2601.15621), whose open package is said by a third-party guide to take text whole today.
