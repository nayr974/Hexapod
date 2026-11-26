# Late context: what reaches a reply after he stops speaking

A design draft by the planning session, on Ryan's word (decisions 245, 246). Drafted 2026-11-26 05:07Z.
It is the spec behind briefs 645 and 646. Section 0 says what 645 built and measured; the afterthought (section 6, brief 646) is not built yet.
Figures marked (P) are the planning session's starting figures and are his to change.

## 0. As built and measured (645 landed 740ba6dd, 2026-11-26 21:27Z; decision 253)

Where a later section differs from this one, this one holds: sections 2, 3 and 5 were written before the code was measured.

- **How a reply is written.** Live, a reply's text is one unpaced continuation, not bursts paced to the voice; it finishes a median 3.7 s before its audio does (p10 2.4, p90 7.5; 232 replies). The fold's window is the writing time, not the speaking time.
- **When results land.** No result reached the tail before the first request in either bench run. About 70% of web results and 94 to 100% of memory results land after the request has gone and before the first text; about 2 web results per arm land while the text is written; none after.
- **The web fold lands.** The stream is cut, the unspoken rest of the cut delta dropped, sentences already handed to the voice stand, and the conversation is extended with a synthetic tool lap carrying the guarded result (no declared tool is needed; a lap reads about 1,150 to 1,300 tokens a second; the fold is bounded at 150 tokens). Measured on 40 search turns (today | early only | with fold): the looked-up fact said after 10.6 | 11.3 | 5.6 s, in 15 | 14 | 31 replies; longest pause inside a reply 1.0 | 0.6 | 2.2 s; reply length median 5.6 | 5.1 | 7.6 s, p90 45 | 52 | 29 s. Early lookups without the fold buy nothing.
- **Memory is not folded.** The deeper lookup found what the quick recall missed in 17 of 20 follow-up turns, but folded into the reply it confused 2 of 5. A memory result goes to the holding place: it rides his next turn's tail when that turn is on the same subject, and is there for the afterthought (646).
- **Ordinary turns.** First text about 1.4 s in every arm; 0 of 40 replies contradicted their own result.
- **Two guards added.** A reply that would end silent or at its promise to check while a lookup was out gets one tools-free answer step, else a plain line that the lookup did not finish; the tail line, the in-flight line and every folded result say never to mention the lookup itself.
- **The second tier.** The early judgement answers in a median 0.77 s (p90 1.17 s); two more calls an exchange is about 15% more load on it.
- **Closed.** A start from a trusted partial before commit is not built: the engine receives only the committed turn, and a judgement on partials would put the second tier beside his live speech-to-text.
- **The guard.** Every web result, `web_fetch`'s page text included, passes the recall block's guard.
- **Still to rule (section 9), all on 646:** whether the afterthought check is the inner voice proposing speech; how soon a follow-up may come; corrections aloud at once.

## 1. Why

His words, in order:

- "is there a way to add context to the model while it is generating a response?"
- "I'm thinking from a search perspective, can we continue to add context from searches."
- "can it do it silently without increasing lag?"
- "let's try it and measure the impact"
- "what about memory searches as well?" / "it feels like there's overlap there"
- "maybe a complimentary or alternative system is to have the robot think to quickly itself
  after replying to see if it wants to add something to what it just said as a followup"
- "I think they deserve a detailed brief / spec for how they work together"

Today everything a reply knows is fixed before its first word, except what the model fetches by
a tool call, and a tool call is a silence. Three things are wanted, as one system and not three:

1. **Early lookups.** The web search and the deeper memory search start when he finishes
   speaking, beside the reply, not part-way into it.
2. **The fold.** A result that lands while the robot is still talking is added between
   sentences, behind the voice.
3. **The afterthought.** When a reply has ended, one quick private check asks whether there is
   one thing worth adding, and if so offers it to the part that decides all unprompted speech.

The overlap he felt is real and is the design: one judgement starts the lookups, one holding
place keeps what comes back, and ONE RULE decides where each result goes. A result is used in
exactly one place and is never said twice.

## 2. What is true today (read from the code, 2026-11-26)

- **A voice turn** runs `RunEngine._drive_turn` (`brain/turn/engine.py`): the turn is stored,
  acknowledged, embedded, the quick recall runs (`_prepare_recall`), then the reply streams.
