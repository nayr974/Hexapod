# Code map

The index from the [README](../README.md)'s sections to the code: source paths, identifiers, constants, row and event names, environment flags and work-item numbers, kept apart so the README stays an overview.

The architecture of record is [docs/architecture/personality.md](architecture/personality.md), whose audit table ([section 14](architecture/personality.md#14-the-audit-what-runs-today)) holds each system's status.

## What it does

Nothing was moved out of this section.

## The whole robot

Nothing was moved out of this section.

## Machines, processes and ports

| What | Where | Value or note | Work items |
|---|---|---|---|
| The model gateway's client | `brain/src/brain/gateway/gateway.py` | one `httpx` client per tier | |
| The store's unix-socket server | `brain/src/brain/store/server.py` | JSON lines, the same four calls as in process | |

## The models

| What | Where | Value or note | Work items |
|---|---|---|---|
| Second listen: Cohere Transcribe 2.0, weights and library pinned in the unit | `stt-second-pass-cohere.service` | | 883, decision 376 |
| Second listen: the clip's pre-roll | `hearing.pre_roll_s` | 0.65 s before speech onset | decision 346 |
| Second listen: the first listen's head kept when the second dropped it | | | 746 |
| Second listen: a transcript outside the Latin script refused | | | 710 |
| The voice: reference re-ordered so the prompt ends on a mid-phrase comma | `deploy/tts-qwen3-vc/voice.wav` | 9.7 s reference clip | 714 |
| The voice: weight precision | `TTS_PRECISION` | int8; bf16 the way back | 748 |
| The voice: suppress mask made in two writes | | | 747 |
| The voice: reference context for a clause's first chunks | `TTS_REF_CONTEXT_FRAMES` | the reference's last 50 codec frames | 704b step 1 |
| Embeddings for recall | `brain/src/brain/gateway/embed.py` | ONNX Runtime on CPU | |
| Runtime choice for the detector models | `perception/src/perception/onnx_runtimes.py` | TensorRT, else ONNX Runtime CUDA, else CPU | |
| Object detector's class list | `ObjectDetector.set_vocabulary` | up to 160 names | |

## One spoken turn

| What | Where | Value or note | Work items |
|---|---|---|---|
| The rule that lets the streaming text stand on a brief utterance | `hearing.first_stands_under_s` | set to 0 | 782 |
| A streaming head that only repeats the second listen's opening is not kept | | | 788 |
| The streaming socket drops after speech was heard | `first_pass_lost` | the turn waits for the second listen and settles on it | 800 |
| The filter every line that reaches him passes | `mind/words.py: words_for_him` | drops a line-start `SAY:`, the bracketed tags, a history label | 788, 792 |
| The other reading shown to the reply | `brain/src/brain/turn/readings.py` | one tail line beside his words | 779 |
| The sealed sentence on a misheard word | `mind/src/mind/common.py: MISHEARD_WORD_LINE` | | 775 |
| Second listen refused outside the Latin script | `brain/src/brain/gateway_voice/second_pass.py: SOURCE_NOT_LATIN` | counted on `/health.voice.second_pass_not_latin` | |
| Addressed or overheard: the state machine | `brain/src/brain/social/addressing.py` | no model call | |
| His console unmute as graded evidence | `hearing.unmute_half_life_s` | 30 s half-life | 801 |
| Doubt from a line off the robot's subject | | | 843c |
| The reply rules a line not for it (`not_for_me`) | | speaks nothing, returns to overhearing | 904, decision 383 |
| The streamed reply, cut into clauses | `brain/src/brain/turn/engine.py` | | |
| A reply held for a reconnecting voice socket | `gateway_voice/driven.py` | `reply.lost` when it cannot be handed over | 893 |
| The fold: a lookup landing mid-reply | | the first request cut at its first sentence, a second continues | 645 |
| The second lap shown the words already spoken | `turn/echo.py` | | 909 |
| The thinking filter | `brain/src/brain/turn/think_filter.py` | | |
| Thinking filter: a head that names the robot's own machinery | `machinery_head`, `his_why` | dropped unless his turn asked about its workings | |
| Thinking filter: the rest read as suspect after a dropped head | `suspect_dirty` | | |
| Thinking filter: a head decided on its prefix however the stream splits | `tests/rules/test_a_head_is_decided_on_its_prefix_however_the_reply_splits.py` | | |
| The read-back guard | `brain/src/brain/turn/echo.py: ReadBackGuard` | | |
| Read-back guard: the row per drop | `read_back_dropped` | | 692 |
| The echo guard | `brain/src/brain/turn/echo.py: EchoGuard` | | |

## The prompt

| What | Where | Value or note | Work items |
|---|---|---|---|
| Prompt assembly in one fixed order | `brain/src/brain/context/assembly.py` | | |
| Identity files loaded in a fixed order | `brain/src/brain/context/bootstrap.py` | | |
| Reply length set by sealed lines | `prompts/AGENTS.md` | | 709 |
| The answer after a lookup is not yet shorter | | 24 words median, 78 at p90 on 40 tool turns | decision 297 |
| The on-my-mind instruction | `brain/src/brain/context/blocks.py: ON_MY_MIND_INSTRUCTION` | | |
| The daily prelude | `brain/src/brain/context/prelude.py` | rebuilt at the 04:00 day boundary | |
| Re-seal of what is on its mind | `brain/src/brain/context/mind_reseal.py` | only when its text changed, at most every 15 minutes | |
| History and its running summary | `brain/src/brain/context/history.py` | | |
| The tail's budget | `brain/src/brain/context/blocks.py` | 500 tokens | |
| A page's short form with the robot's own view in the tail | | | 866 |
| An ask's standing text, kept notes and his last words in the tail | | | 888 |
| Tail slots paid for by widening the budget, whole or not at all | | | 876, 877 |

## The store and recall

| What | Where | Value or note | Work items |
|---|---|---|---|
| The store's schema | `brain/src/brain/store/schema.sql` | | |
| A superseded fragment is not counted as his words | `brain/src/brain/row_keys.py: is_his_words` | | |
| Recall legs under the 0.4 s budget | `brain/src/brain/context/recall.py` | | |
| Warm memory: pages, facts and marked moments as one numpy matrix | `brain/src/brain/context/warm_memory.py` | vectors kept in `memory_vectors` | 799b, 799 |
| `recall_memory` searches his own words on the live session first | `brain/src/brain/tools/memory.py` | no deadline | 715 |
| A position (the robot's own view on a subject) | `mind/src/mind/position.py`, `brain/src/brain/mind_loop/position_pass.py` | | |
| A position formed and tested reasoned as itself | | two Tier A calls | 865 |
| A page that is mostly what he told it forms no view | | | 863 |
| A tested view rides the reply in a short form | | | 866 |
| A view changes only by a revision that cites its call | | | O2 |
| A view told once when formed or changed | | | 867 |
| A re-weigh takes its new sources three to a call | | | 907 |
| Topic pages and their cards | `mind/src/mind/pages.py`, `page_cards.py` | | |
| The primary person's page restricted to facts about him | `HIS_PAGE_KINDS` | | 738 |
| A page started by day gets its first card that day | | digested first when it is already long | 869, 871 |
| What the robot reads filed to a page by meaning | `brain/src/brain/context/page_reads.py` | | 863b2, 864 |
| Page vectors propose links between pages | `brain/src/brain/context/page_vectors.py` | | |

## Tools

| What | Where | Value or note | Work items |
|---|---|---|---|
| The tool registry | `brain/src/brain/tools/registry.py` | at most eight iterations a turn | |
| `forget_fact` takes back a fact or one of its own questions by key | | archived as retracted, nothing deleted | 790 |
| `task`: what is the robot's own and what needs his asking | | | 677, 770 |
| `rest` refused in code on an arrival or presence turn | | | 718 |
| `think_over` | | | 859 |
| `start_project` | | his words must occur in his turn | 915 |
| `mute_microphone`, `go_quiet` | | each quotes the words of his it acts on | 882, 886 |
| `not_for_me` | | | 904 |
| Inline tags fired at their character offset in the audio | `gateway_voice/anchors.py` | | |

## How response time is minimised

| What | Where | Value or note | Work items |
|---|---|---|---|
| Endpointing: the VAD's silence hold | `BRAIN_VOICE_MIN_SILENCE_S` | 0.5, i.e. 512 ms | |
| Endpointing | `brain/src/brain/gateway_voice/turn_end.py`, `vad.py`, `second_pass.py` | | |
| Admission | `brain/src/brain/social/addressing.py` | | |
| Acknowledgement | `brain/src/brain/body/sfx.py` | | |
| Sealed prefix: the soul may change by one sentence at night | | | 686 |
| Sealed prefix: the warm's hold | `hold()` | counts his session only | |
| Sealed prefix: a warm starts when a reply's row lands | | once per reply | 900, 900b |
| Sealed prefix | `brain/src/brain/context/assembly.py`, `align.py`, `warm_loop.py` | | |
| Thinking off | `brain/src/brain/gateway/gateway.py` | | |
| Recall deadline: the commit-to-submit mark | `commit_to_submit` | legs for recall, invited reads, the embed and the build | |
| Recall deadline | `brain/src/brain/context/recall.py`, `history.py`, `turn/engine.py` | 0.4 s | |
| First-clause hold: the reply written in one request | `BRAIN_FIRST_CLAUSE_ONE_REQUEST` | on | |
| First-clause hold: no minimum length | `BRAIN_FIRST_CLAUSE_MIN_S=0` | since 2026-11-28 | |
| First-clause hold: the older shape, with the switch off | `BRAIN_FIRST_CLAUSE_CONTINUE_EVERY` | | |
| First-clause hold | `brain/src/brain/turn/pacing.py`, `brain/src/brain/gateway_voice/tts.py` | | |
| His voice cancels background work: the deferrable scope | `deferrable()` | | |
| His voice cancels background work | `brain/src/brain/gateway/deferrable.py`, `brain/src/brain/speech_onset.py` | | |
| Clip 0 from its onset: the head-trim switch | `BRAIN_CLAUSE_TRIM_HEAD=1`, `restart_ordered.py --switch` | live since 2026-11-28; read from the running child | |
| Clip 0 from its onset: measured head trim on the live voice | `head_trim_ms` | 0, 0, 390, 450, 640 | |
| Clip 0 from its onset: the bed rule | `BRAIN_CLAUSE_TRIM_BED` | | 662d |
| Clip 0 from its onset | `brain/src/brain/gateway_voice/tts.py`, `marks.py` | | |
| Padded reference | `deploy/tts-qwen3-vc/`, `docs/results/674-voice-onset.md` | reference clip plus 0.3 s of zeros | |
| Dry cushion: the switch | `BRAIN_VOICE_DRY_CUSHION` | | |
| Dry cushion: the measured interval to the next chunk | `RECENT_GAPS`, `BURST_FRACTION` | the slowest of the clause's last four gaps, bursts left out | |
| Dry cushion: every clause's head trimmed by the bed rule | `BRAIN_CLAUSE_TRIM_HEAD_ALL` | | |
| Dry cushion: a trimmed first piece waits for the next engine chunk | `BRAIN_VOICE_TRIM_WAITS_NEXT`, `hold_for_next`, `BRAIN_VOICE_CUSHION_FIRST_CHUNK` | with the first off, the last one's estimate holds the first piece | |
| Dry cushion | `brain/src/brain/gateway_voice/cushion.py`, `tts.py` | in-clause dries from 0.92 a reply to none on the first 11 replies | 694 |
| Speculative start: lines that differ only by elapsed time | `speculation.VOLATILE` | the clock, ages in seconds | |
| Speculative start: warm memory in the first request's tail | | | 799 |
| Speculative start: the pause makes the commit's own memory lookup | | | 901, 910 |
| Speculative start | `brain/src/brain/turn/engine.py` (`RunEngine.speculate`), `BRAIN_VOICE_SPECULATE` | 0.128 s into a pause | |
| The second model yields: the judgement re-issued at clause 0's last chunk | `BRAIN_VOICE_YIELD_TO_LAST_CHUNK`, `YIELD_LAST_MAX_S` | bound 8 s | |
| The second model yields: consumers of a finished exchange | `exchange_done` | start at the reply's last voice chunk | |
| The second model yields to the voice | `brain/src/brain/gateway_voice/tier_b_yield.py`, `BRAIN_VOICE_TIER_B_YIELD` | | |
| The voice's static cache | `deploy/gx10-2/tts-qwen3-vc.service` | `--max-seq-len 1024` | 704 |
| Early lookups | `brain/src/brain/turn/late_context.py` | | |
| Nothing slow on a hot path: store reads on worker threads, read connections warmed at boot | | | 793 |
| Nothing slow on a hot path: the loop-hold watch and the stack watchdog | `brain/src/brain/loop_watch.py` | holds of 200 ms or more; stacks at 1 s | 796 |
| Nothing slow on a hot path: the ticks' vector arithmetic on threads | | | 796, 798 |
| Nothing slow on a hot path: one ordered writer thread; `/health` read off the loop | | | 798b |
| Nothing slow on a hot path: hold lines name the frames that held the loop | | | 885 |
| Nothing slow on a hot path: the agenda's grounds read once, off the loop | | as first built they froze it for 143 s on 2026-12-08 | 906 |
| Nothing slow on a hot path: the warm's build, the subconscious pass's reads and the agenda loads moved to workers | | | 905, 908 |
| Nothing slow on a hot path: the store's per-thread record of rows set released at the next write | | | 885c |
| Nothing slow on a hot path | `perception/src/perception/tick.py`, `brain/src/brain/loop_watch.py` | | |
| Nothing slow on a hot path: a cancelled call gives its connection back; pools on `/health` | | | 891 |
| Measured: the pre-synthesis | | adopted on about 1 turn in 5 | 663 |
| Measured: the 11 replies once a trimmed chunk waits for the next piece | | 975 ms | 694 |

## Perception

| What | Where | Value or note | Work items |
|---|---|---|---|
| Perception | `perception/src/perception/` | | |
| The tick | `tick.py` | | |
| Face detection | `detect_faces.py` | | |
| Face embedding | `embed_faces.py` | | |
| Tracking | `track.py` | | |
| Object detection | `detect_objects.py` | | |
| The room record | `room.py` | writes `room_now` | |
| Naming a face against the gallery | `gallery.py` | cosine 0.4 or better against the mean of its top 3 matches | |
| Strangers keyed on embeddings | `persons.py` | | |
| Scene events | `sev.py` | | |
| The gist | `gist.py` | once a minute | |
| A gist cut short by an overheard voice is made again at once | | | 897 |
| Gaze targets | `gaze.py` | | |

## The social layer and the one decider

| What | Where | Value or note | Work items |
|---|---|---|---|
| The social scene | `brain/src/brain/social/scene.py` | | |
| The agenda | `mind/src/mind/agenda.py` | | |
| Items grounded only in the talk in progress | `mind/src/mind/talk_items.py` | | 887 |
| Overheard talk weighs against speaking first | `brain/src/brain/social/overheard_talk.py` | halved each `social.overheard_half_life_s` (60 s) | 898, decision 381 |
| The decision | `mind/src/mind/gate.py`, `brain/src/brain/social/moment.py` | | |
| Words at the top rungs | `brain/src/brain/social/l4.py` | | |
| An answer with no choice is never spoken and never asked again | | | 897 |
| Welcome | `mind/src/mind/receptivity.py` | learned per person each night | |
| How lively the talk is | `mind/src/mind/engagement.py` | `state.mind.engagement`, 0 to 1 per speaker | |
| Engagement: a turn that comes quickly | `TEMPO_QUICK` | up to x1.5 | |
| Engagement: a turn he starts unprompted | `UNPROMPTED` | x1.5 | |
| Engagement: a miss | `MISS_SHARE` | takes 0.6 of it | |
| Engagement: a line the robot volunteers | `SPEND_SHARE` | spends 0.25 of it | |
| Engagement: quiet | `HALF_LIFE_S` | halves every 180 s | |
| Engagement at the gate | `bar_factor`, `his_turn_factor` | floor x (1 - 0.5 x level); his-turn damper x (1 - level) | |
| The pause after its reply as an occasion; a topic turned to there | `social.topic_turn`, `moment.py: LULL_KEY`, `engagement.lull_open` | | 723 |
| Following the talk | `brain/src/brain/social/thread_note.py`, `react.py`, `brain/src/brain/turn/late_context.py` | `state.social.thread` | 750, 751, 755, 756 |
| Tier B while the voice synthesises | `voice.tier_b` | `share`, or `hold` | 749 |
| A follow-up after a reply | `brain/src/brain/turn/afterthought.py` | one Tier B check at the reply's last voice chunk | |
| Follow-up: values by kind | `VALUE_BY_KIND` | correction 11.0, addition 9.0 | |
| Follow-up: the kinds that are offered | `LIVE_KINDS` | a question is recorded and never spoken | |
| Follow-up: offered on the exchange's own state | `exchange_closed` | | |
| Follow-up: an addition that restates his turn | `restates_him` | dropped | |
| Follow-up: an addition's floor after a long reply | `REPLY_SLOPE`, `REPLY_MEDIAN_S` | 2.7 for each second past 11.6 s | |
| Follow-up: a refusal names the door that shut | `brain/src/brain/social/submit.py` | `his_turn`, `speaking` | |
| Follow-up: a correction of the reply just spoken under a mute | `moment.py: corrects_its_own_reply` | skips the mute and post-unmute dampers | |
| Follow-up: landed and unproven | | | 693, 693b, 693c |
| The decision engine's one live question | `brain/src/brain/decision/` | | |

## The mind between turns

| What | Where | Value or note | Work items |
|---|---|---|---|
| Goals | `mind/src/mind/goals.py` | | |
| Curiosities and interests | `curiosity.py`, `interests.py` | | |
| Intentions, reminders and timers | `intentions.py` | | |
| Rituals | `rituals.py` | | |
| His voice outranks background work | `brain/src/brain/gateway/deferrable.py` | | |
| Reflective sources | `mind/src/mind/common.py: REFLECTIVE_SOURCES` | | |

### The inner voice

| What | Where | Value or note | Work items |
|---|---|---|---|
| The inner voice (the inner life in the code) | `brain/src/brain/mind_loop/inner_life.py` | | |
| The mull's rung | `brain/src/brain/social/rows.py: RUNG_MULL = 6` | rung 6 | |
| The inner voice's tick | `POLL_S = 60` | 60 s | |
| Mull value: the stimulation need | `mind/src/mind/drives.py: VALUE_PER_RESTLESS = 16.0` | x 16.0 | |
| Mull value: each armed event not yet thought about | `drives.py: VALUE_PER_EVENT = 8.0` | + 8.0 | |
| Mull value: each held want | `inner_life.py: VALUE_PER_HELD = 12.0`, `HELD_RECOVER_S = 1800.0` | + 12.0; recovers over 1,800 s | |
| Mull: the cost it must clear | `brain/src/brain/social/moment.py: RUNG_COST` | 11.0 | |
| Armed events, in priority order | `inner_life.py: TRIGGERS` | | |
| Damper: his turn | `moment.py: W_HIS_TURN`, `HIS_TURN_FADE_S`, `Gate._his_turn_since` | 22.0 fading linearly to nothing over 120 s | |
| Damper: the mute | `POST_UNMUTE_DAMPER`, `POST_UNMUTE_HL_S` | 10.0 while it stands, then halving every 120 s from the unmute | |
| Damper: a run in flight or the robot speaking | `mind/src/mind/gate.py: W_CONVERSING` | 20.0 | |
| Damper: "be quiet" | `gate.py: W_TOLD_SILENT`, `TOLD_SILENT_HL_S` | 26.0 halving every 600 s | |
| Resting refuses the mull outright | `moment.py: Gate._refuse` | | |
| A mull put to the gate by itself on a tick with no opening | `moment.py: MULL_OCCASION_PREFIX` | | |
| A pass that ran discharges the need | `mind/src/mind/mood.py: discharge_engagement` | | |
| The states that discharge | `inner_life.py: DISCHARGING_STATES = ("FINAL", "SILENT")` | `FINAL`, `SILENT` | |
| What an afforded mull works on | `InnerLife._mull` | | |
| The hidden session | `brain/src/brain/mind_loop/deliver.py: PROPOSER_SESSION` | `reachy-iv` | |
| Earlier `IDEA` lines shown in its history | `brain/src/brain/context/history.py: idea_examples` | | |
| The observation's opening tag | `PRIVATE_TAG` | `[inner life; private; nobody is here to answer]` | |
| The grammar restated as the frame's last sentence | `FRAME_CLOSE` | | |
| The frame by trigger | `InnerLife._frame_for` | | |
| His spoken words marked machine-heard | `mind/src/mind/common.py: MACHINE_HEARD` | `(machine-heard)` | |
| Open questions about him shown to a pass | `QUESTIONS_SHOWN = 12` | up to 12 | |
| The camera look inside a pass | `EYES_TIER = "b"`, `EYES_W = 2.0`, `EYES_HL_S = 1800.0` | Tier B; 2.0; 1,800 s | |
| What its recent mulls left | `MULL_RECENT_N = 6`, `MULL_RECENT_S` | its last six mulls of the past six hours | |
| The run engine a pass shares with a reply | `RunEngine`, `brain/src/brain/app.py`, `turn/engine.py` | | |
| The pass's wire priority | `brain/src/brain/gateway/gateway.py: INNER_LIFE_WIRE_PRIORITY` | 2 | |
| Tools refused at the point where they would run | `brain/src/brain/tools/registry.py: refused_on_own_turn` | | |
| Tools a pass may run by exception | `registry.py: INNER_LIFE_WRITES` | `note_curiosity`, `remember_fact` | |
| The line that tells a pass which tools will be refused | `READ_ONLY_TURN_LINE` | | |
| The grammar and its application | `inner_life.py: frame`, `apply_effects` | | |
| `FEEL`: the emotion tags | `mood.EMOTION_TAGS` | | |
| `IDEA`: the words before the bar | `idea_parts` | | |
| `IDEA`: the moments it may name | `agenda.RAISE_MOMENTS` | else `any` | |
| `SELF`: the self-ledger | `mind/src/mind/selfhood.py` | | |
| `RESOLVE`: the source check | `resolve_source` | | |
| `THOUGHT`: length and age | `deliver.py: THOUGHT_MAX_CHARS`, `brain/src/brain/context/blocks.py: THOUGHT_MAX_AGE_S` | 160 characters; under 7,200 s old | |
| Bounds: the tool loop | `brain/src/brain/turn/engine.py: MAX_PASS_TOOL_ITERATIONS = 16`, `MAX_TOOL_ITERATIONS = 8` | 16 for a pass, 8 for a voice turn | |
| Bounds: the deadline when the room is quiet | `inner_life.py: PASS_TIMEOUT_RESEARCH_S` | 600 s | |
| Bounds: the deadline otherwise | `PASS_TIMEOUT_S = 120.0` | 120 s | |
| Bounds: what counts as a quiet room | `research_budget` | | |
| Bounds: output for a pass | `engine.py: PASS_MAX_TOKENS = 1024` | 1,024 tokens | |
| Bounds: output for a voice turn | `DEFAULT_MAX_TOKENS = 512`, `BRAIN_MAX_TOKENS` | 512 | |
| Bounds: the frame names the bound | `inner_life.py: room_line` | | |
| Bounds: the closing step | `RunEngine._close_pass`, `PASS_CLOSING_TOKENS` | 160 tokens, no tools | |
| Bounds: a cut closing step loses the line it ended inside | `deliver.py: cut_line` | | |
| Bounds: repeats of what a recent mull left | `MULL_REPEAT_OVERLAP = 0.8` | overlap of 0.8 or more | |
| The pass's deferrable scope | `deferrable.deferrable("inner_life pass", nested=True)` | | |
| The pass's web reads abort with it | `brain/src/brain/tools/web.py: deferrable_read` | | |

### The subconscious and the other reflective faculties

| What | Where | Value or note | Work items |
|---|---|---|---|
| Subconscious | `mind_loop/subconscious.py`, `prompts/subconscious.md` | | |
| Subconscious: thought length | `THOUGHT_WORDS` | at most 14 words | |
| Subconscious: changes taken per pass | `TAKE = 5` | the 5 most salient | |
| Subconscious: deadline | `DEADLINE_S = 3.0` | 3 s | |
| Exchange appraisal | `mind_loop/exchange_appraisal.py` | Tier B, 6 s, 80 tokens | |
| Answer judgement | `mind_loop/curiosity_answers.py` | Tier B, 8 s | |
| Answer judgement: the rows a voiced line asked | `mind/voiced.py` | booked there | |
| Loom | `mind/src/mind/loom.py` | its own pressure, 900 s | |
| Reverie | `mind/src/mind/reverie.py` | its own pressure, 1,500 s | |
| Replay | `mind/src/mind/replay.py` | its own pressure, 600 s | |
| Replay: mood residue | `RESIDUE_GAIN` | 0.15 of what was felt | |
| Preoccupation | `mind/src/mind/preoccupation.py` | its own pressure, 1,800 s | |
| Belief | `mind/src/mind/belief.py` | its own pressure, 900 s; weakened only by a tested miss | 713 |
| Prediction | `mind/src/mind/predict.py` | retired 2026-12-02 | 739 |
| Deliberation | `mind/src/mind/say.py`, `mind_loop/say.py` | pressure 1,800 s | |
| Relief | `mind/src/mind/relief.py` | pressure 600 s | |
| Faculty pacing by pressure | `mind/src/mind/residents.py: FACULTY_W`, `REFRACTORY_S` | the last pass leaves 2.0; it halves every interval (each module's `REFRACTORY_S`) | |
| The reflective faculties' jobs | `brain/src/brain/mind_loop/reflective.py` | the hold is checked on the line before each model call | |
| Habituation | `HABIT_STEP`, `HABIT_MAX` | 0.1 per empty pass, up to 1.0 | |
| A duplicate thought is filed | `DUP_WINDOW_S`, `DUP_OVERLAP` | overlap by half with one of the last 600 s | |
| A filed `feel` refreshes its episode | `mind/src/mind/mood.py: refresh_episode` | pushes nothing | |
| A thought close in meaning to one still held reinforces it | `REPEAT_BAR`, `REPEAT_HALF_LIFE_S` | 0.78; the hold halving every 1,800 s | 753 |
| A `feel` thought's mood cause | `subconscious.py: feel_cause`, `ACT_WORDS` | `<who>:<act>`, the act its first 4 content words | 703 B |
| The same thing seen again meets its own live trace | `same_thing` | | 703 B |
| An overheard row that is a piece of his own turn | `SAME_UTTERANCE_S` | within 30 s | |
| What overheard speech may make it do | `OVERHEARD_KINDS` | feel, wonder or mull | |
| What an unidentified person alone may make it do | `STRANGER_KINDS` | feel | |
| The `Just noticed` line: age | `NOTICED_MAX_AGE_S` | 600 s | |
| The `Just noticed` line: the pick | `brain/src/brain/context/blocks.py: pick_noticed` | spent once a reply has carried it | 720 |
| The camera's lines under one caution | `brain/src/brain/context/sighting.py` | a scene event only when confirmed or scored 0.6 or more | |
| The noticed line names its source | `NOTICED_SOURCE_PREFIX` | | |
| A notice that opens the gate at once | `mind/src/mind/attention.py: OPENING_STRENGTH = 7.0` | strength 7 or more, or any `connect` | |
| The line to him from loom, reverie and preoccupation | `mind/src/mind/residents.py: TO_HIM_LINE`, `TO_HIM_WORDS` | at most 14 words, or `NONE` | |
| A realisation about its machinery is kept as a row and never armed | | | 740 |
| Refusal of a line to him | `to_him_line` | | |
| Beats shown by who spoke | `render_beats` | | |
| Replay reads the newest turns from its cursor | | until 2026-12-02 it had read the oldest 200 and never ran | 738 |
| A scene interpretation, recorded and read by no decision | `brain/src/brain/social/l4.py: interpret` | Tier B | |
| The subconscious's switch | `ENABLED_DEFAULT = False`, `BRAIN_MIND_SUBCONSCIOUS` | off by default in code, switched on in the robot's environment | |

### Boredom

| What | Where | Value or note | Work items |
|---|---|---|---|
| The stimulation need's level | `mind/src/mind/drives.py: restless_level` | `restless` in `state.mind.drives`, 0 to 1 | |
| The restlessness ramp | `drives.py: RESTLESS_AFTER_MIN = 75.0`, `RESTLESS_FULL_MIN = 210.0` | 0 until 75 minutes, 1.0 at 210 | |
| The needs recomputed | `brain/src/brain/mind_loop/loop.py: DRIVES_S` | every 600 s | |
| Night minutes count for less | `BRAIN_REST_CIRCADIAN`, `common.py: REST_CIRCADIAN_CURVE` | on the rest scalar's night curve | |
| The activity picker's pressures | `brain/src/brain/mind_loop/activities.py: PRESSURES` | reading and music each 2.0 x the level | |
| The restless reach | `restless_reach` | | |
| Boredom and frustration in the mood | `mood.bored_frustration` | bored from 75 to 210 min, frustration from 210 to 420 | |
| Frustration at full | `mood.py: FRUST_FULL_MIN` | 420 min | |
| The pull on the valence baseline and arousal | `mood.py: BORED_V_PULL, BORED_A_RISE = -0.10, 0.06`, `FRUST_V_PULL, FRUST_A_RISE = -0.18, 0.18` | bored -0.10, 0.06; frustration -0.18, 0.18 | |
| Recent engagement moves the anchor to now | `mood.py: ENGAGE_FRESH_S`, `engaged_recently` | the last 1,500 s | |
| A goal's relief | `goals.py: STEP_RELIEF_TOTAL`, `COMPLETION_RELIEF` | steps by shares of 0.4, completion 0.6 | |
| The mood's two ramps held at zero at night | `BORED_NIGHT_FROM, BORED_NIGHT_TO = 21, 6` | 21:00 to 06:00 | |

### Curiosity

| What | Where | Value or note | Work items |
|---|---|---|---|
| A curiosity row | `mind/src/mind/curiosity.py`, `residents.py` | keyed `curiosity.<slug>`; row shape in `residents.py` | |
| A topic | `mind/src/mind/topics.py` | the same row with work attached | |
| An object label new to the room | `residents.py: VIEW_FORGOTTEN_S`, `label_held_before` | never held, or not for 30 days | |
| A page's display name | `mind/src/mind/page_cards.py: display_name` | | |
| The nightly integrator's mints | `curiosity.py: ADD_MAX = 3` | at most 3 a night | |
| The four classes | `residents.py: BUDGET_NAMES` | durable, ephemeral, glance, reflective | |
| Durable questions offered to the gate per tick | `DURABLE_OFFERED_PER_TICK` | 8 | |
| The mint | `curiosity.add` | | |
| A near duplicate re-arms the open question | `near_open`, `REARM_OVERLAP = 0.5` | a `curiosity.rearmed` row | |
| A question his stored answer already covers is refused | `curiosity.answered` | | |
| A question's price at the gate | `curiosity.py: VALUE_PER_SALIENCE` | salience x 8.0 | |
| Salience at the mint | `residents.py: ARM_SALIENCE` | 0.5 | |
| An opportunity when its trigger turns up | `mind/src/mind/pursuit.py`, `candidates.py: SHELF_LIFE_S`, `curiosity.py: SPIKE_SALIENCE`, `PROMOTE_SPIKES` | live for 900 s; salience 0.95 (`price.in_view_salience`); two promote an ephemeral question | 740 |
| Salience decay | `residents.py: SALIENCE_HALFLIFE_D`, `EPHEMERAL_HALFLIFE_S`, `DECAY_EVERY_S` | halves every 5 days, or 2,700 s if ephemeral; committed every 300 s | |
| Salience held while he cannot be asked | `curiosity.py: askable`, `age` | | |
| Habituation after the robot acts on it or raises it | `curiosity.py: DEFAULT_HABITUATION`, `HABITUATION_RECOVERY_S` | x 0.5, recovering linearly over 24 h | |
| An opportunity runs the question's route | `pursuit.py` | | |
| A question resting only on overheard speech is asked as overheard | | | 758 |
| A cold question's value by its consequence | `mind/src/mind/prices.py` | 5.0 times 1.0, 0.6 or 0.3 (console settings) | 740 |
| Work a topic needs before it reaches the agenda | `topics.py: DEFAULT_RAISE_MIN_WORK = 2` | 2 pieces on distinct passes | |
| A topic's value | `VALUE_BASE`, `VALUE_PER_WORK`, `VALUE_CAP` | 3.0 plus 1.0 per piece up to 7.0 | |
| A topic's recent yield | `mind/src/mind/recent_yield.py` | passes that find nothing fade the value to a quarter | 712 |
| Worth | `mind/src/mind/worth.py` | | 711 |
| A moment of his body or posture | | x0.5, halving every 10 minutes, let go at an hour | 723 |
| Grounds read by their standing | `mind/src/mind/telling.py` | | |
| An item that rests on the camera alone | `worth.camera_alone` | | 726b, 726c |
| The two doors for a camera-only item | `mind/src/mind/worth.py`, `agenda.to_candidate` | | 726 |
| A reply that opens with a question he has already answered | `brain/src/brain/turn/asked_again.py` | dropped before any audio and written once more | 727 |
| Closer: his answer | `brain/src/brain/mind_loop/curiosity_answers.py` | one Tier B judgement after each exchange | |
| A reply soon after a spoken raise | `mind/src/mind/cooling.py: ASKED_WINDOW_S` | within 60 s | |
| The mood on a question resolved | `curiosity.py: RESOLVE_EMOTE`, `RESOLVE_MOOD` | a `happy` episode at 0.2; a nudge of (0.15, 0.05) | |
| Closer: a denial, a rebuff or a challenge | `cooling.declined`, `cooling.reading` | read with the line | |
| Closed as not his to answer | `curiosity.decline` | a `curiosity.not_his` row | |
| Open items near the line cool | `agenda.cool_neighbours` | by the family weights | |
| Closer: its own error, told | `cooling.reading`, `curiosity.told` | a `curiosity.told` row | |
| A question about its own error is never put to him | `pursuit.asked_rows`, `topics.agenda_items` | | |
| A finding about its own error is never quoted | `residents.note_for_key` | | |
| Closer: neglect | `residents.py: EPHEMERAL_ABANDON_S`, `DURABLE_ABANDON_S` | fleeting and untouched 3 h; any untouched 30 days | |
| An unanswered raise cools the topic | `cooling.py: STEP = 0.5`, `FLOOR = 0.25`, `HALFLIFE_S` | halved, to a floor of a quarter, doubling back each day | |
| The raise weighs on the topic's family | `mind/src/mind/agenda.py: COOL_WEIGHTS`, `FAMILY_HL_S`, `TAKEN_UP_W` | 2, 4, 8, 16 then 32 by step, halving every 12 h; a topic he took up carries 32 | |
| A subject the robot has spoken of costs more | `mind/src/mind/subject.py: W_SUBJECT`, `SUBJECT_HL_S`, `SUBJECT_ANSWERED_HL_S` | 12.0, halving every 4 h, or every 30 min once he takes it up | |
| Spoken lines and open items embedded off the voice path | `brain/src/brain/mind_loop/said_meaning.py` | | |
| One subject by meaning | `subject.MEANING_BAR` | 0.78 cosine or over | |
| Inferences are marked | `mind/src/mind/people.py: THOUGHT_MARK`, `residents.inferred_mark` | "my own thought, not his words" | |
| Interest increments | `mind/src/mind/interests.py: INCREMENTS` | 0.1 to 0.2 | |
| Interest half-lives | `HALF_LIFE_D`, `CORE_AT`, `CORE_HALF_LIFE_D` | every 4 days; a strong one, 0.5 or more, every 56 | |

### Research

| What | Where | Value or note | Work items |
|---|---|---|---|
| A goal step's own kinds | `mind/src/mind/goals.py: OWN_KINDS` | `web`, `recall`, `watch` | |
| The step faculty | `STEP_TIER = "b"` | Tier B, 45 s, 700 tokens | |
| Goal step pace | `goals.py: STEP_W`, `SET_STEP_HL_S` | the newest step leaves 2.0; 3,600 s half-life | |
| Searching | `brain/src/brain/tools/web.py`, `SEARCH_ROUTES = ("yahoo",)` | one route, and Wikipedia by page name | |
| Per-host gaps | `HOST_GAPS`, `PACE_JITTER_S` | 6 s for yahoo, 2 s for Wikipedia, plus up to 1.5 s | |
| A route that refuses rests | `ROUTE_REFUSED_W`, `ROUTE_REFUSED_HL_S` | 2.0 halving every 1,800 s | |
| Dead searches kept on a goal | `goals.py: SEARCHED_EMPTY_KEEP` | its last 16 | |
| A goal step's lookup is filed | `goals.record_lookup` | `goals.lookup`, source `becoming` | |
| A finding's name from the `FOUND` line | `goals.py: FINDING_NAME_WORDS`, `finding_name` | at most 10 words | |
| A finding's value when the goal grew from his turn | `goals.py: FINDING_HIS_VALUE` | 9.0 | |
| A finding's want | `FINDING_WANT_HL_S` | halving every 7 days | |
| Findings kept out of automatic recall | `brain/src/brain/context/findings.py` | | |
| The heading findings are returned under | `findings.py: HEADING` | | |

### Asks, opinions and projects

| What | Where | Value or note | Work items |
|---|---|---|---|
| An ask | `mind/src/mind/asked.py` | the `think_over` tool | 859 |
| His words on the subject placed on the ask raise its want | | | 888, 890 |
| A position | `mind/src/mind/position.py` | | |
| A project | `mind/src/mind/projects.py` | | decisions 385, 386 |
| A step that moved the work makes that project likelier to take the next step | | | 913 |
| Finishing moves its mood by the effort it took | | that feeling weights the one offer to share it | 914 |
| The bar to start a project | | 11 x (1 + (n/2)^3) | 386 |
| Where a project comes from | | the nightly goals pass, the idle mind, a restless choice, `start_project` | 915, 916 |

### How it reaches speech

| What | Where | Value or note | Work items |
|---|---|---|---|
| The agenda | `mind/src/mind/agenda.py` | `state.mind.agenda` | |
| The agenda's writers gathered | `brain/src/brain/mind_loop/loop.py: AGENDA_S` | every 600 s | |
| Producer `found` | `mind/src/mind/found.py` | what it looked up itself, told once | 730 |
| Producer `followups` | `mind/src/mind/followups.py` | | 730 |
| Producer `feed` | `mind/src/mind/feed.py` | | 730 |
| Producer `interest` | `mind/src/mind/interests.py` | | 752 |
| The collect looks before a question is offered | `mind/src/mind/telling.py: look` | | 742 |
| An item told then asked | `tell_ask` | | |
| Novelty falls by the overlap, less the subject's own name | | | 773 |
| An item's value by the kind of want | `agenda.py: VALUE_BY_ORIGIN` | | |
| A reaction to his ordinary movement | | times 0.15 | 740 |
| Something it has been into | `price.base.interest` | 8 | 752 |
| An item leaves when its record is resolved, withdrawn or merged | `agenda.source_closed` | | |
| One entry per record | `agenda.py: DUE_SAME_RECORD`, `record_rank` | the other is refused as `same record` | |
| What made a notice new | `brain/src/brain/mind_loop/notice.py: tie` | its nearest earlier line and how far this is from it | |
| The ladder and its costs | `brain/src/brain/social/rows.py`, `moment.py: RUNG_COST` | | |
| A remark's cost | `OBLIGATION_REMARK_COST` | 5.0; an obligation's remark keeps 8.0 | 696 |
| Banked pressure | `mind/src/mind/candidates.py: PRESSURE_RATE_PER_S`, `route.py: PRESSURE_HALFLIFE_S` | 0.02 a second, 300 s half-life | |
| Pressure credited by time | `moment.py: Moment.press`, `route.py: PRESSURE_FLOOR` | floor of 0.05 | 699 |
| Each unprompted line raises the floor of the spoken rungs | `mind/src/mind/reach_out.py: W_SAID`, `SAID_HL_S`, `SAID_ANSWERED_HL_S` | 6.0, halving every 1,800 s, or every 300 s once he takes it up | |
| Welcome | `moment.py: PRIOR_ALPHA`, `PRIOR_BETA`, `mind/src/mind/receptivity.py` | Beta(4, 4) prior | |
| The telling frame | `mind/src/mind/telling.py` | | 728 |
| Each ground worded by its standing | `telling.STANDING_WORDS` | one table | 741 |
| Words at rungs 4 and 5 | `brain/src/brain/social/l4.py` | one abortable Tier A job | |
| Two minute gists in a row say he is busy | `moment.interruptible_reading` | | |
| `FIRST`: a short check that he is free | | | 774, decision 341 |
| A remark's length bound | `REMARK_SPOKEN_MAX_CHARS = 400` | 400 characters | |
| The check on every rung-4 line | `l4.check_run`, `brain/src/brain/turn/gates.py: RemarkHold` | | |
| A ritual's greeting is exempt from the last check | `GREETING_ORIGINS` | | |
| A line's outcome follows its audio | `AUDIO_END_MARGIN_S` | 3 s | |
| An admitted words call weighs on the next one | `l4.py: _WORDS_IN_FLIGHT` | | |
| A wordless act that carries no want and is not taken up | `brain/src/brain/social/empty_bid.py: RUN_FIRST_SPACING_S`, `RUN_SPACING_CAP_S` | the next waits 450 s, doubling to 3,600 s | |

## The felt state

| What | Where | Value or note | Work items |
|---|---|---|---|
| Mood | `mind/src/mind/mood.py` | | |
| Needs | `mind/src/mind/drives.py` | | |
| Presence samples | `brain/src/brain/mind_loop/residents.py: sample_presence` | `presence_sample` rows, once a minute and on a change | |
| Only his words to the robot discharge the connection need | `drives.py: read_last_exchange_ts` | | |
| A stale need row is marked | `brain/src/brain/mind_loop/freshness.py` | on `/health.mind` and the console's Feel page | 705 |
| Rest | `brain/src/brain/turn/gates.py: RestScalar` | | |
| Tastes and opinions | `mind/src/mind/taste.py` | mined from verdicts it voiced | |
| The verdict judgement | `brain/src/brain/mind_loop/taste_verdict.py` | Tier A | |

### Mood

| What | Where | Value or note | Work items |
|---|---|---|---|
| The mood row recomputed | `brain/src/brain/mind_loop/loop.py: MOOD_S` | every 900 s | |
| The felt mood | `mood.felt` | the slow layer plus the fast layer, clamped | |
| Baseline: resting valence | `BASE_V` | 0.28 | |
| Baseline: the daily arousal curve | `CIRC_CENTER`, `CIRC_AMP`, `CIRC_PEAK_HOUR` | 0.42 plus or minus 0.27, peaking at 15:00 | |
| Baseline: alone for over 3,600 s | `ALONE_VALENCE` | -0.08 valence | |
| Baseline: the day offset's range | `DAY_OFFSET_V_RANGE` | -0.20 to 0.12 for valence | |
| Baseline: the day offset's half-life | `HL_DAY_OFFSET_MIN` | 1,080 min | |
| Slow layer: the nudge cap | `NUDGE_CAP` | 0.5 | |
| Slow layer: half-lives | `HL_VALENCE_MIN`, `HL_AROUSAL_MIN` | valence 240 min, arousal 90 | |
| Fast layer: an episode's push | `FAST_EPISODE_GAIN`, `EPISODE_DIRECTION` | 0.15 x its intensity along its emotion's direction | |
| Fast layer: a rise that leaves the talk lively, or a miss | `mind/src/mind/engagement.py: MOOD_UNIT_SHARE` | half the judgement's unit | |
| Fast layer: half-lives | `HL_FAST_VALENCE_MIN`, `HL_FAST_AROUSAL_MIN` | valence 10 min, arousal 12 | |
| Traces: half-life | `HL_TRACE_MIN` | 30 min | |
| Episodes: the named emotions | `EMOTION_TAGS` | up to 11 | |
| Episodes: half-life by source | `EPISODE_HL_BY_SOURCE` | an arrival 10 min, a curiosity 30, a goal 35, others 45 | |
| Momentum | `mood.push`, `TRACE_CROSS_W` | 1 + the trace + 0.25 x the same-way traces of other causes | |
| The after-exchange judgement | `brain/src/brain/mind_loop/exchange_appraisal.py` | one Tier B call at the reply's last token | |
| The judgement's push on the fast layer | `mood.py: LIKE`, `DISLIKE` | (0.06, 0.02) or (-0.06, 0.03) x the strength | |
| Exchanges still pending for the next judgement | `PENDING_MAX` | up to 4 | |
| Stance | `mood.stance` | readiness, approach, warmth and talk | |
| Readiness | `READINESS_SCALE` | 0.35 | |
| An emotion's effect on the stance | `STANCE_DELTA` | `sad` lowers warmth and talk and never readiness | |
| Outlet, the prompt: the clause when the talk is lively | `mind/src/mind/engagement.py: talk_clause` | | |
| Outlet, the prompt: the mood line | `mood.mood_line`, `feel_words`, `trend`, `cause_words`, `brain/src/brain/context/self_block.py: LINES` | | |
| The Self block's budget | `blocks.py: SELF_BUDGET_TOKENS` | 130 tokens | |
| Outlet, the voice | `mood.voice_mood`, `VOICE_FULL_V`, `brain/src/brain/context/felt_mood.py` | held in memory, so a reply never reads the store | |
| The voice's mood intensity floor | `emotion_tags.py: MOOD_INTENSITY_FLOOR = 0.35` | 0.35 | |
| Outlet, the body: the `mood` frame | `brain/src/brain/body/mood_push.py: MIN_INTERVAL_S = 2.0` | at most every 2 s | |
| The body's low arrival of the emotion | `body/src/body/motion/voices.py: MoodVoice`, `AMBIENT_SCALE = 0.35` | 0.35 of a reply's size | |
| Outlet, a wordless act | `brain/src/brain/social/moment.py: wordless_candidates` | | |
| A held posture for the mood | `voices.py: HOLD_MOOD_POSTURE = False` | built, switched off in code | |

### Affect as gain

| What | Where | Value or note | Work items |
|---|---|---|---|
| The mood in the gate's gain term at half strength | | | 698 |
| The subconscious's notices scaled by readiness | `mind/src/mind/attention.py: affect_gain`, `mind/src/mind/gate.py: mood_gain`, `G_MOOD = 0.50` | 1 + 0.50 x readiness | |
| Raising a goal | `mind/src/mind/reach_out.py: bright`, `CONDITIONS`, `goals.py: _bright` | | |
| Which emotion a wordless act shows | `moment.py: wordless_candidates` | the tag only | |
| The affect product on the value of every want of the robot's own | `brain/src/brain/social/moment.py: Gate.price`, `felt_drive`, `known_present` | while a known person is present | 698b |
| Each term's share of its designed swing | `moment.AFFECT_SHARE = 0.5` | half | |
| Exemptions from the affect product | `affect_why` | an obligation and a correction of its own reply | |
| The gate's gain | `Gate._gain` | the flat 0.25 for a want aimed at a present person | |
| The need term | `moment.py: GAIN_DRIVE` | the connection need, fed by the presence samples | 705 |
| The taste term | | two sources, no model call at the gate | 707 |
| Taste of a want that comes from a record | `mind/src/mind/spent.py: taste_of_history` | | |
| Taste of a want with no record | `spent.py: OPINION_BAR` | cosine 0.78 or more | |
| A want's subject embedded when the want is made | `brain/src/brain/mind_loop/want_taste.py` | | |
| Rest refuses a want of the robot's own | `Gate._refuse` | reason `resting` | |

### The body's own vitals

| What | Where | Value or note | Work items |
|---|---|---|---|
| Soma: the nine vitals | `mind/src/mind/soma.py`, `mind/src/mind/vitals.py` | readers in `vitals.py`; kept in `state.mind.soma` | 745 |
| The vitals read | `loop.py: SOMA_S` | every 600 s | |
| Disk on both boxes | `vitals.py: read_voice_disk`, `combine_disks` | the speech box's root read from the voice unit's `/health` | |
| Degrade and recover | `soma.py: BAD_TICKS`, `GOOD_TICKS` | 3 bad ticks, 2 good ones | |
| Vitals that degrade on the first bad reading | `IMMEDIATE_DEGRADE` | sight, room-sense and the four body vitals | |
| Room-sense is bad when the room record is older than 60 s | | its reason names the missing stage | 745 |
| A flapping vital stays silent | `REBOUND_W`, `REBOUND_HL_S` | 2.0 halving every 4 h | |
| A gap between ticks resets the streaks | `TICK_GAP_MAX_S` | more than 1,500 s | |
| A beat's sentence | `BEAT_TEMPLATES` | | |
| A beat's duration rounded to what was measured | `soma.coarse` | | |
| The `Body:` line's freshness | `SOMA_STALE_S` | under 1,500 s old | |
| The `Body:` line in the Self block | `self_block.py: _body` | | |
| A beat as a starting row for the subconscious | `subconscious.py: EV_SOMA` | salience 0.4 | |

### Rest

| What | Where | Value or note | Work items |
|---|---|---|---|
| Rest | `brain/src/brain/turn/gates.py` | | |
| Wakefulness decay | `REST_TAU_MIN` | 60 min time constant | |
| The depth from which no bid is made | `QUIET_DEPTH = 0.3` | 0.3 | |
| The sleep need | `REST_NEED_BUILD_MIN`, `REST_NEED_SPEND_MIN` | fills in 180 min awake, spent in 30 min of rest by day | |

## Where to look

| What | Where | Value or note | Work items |
|---|---|---|---|
| The inner voice | `brain/src/brain/mind_loop/inner_life.py`, `deliver.py`, `cut_lines.py` | | |
| The subconscious | `mind_loop/subconscious.py`, `mind/src/mind/attention.py`, `prompts/subconscious.md` | | |
| Reflective faculties | `mind_loop/reflective.py`, `mind/src/mind/residents.py` | and one module per faculty | |
| Curiosity | `mind/src/mind/curiosity.py`, `pursuit.py`, `cooling.py`, `topics.py`, `interests.py`, `mind_loop/curiosity_answers.py` | | |
| Research | `mind/src/mind/goals.py`, `brain/src/brain/tools/web.py`, `brain/src/brain/context/findings.py` | | |
| Boredom and needs | `mind/src/mind/drives.py`, `mind_loop/activities.py`, `mind/src/mind/relief.py` | | |
| Mood | `mind/src/mind/mood.py`, `mind_loop/exchange_appraisal.py`, `brain/src/brain/context/felt_mood.py`, `brain/src/brain/body/mood_push.py` | | |
| Vitals and rest | `mind/src/mind/soma.py`, `vitals.py`, `brain/src/brain/turn/gates.py` | | |
| The agenda and the decider | `mind/src/mind/agenda.py`, `gate.py`, `candidates.py`, `engagement.py`, `spent.py`, `brain/src/brain/social/moment.py`, `perform.py`, `l4.py`, `brain/src/brain/turn/afterthought.py` | | |

## The night

| What | Where | Value or note | Work items |
|---|---|---|---|
| The nightly digest and its faculties | `mind/src/mind/becoming.py`, `mind/src/mind/nightly.py`, `brain/src/brain/scheduler/nightly.py` | | |
| The leg that files each web read of the day to a page | `page_reads` | 453 reads in 337 s on its first night | |
| Unnamed people and objects never seen again | `people_expiry`, `objects_expiry` | retired or expired | |
| The usual day | `mind/src/mind/rhythm.py`, `rhythm_fold` | folds `presence_sample` rows into `state.mind.rhythm_baseline` | |
| Days of a class folded before an hour can raise a deviation | `MIN_CLASS_DAYS` | 2 | |
| The live baseline refolded on 2026-11-30 | `tools/rhythm_relearn.py` | from 28 days of presence | 706 |

## The body

| What | Where | Value or note | Work items |
|---|---|---|---|
| Gaze policy | `brain/src/brain/body/gaze_policy.py` | | |
| Look-asides while the talk is lively | `mind/src/mind/engagement.py: aside_period_factor`, `aside_dwell_factor` | less often and shorter | |
| The motion limiter | `body/src/body/motion/limiter.py`, `workspace.py` | | |
| Body follow | `body/src/body/motion/bodyfollow.py` | | |
| Sounds | `body/src/body/shell/sfx.py` | | |
| Antennas out | `body.antennas_present` | from 2026-12-08; the way back is in RYAN-DECISIONS 379 | decision 379 |
| The brain starts the body's app when the daemon comes up with none running | | | 894 |

## The console

| What | Where | Value or note | Work items |
|---|---|---|---|
| The console's API routes and read views | `brain/src/brain/console/api.py`, `*_views.py` | | |
| The in-process event ring | `brain/src/brain/console/events.py` | | |
| The client | `console/index.html` | a single file of vanilla JavaScript | |
| The connection pools | `brain/src/brain/gateway/pool.py` | eight slots a tier | 891 |
| The scene collector | `perception/src/perception/scenes_kept.py` | a two-day ring | 781 |
| The scene collector's switch | `PERCEPTION_SCENES_KEPT=0` | ends it | |
| The vision yardstick | `brain/src/brain/console/yardstick.py` | every reader tried later is scored on that set | 780, decision 348 |
| The guided gesture session | | 22 prompts, for a bench arm only | 802, decision 358 |
| Asides in the conversation log | `brain/src/brain/console/asides.py` | | |
| Sampling of the other calls, from one table | `brain/src/brain/turn/sampling.py` | | 721 |
| The word list | `brain/src/brain/turn/word_bias.py` | `/api/turn/word_bias`, up to 24 entries | 722 |

## Designed but not running yet

| What | Where | Value or note | Work items |
|---|---|---|---|
| A follow-up thought after a reply | `brain/src/brain/turn/afterthought.py` | | |
| Warm memory between turns | | live | 799 |

## Repo layout

Nothing was moved out of this section.