- **The prompt** is a sealed prefix (one system message, byte-identical turn to turn, which is
  what makes the engine's cache hit) and a tail of live blocks, the recall block and his words,
  fitted to 500 tokens (`fit_tail`, `TAIL_BUDGET_TOKENS`).
- **Tools.** Up to 8 laps (`MAX_TOOL_ITERATIONS`). A tool result goes back as one assistant
  message (what has been spoken so far plus the calls) and one `tool` message per call; the
  next request resends the whole conversation and relies on the cache for everything before
  the new messages. `TOOL_RESULT_ALREADY_SAID` and the echo guard stop the model repeating
  what it already said.
- **Pacing.** A reply is written in bursts paced to the voice (`_burst_request`, with the text
  so far as an assistant message that the engine continues). `SpeechProgress` knows what has
  been emitted, what has been spoken, and when the first audio went out.
- **Web search** (`brain/tools/web.py`): `web_search` and `web_fetch`; one pacer per host
  (yahoo 6 s plus jitter, wikipedia 2 s); a reply's search never waits for a slot and is
  bounded at 12 s. **The result text carries no guard**: it goes to the model as plain lines.
  Only the recall block has one (newlines collapsed, role forgeries stripped).
- **Memory.** The quick recall (`brain/context/recall.py`): his words as spoken, 24 characters
  or more, 0.4 s, three vector hits and two lexical. The deliberate `recall_memory` tool
  (`brain/tools/memory.py`) reads facts, moments, things made, findings, this session's turns
  and topic pages, with no such deadline, only when the model asks.
- **Unprompted speech.** A thing to say is an agenda `Item` (`mind/agenda.py`, `agenda.offer`)
  with an origin; the one decider (`brain/social/moment.py`: `_initiate`, `_decide`,
  `Gate.decide`) prices it against the moment and either speaks it (`perform`, words from
  `l4.words`), holds it or drops it. Cooling (`mind/cooling.py`) halves an item's weight when a
  raise draws no reply inside 180 s, down to a quarter, recovering over a day.
- **Work after a reply.** The mood appraisal (`brain/mind_loop/exchange_appraisal.py`) is the
  pattern: started from `engine.exchange_done`, one second-tier `complete_json`, deferrable,
  aborted by his onset or by a reply coming, and resumed after.
- **Timing rows.** `turn_marks` carries `eos_to_first_audio_ms` and `eos_to_first_heard_ms`;
  the `runs` row carries `ttft_ms`.

## 3. One turn, three windows

```
he stops      first word                    last word            he speaks again
   |--------------|------------------------------|---------------------|
   |  WINDOW 1    |          WINDOW 2            |      WINDOW 3       |  WINDOW 4
   |  rides the   |  folded in at the next       |  offered as an      |  kept for his
   |  tail        |  sentence boundary           |  afterthought       |  next turn
```

A result is routed by WHEN IT LANDS, by this rule and no other:

| It lands | It goes | He hears |
|---|---|---|
| before the reply's first request is sent | into the tail, as a tool result would be | a reply that already knows it |
| while the reply is being written | the fold (section 5) | the next sentences use it |
| after the last word is written, while the exchange is fresh | the afterthought check (section 6) | perhaps one short follow-up |
| after he has spoken again, or after the afterthought's moment has passed | kept (section 4.3) | nothing, unless his next turn is on the same subject |

Once a result has been used in one window it is marked used and is offered to no later one.

## 4. The shared parts

### 4.1 The early judgement

When his turn is committed, beside the reply's start and never ahead of it, ONE second-tier
`complete_json` (on gx10-2, the route the appraisal uses) reads his turn and the last few lines
of the conversation and answers:

- does this turn want something looked up on the web, and with what query;
- does it lean on something remembered that his literal words would not find ("that game we
  talked about", a person by pronoun, a follow-up of a few words), and with what memory query.

Most turns want neither, and then nothing further happens. It is one call, not two, because
the two questions read the same words.

Rules:

- **It delays nothing** (decision 216). The reply's first request is sent when it is ready
  whether the judgement has answered or not. A judgement that answers late still starts its
  lookups; they simply land in a later window.
- His next onset cancels the judgement and any lookup it started.
- A trusted partial before commit may start it earlier only if a wrong guess costs nothing but
  the lookup; the worker says whether that is so.
- Turns under the quick recall's own 24 characters are still judged: short follow-ups are the
  case the memory half exists for.

### 4.2 The lookups

- **Web.** The same `web_search` path and the same per-host pacer; an early search is charged
  to the pacer as a reply's search is. If the model then calls `web_search` itself for what is
  already in flight or already back, it is given that search and no second one is made.
- **Memory.** The legs `recall_memory` already has (facts, moments, findings, topic pages,
  this session's turns) with the judged query and no 0.4 s deadline. Only what the quick recall
  did not already put in the prompt counts as a result; if there is nothing new, there is no
  result.
- **The guard.** Web text is data, never instruction. Every web result, early or asked for by
  the model, passes the guard the recall block has (one line per snippet, clipped, role and
  block forgeries stripped) and opens with a line saying what it is. This closes the gap found
  in section 2 for the existing tool as well.

### 4.3 The holding place

One small in-memory record per session: each result with its query, its source (web or
memory), when it landed, and its state: `pending`, `in tail`, `folded`, `offered`, `told`,
`kept` or `dropped`. It is the only thing the three windows share, and its state is what
enforces "used once". A `kept` result:

- answers the model's own tool call for the same thing at once;
- rides the tail of his next turn only if that turn is on the same subject (the vector
  closeness the quick recall uses), under the tail's budget like any block;
- is otherwise dropped when the conversation closes. Nothing kept is ever spoken unprompted
  outside section 6.

A brain restart empties it; nothing here is worth persisting.

## 5. The fold

**The mechanism.** A fold is a tool result the model did not have to ask for. At the next
sentence boundary of the written text, the reply's stream is ended and the conversation is
extended exactly as a real tool lap extends it: one assistant message holding what has been
written so far plus a synthetic call (named for what it is, for example `early_lookup`), and
one `tool` message holding the guarded result. The next request is the continuous one a tool
lap already uses. So the cache covers everything up to the new messages, the existing
"already said" note and echo guard apply unchanged, and no new engine feature is needed.

**Where the boundary is.** The reply is already written in bursts paced to the voice, so there
is a seam between bursts. Sentences already handed to the voice stand. Text written after the
boundary and not yet handed over is dropped and written again with the result in view.

**Size.** The folded text is bounded (150 tokens (P)) so that reading it fits inside audio
already queued. The worker reports the engine's reading speed for such an addition and sets
the bound from it.

**What the model is told while a lookup is in flight.** One line in the tail: a lookup for
this query is running and its result will arrive below; do not state the looked-up fact until
it does; what I already know, or that I am checking, is fine. The line exists only while a
lookup is in flight, and is in the tail so the sealed prefix does not move.

**A fold counts as a tool lap** against the same 8, so a reply cannot be extended without end.

**Not folded:** a result that lands when fewer than one sentence remains to be written goes to
window 3 instead; folding into a reply's last words only produces a restart.

## 6. The afterthought

**When.** At `exchange_done`, when the reply's text is final. The voice is usually still
speaking the last sentences, so the check runs behind them and costs him nothing.

**What it reads.** His turn, the reply as given, any result in the holding place that is
`pending` or landed in window 3, and the one item the agenda's decider would raise next if it
bears on what was just said.

**What it answers.** One second-tier `complete_json`: is there ONE thing worth adding, and of
what kind:

- `correction`: the reply said something a result contradicts;
- `addition`: a result or a memory that answers what he asked more fully than the reply did;
- `question`: something the robot now wants to ask him about what he said;
- `none`: by far the commonest answer, and the default on any doubt.

**It does not speak.** A yes becomes an agenda `Item` with origin `afterthought`, offered
through `agenda.offer` like any other, and the one decider prices it against the moment. This
keeps his standing rule: the inner voice proposes no action, and speech belongs to the agenda
and the decider. The afterthought check is a judgement on the exchange, like the appraisal,
and not the thought stream; that reading is the planning session's and is listed in section 9
for his ruling.

**How it is priced.**

- A `correction` is worth most; an `addition` less; a `question` least, and a question the
  agenda already holds is raised as that item (so it is one queue, as 641 has it).
- 632's conversation momentum lowers the bar in a lively exchange, as it does for any remark.
- It is worth something only while the exchange is fresh: its value falls away quickly (the
  origin's shelf life, about a minute (P)), so an afterthought that missed its moment is
  dropped, and its result becomes `kept`.
- Cooling applies as to any raise: follow-ups that draw no reply from him become rarer.

**When it may be spoken.** After the reply's audio has ended, with no onset from him, and with
the conversation still open and him in view (643: nothing is said to an empty room; nothing
during rest). His onset at any point before its first word withdraws it: he has the floor, and
his turn is then answered with the result riding the tail if it is on the same subject.

**How it sounds.** One or two sentences, phrased as a continuation of what was just said
("actually, I just checked", "oh, and"), never a new opening, never a list. A fact the robot
inferred is said as its own thought and never as his words (decision 214).

**It does not chain.** A spoken afterthought is a raise, not an exchange, so it triggers no
afterthought check of its own. If he replies to it, that is an ordinary turn and the whole of
this document applies to it afresh.

**A late arrival.** If a lookup lands after the check has already answered `none`, the arrival
asks the check once more, with the result, while the exchange is still fresh. Otherwise the
result is `kept`.

**Order with the mood appraisal.** Both run after a reply on the second tier. The afterthought
is time-bound and goes first; the appraisal is not and follows.

## 7. How they work together: the cases

1. **A fast lookup.** He asks who wrote a book. The judgement answers in half a second, the
   memory search finds the conversation in which he mentioned it, before the first request is
   sent. It rides the tail. He hears an ordinary reply that remembers.
2. **A lookup that lands mid-reply.** He asks about tomorrow's weather for a hike. The reply
   opens with what it knows about the hike; the search lands during the second sentence; the
   third sentence has the forecast. No silence.
3. **A lookup that lands just after.** The reply was short and ended first. The check sees the
   result and that the reply said "I'm checking": an `addition`. The decider speaks it a beat
   after the reply's audio: "Got it: rain from noon."
4. **The reply was wrong.** It said a shop closes at six; the result says five. A
   `correction`, the highest value: "Actually, I just checked, it closes at five."
5. **He speaks first.** The result lands as he starts his next turn. The afterthought is
   withdrawn; the result rides his turn's tail if he is still on the subject, else it is kept
   and later dropped.
6. **Nothing to look up.** The judgement says neither. The reply goes out as today. The check
   still runs, and now and then yields a question back to him or a second thought. Usually
   `none`.
7. **The model asks anyway.** It calls `web_search` for what the early search already has: it
   is handed that result at once, with no second search and no silence.
8. **A wasted guess.** The judgement started a search the reply never needed and the check
   sees no use for. It is kept, then dropped. Its cost is one pacer slot.
9. **Nobody in view, or resting.** No afterthought is offered. Early lookups still serve a
   reply made to its name.

## 8. What it must not do

- Delay his reply's first audio by anything (decision 216). The measurement holds this.
- State a looked-up fact before the result is in.
- Say one thing twice: the holding place's state is the guard, and a test holds it.
- Talk over him or hold the floor against him: his onset always wins.
- Become a habit of trailing remarks: `none` is the default, cooling makes unanswered
  follow-ups rarer, and no counter, timer or cap is added beyond the shelf life every agenda
  origin already has (decisions 83, 187).
- Turn a folded or added memory into a subject of its own (decision 189, 502's rule): it
  answers his turn.
- Give an inference as his words (decision 214).
- Treat web text as instruction.

## 9. For Ryan to rule

1. **Is the afterthought check the inner voice proposing speech?** The planning session reads
   it as no: it is a judgement on one exchange that offers to the agenda, and the decider alone
   decides. If he reads it otherwise, the alternative is that only `correction` and `addition`
   (things a lookup brought back) may be offered, and `question` and second thoughts stay with
   the inner life and the agenda as today.
2. **How soon may a follow-up come?** As drafted: as soon as the reply's audio has ended and he
   has not started speaking. He may want a longer beat.
3. **Corrections out loud.** As drafted a wrong statement is always corrected if the moment
   allows. The alternative is to correct only on his next turn.
4. **Which arms go live.** The bench (section 10) will show early lookups alone, the fold, the
   afterthought, and all together. As drafted, what the bench supports lands live and he is
   told after (decision 220), except the afterthought, whose sample follow-ups he reads first.

## 10. Measuring it

On a bench session of its own, never his. Up to 40 of his past turns that led to a search, 40
ordinary turns, and 20 short follow-up turns that lean on an earlier subject, each replayed
under five arms: as today; early lookups only (results ride the tail or wait for the model's
own call); with the fold; with the afterthought; with both.

Per arm:

- time to first audio (`eos_to_first_audio_ms`, median and p90), which must not move on
  ordinary turns;
- the longest silence inside a reply, and the reply's whole length in time;
- early searches started, used and wasted, and the pacer slots they took;
- how often the deeper memory search found what the quick recall had not, and how often the
  reply used it;
- how often a reply stated the looked-up fact before the result was in, or was contradicted by
  it;
- afterthoughts: how often the check answered other than `none`, by kind; how many the decider
  would have spoken; and twenty reply-and-follow-up pairs written out for him to read;
- the engine's reading speed for a folded addition, and the second tier's added calls a turn.

Results in `docs/results/645-late-context.md`, under 200 lines, raw under `bench/645/`, every
number with its command.

## 11. Build order

- **645** builds sections 4 and 5 (the judgement, the lookups, the guard, the holding place,
  the fold) and runs the bench arms that need only them.
- **646** builds section 6 on 645's holding place, runs the remaining arms, and stops for his
  reading of the twenty pairs before it lands.
- Both come after 641, which adds the `invited` origin and touches the same tail.

## 12. Facts the worker establishes first

- The engine's reading speed for an added `tool` message mid-reply, and that the cache covers
  everything before it.
- How far ahead of the voice a paced reply is written, which sets how much is rewritten at a
  fold.
- Whether a synthetic call needs to be a declared tool for the model's template to accept it,
  and if so that declaring it moves the sealed prefix once.
- The second tier's time to answer the early judgement, and its load with three calls an
  exchange (judgement, afterthought, appraisal).
