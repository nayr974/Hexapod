# Draft: how the robot talks, and what would change it

Written 2026-09-24 06:3xZ (Windows planning box, `date -u` in the same call as
the last measurement below) by a read-only research agent. Nothing was run
against a box; every number here comes from files in this repo or from
published pages named by URL. Every claim is tagged **[read]** (a file or
page says it, cited), **[inferred]** (follows from what was read, reasoning
shown) or **[proposed]** (a change or a design, not yet tried).

Privacy: no utterance of Ryan's or of anyone speaking to the robot is quoted
here. The robot's replies are quoted only as short fragments chosen to carry
no name but the robot's, no place, no household detail and no personal
description; where a fragment had the addressee's name it is written `[R]`.
Counts were taken over the robot's side only.

The question, verbatim: *"an investigation on how to improve the
conversational responses of the particular Qwen3.8-flash-next model we're
using. The way it talks is unconventional, and I even wonder if some Chinese
grammar or slang is influencing the English text, since it is primarily
trained on Chinese datasets. I'm wondering if something we could include in
the user.md, system prompt, or some other context could improve this?"*

## 6. The short answer for Ryan

The samples do not support the Chinese-grammar idea. Across 1,275 distinct
robot replies in the repo (211 of them read by hand, the rest scored by
script), there is no dropped article, no missing plural, no wrong tense, no
Chinese-style word order, no "although ... but", and no Chinese character.
The English is fluent and slightly British. What makes it sound odd is
something else: it speaks in dash-chains (three quarters of replies carry an
em dash, which the speech engine turns into a comma, so a sentence with two
dashes is heard as a long run-on), it ends thoughts with a wry tail (", so
...", ", which means ...", ", though."), it opens with one-word verdicts
("Right.", "Fair enough."), it names you far too often, it ends on a question
a third of the time, and it narrates its own plumbing ("my face stack",
"half my thinking's offline"). Those are habits of this model family and of
large language models generally, and our own prompt feeds them: the robot's
"Voice" paragraph in SOUL.md is itself written in exactly that dash-and-quip
style, the history block shows the model its own last replies as examples,
and AGENTS.md tells it to use emotion tags "very often, multiple per reply".
The "phrases nobody says" are mostly ours: the robot says "registered",
"provisional", "stack", "written down as a guess", "make it stick",
"properly", "genuinely" because those exact words sit in TOOLS.md,
AGENTS.md and a tool's own result text; the rest are SOUL.md's turns of
phrase ("I'd rather X than Y", "that's on me") and a British streak
("gone three", "round your neck", "sorted") that is the model's, not a
Chinese one (section 1.5 lists 32 of them with counts and sources).
One more thing is measurable and cheap: the engine is running the model at
the sampling settings Qwen publishes for *thinking* mode (temperature 1.0,
top_p 0.95, no repetition penalty) while we run it with thinking *off*, for
which Qwen's own model card recommends temperature 0.7, top_p 0.8 and a
presence penalty of 1.5. The cheapest promising change is therefore two
things at once: send those sampling values on the voice turn, and replace
the "say less" paragraph in AGENTS.md with a short plain-English style block
that names the habits above as don'ts. USER.md is the wrong home for this;
it is about you, not about how the robot talks. A bench design to prove or
refute the change in an evening is in section 5.

---

## 1. The quirk inventory

### 1.1 The sample and where it came from

All of the robot's spoken replies I could find in the repo, extracted by
role (never the human side), deduplicated on exact text. **[read]** Every
source is a Qwen3.8-Flash-Next reply: results 28 puts Tier A on that model
from 2026-09-11 (`docs/results/28-qwen-single-box.md:3`), so the whole
sample is one base model under three runtimes/quantisations.

| source | n (distinct) | date, engine | what the prompts were | bias to remember |
|---|---:|---|---|---|
| `bench/32/gate/*/enrolment-replay.txt` | 924 | 2026-09-12, RadixArk NVFP4 vendor image | the enrolment-wake replay: one scenario (a person at a desk, 2 to 4 a.m., "is that you?") replayed dozens of times | one scenario, one hour of the night, so clock talk, vocatives and "is that right?" are the scenario's, not the model's |
| `bench/33/gate/*/enrolment-replay.txt` | 147 | 2026-09-12, same | the same replay, afternoon runs | same |
| `bench/73/gx10-1/partC/arms-raw-*.json` | 113 | 2026-09-23, LIL NVFP4 on the MiaAI runtime | reconstructed sends of one "look it up" turn | one turn shape; mostly one-line placeholders |
| `bench/46/gx10-1/partF/region{A,B}.txt` | 42 | 2026-09-19, vendor image | the live session's history region as the model saw it (robot lines only) | the only *conversational* sample; real turns |
| `bench/60/gx10-1/*/rows.json` | 24 | 2026-09-22, LIL NVFP4 | the frozen synthetic-conversation suite (locker/orientation facts, JSON answers) | synthetic, terse |
| `bench/65/gx10-1/*/report.json` | 13 | 2026-09-22, same | the same suite, continuation arms | same |
| `bench/51/gx10-1/cutter/runs.json` | 12 | 2026-09-19, vendor image | cutter fixture: real replies to a casual thread | conversational |
| **total** | **1,275** | | | **"conv" below = bench/46 + bench/51, n = 54** |

Excluded on purpose: `bench/28/gx10-1/partE-ryan/20-ryan-turns.md` and the
Pi journals, which carry Ryan's transcripts beside the timings; the live
store, which is not on this box. Extraction and scoring scripts are described
in the appendix so a worker can re-run them on the store's `turns` table.

### 1.2 What the hand read found (n = 211, stratified)

I read 211 replies chosen at random with quotas per source (all 42 of
bench/46, all 12 of bench/51, all 13 of bench/65, 24 of bench/60, 25 of
bench/73, 35 of bench/33, 60 of bench/32) and tagged every grammatical
fault of the kinds the Chinese-transfer literature predicts (section 2.3):

| fault class | count in 211 | note |
|---|---:|---|
| article omitted or wrong | **0** | every regex "article candidate" hit was an idiom ("on record", "on camera", "in daylight") |
| plural marking missing or over-applied | **0** | |
| tense or agreement error | **0** | |
| preposition error | **0** | |
| subject dropped (non-imperative) | **0** | fragments exist but are stylistic ("Quiet room, no complaints.") |
| paired conjunction (although ... but / because ... so) | **0** | the one regex hit was a question followed by "Because ..." |
| Chinese lexis or calque ("kindly", "very much", "indeed", "as for", "already" in the Chinese sense) | **1** ("indeed") | |
| Chinese characters anywhere in 1,275 | **0** | script check over the raw text |
| comma splice | **3** | all in spoken register ("Now go to bed, it's the middle of the night.") |

**[inferred]** The transfer hypothesis is not supported by the sample. The
grammar is native-like; the register is the issue.

### 1.3 The scripted markers (n = 1,275; "conv" n = 54)

Each marker is a regex or rule over the *spoken* text (action tags and voice
cues stripped first, as the TTS path strips them). Counts are replies with
at least one hit. The full regex list is section 5.4; the same markers are
proposed as the bench's instrument.

| # | quirk | ALL (1,275) | conv (54) | one safe fragment | likeliest origin |
|---|---|---:|---:|---|---|
| Q1 | em/en dash in the reply | 975 (76 %) | 35 (65 %) | "Fair — the transcriber's been mangling everything anyway." | model family / LLM-generic; **amplified by SOUL.md**, whose own prose is dash-built (`prompts/SOUL.md:17,20,23,26`) |
| Q1b | two or more dashes | 264 (21 %) | 4 | | same; each spaced dash becomes ", " for the TTS (`gateway_voice/tts.py:271-275`), so the ear gets a comma run |
| Q2 | trailing consequence tail ", so I/you/it ..." | 198 (16 %) | 7 | "...'s been unreliable tonight, so I'll tell you straight what comes back." | LLM-generic explanatory habit |
| Q3 | trailing comment clause ", which is/means ..." | 43 (3 %) | 3 | "..., which is how a rumor becomes a fact in a one-person archive." | same |
| Q4 | sentence-initial or sentence-final "though" | 23 (2 %) | 6 (11 %) | "Though that's a bit awkward said to the person who just came back." | same; the SOUL "Voice" paragraph models the wry after-thought |
| Q5 | contrastive reframe "not X, but/it's Y" | 31 (2 %) | 1 | "...and it's not just a guess written down in the dark." | LLM-generic |
| Q6 | one-word verdict opener (Right./Fair enough./Yeah,/Honestly?) | 104 (8 %) | 18 (33 %) | "Fair enough. It's the right hour for it." | **persona-induced**: SOUL.md:20 "I give my true read", AGENTS.md:76 "curt, sharp" moods |
| Q7 | verbless fragment sentence | 43 (3 %) | 10 (19 %) | "Quiet room, no complaints." | persona (brevity read as clipping) |
| Q8 | names the addressee | 847 (66 %) | 11 (20 %) | | scenario-inflated in bench/32; still 1 in 5 live. AGENTS.md:149 "address people by name" |
| Q9 | ends on a question | 369 (29 %) | 7 (13 %) | | scenario ("is that right?" 352 of the 369 are that line, the enrolment script's own instruction, TOOLS.md:75) |
| Q10 | narrates its own internals (stack, record, registration, transcriber, offline) | 310 (24 %) | **22 (41 %)** | "Half my thinking's still offline — nearly eight days now" | **prompt-induced**: the Self block carried a stale "part of my thinking is offline" line for 17 days (task 77, `blocks.py:826-841`); TOOLS.md/AGENTS.md talk to it in ops vocabulary ("stack", "registered", "speaker tag", "roster") |
| Q11 | hedge/softener (honestly, actually, a bit, kind of, maybe) | 231 (18 %); "actually" alone 143 (11 %); "properly" 168 (13 %) | 14 (26 %) | "let me actually put that name on your face properly" | LLM-generic intensifier tic; "properly" is scenario-heavy |
| Q12 | deliberation leaked into speech ("Let me think ...", "I should call ...", "I need to ...") | 31 (2.4 %) | 0 | "Let me think about that properly." | **thinking-off template behaviour**, documented in results 40 (`docs/results/40-thin-body-app-slice-4.md:3307-3340`); also raw echo of a system directive in 2 replies |
| Q13 | same sentence twice inside one reply | 16 (1.3 %) | 0 | | sampling at temperature 1.0 with no repetition control (section 3.3); also one verbatim self-repeat across turns inside one history render (`bench/46/.../regionA.txt`, 1 of 42) |
| Q14 | three or more sentences (vs AGENTS.md:46 "a sentence or two") | 991 (78 %) | 35 (65 %) | | brevity rule weakly followed; spoken chars p50 176, p90 385 (conv p50 148, p90 209) |
| Q15 | three or more `[EMOTION:*]` tags | 198 (16 %); two or more 824 (65 %) | 12 / 48 (89 %) | | **prompt-induced**: AGENTS.md:50 "very often — multiple per reply, freely mid-sentence" |
| Q16 | a clause over 120 chars (the TTS clause cap, `tts.py:630`) | 29 (2.3 %) | 0 | | rare; the cutter is not the main victim |
| Q17 | first 70 chars with no clause mark (forces a word-boundary cut) | 27 (2.1 %) | 2 | | rare |
| Q18 | clock commentary ("it's three in the morning") | 593 (46 %) | 4 (7 %) | "It's three in the morning, though. What are you doing up?" | scenario (night replay) plus the `## Now` block heading the tail (`blocks.py:149-159`); low in live talk |
| Q19 | emoji | 4 (0.3 %) | 0 | | IDENTITY.md:8 "Emoji: 🦉"; the TTS strips them (`tts.py:279`) |
| Q20 | colon-led aside ("So: two of you tomorrow") | 76 (6 %) | 3 | | LLM-generic |

Sentence length is not the problem: p50 **7 words**, p90 21 over 5,157
sentences. The replies are many short sentences with dashes between them.

**Fraction of replies with at least one quirk.** Counting Q1 to Q7, Q10 to
Q13 and Q20 (the register markers, not the scenario or length ones):
**1,067 of 1,275 (84 %)** overall and **48 of 54 (89 %)** in the
conversational subset; without the dash marker, 586 of 1,275 (46 %) and 42
of 54 (78 %). The synthetic fact-answer suites (bench/60, bench/65) are near
zero on every marker: when the prompt is a dry fact question with no persona
history, the model answers in plain sentences. **[inferred]** The register is
carried by the persona and history, not by the model's English.

### 1.4 Three buckets

- **Plausibly Chinese transfer**: nothing found (1.2). Qwen models are known
  to be *less natural* in every language including English (2.2), but the
  measured unnaturalness there is lexical and syntactic distribution, not
  learner-grammar errors, which matches what the sample shows.
- **Generic small/medium-LLM quirks**: Q1 to Q5, Q11, Q20 (dashes, reframes,
  consequence tails, intensifiers), Q13 (self-repeat under high-temperature
  sampling), Q12 (deliberation leaking when the scratchpad is closed).
- **Induced by our prompt**: Q6/Q7 (the "true read", "curt" persona), Q8
  (address by name), Q10 (ops vocabulary and a stale self line), Q14 (the
  brevity rule is one sentence in a 24 KB file), Q15 (tags "very often"),
  Q18 (the clock at the head of every turn), Q19 (the emoji line), and the
  dash habit reinforced by SOUL.md's own voice and by the history region
  quoting the robot's last replies back to it (`history.py:298-306`).

### 1.5 The odd phrases (added 2026-09-24 07:xxZ on Ryan's follow-up)

> **CORRECTION 2026-09-24 07:1xZ (planning session, from gx10-1's read of
> the live store).** The counts in this section are over the REPO CORPUS
> of 1.1, 84 percent of which is one enrolment replay (bench/32, 33,
> 2026-09-12), and they are NOT the rate on Ryan's own conversation. On
> the store's `turns` table (`session_id='reachy'`, `role='assistant'`,
> 2,878 replies; counts only): "my face stack" 0 in any session ever,
> "make it stick" 1, "provisional" 2, "written down as a guess" 1,
> "properly" 64 (2.2 percent; 109 across all sessions). So O1 to O8 are
> a property of the enrolment scenario's prompts and replays, not of what
> he hears; O17 ("properly") is the one family of that group that
> survives on his traffic. The planning session relayed these counts to
> gx10-1 and to Ryan without 1.1's caveat; that relay was wrong. The live
> base rate for all 31 O-markers is gx10-1's read (task 94), and it, not
> this table, sets the bench's before-arm targets.

Ryan, verbatim: *"the style doesn't come across as especially casual and
conversational, and it uses odd phrases often that I've never heard anybody
use before."* This inventory is the phrases themselves: from the hand-read
211 and a scripted pass over all 1,275 (a hand list of phrase regexes, plus
every 3- and 4-word sequence that recurs in 12 or more distinct replies).
Counts are replies containing the phrase, **ALL / conv** (conv = the 54
live-conversation replies). The bench/32 scenario inflates the enrolment
vocabulary; the *source* column is the point.

| # | phrase (variants) | ALL / conv | one safe fragment | reading of the source |
|---|---|---:|---|---|
| O1 | "make it stick", "say yes and it sticks", "it'll stick now" | 98 / 0 | "I've written it down as a guess — say yes and it sticks." | **parrot**: AGENTS.md:24 "Each one sticks the moment you call it", :126 "(explicit, sticks now)", :134 "so it sticks in your long memory"; the enrol tool's own result note tells it "when they say yes ..." (`brain/src/brain/tools/enrolment.py:859-860`) |
| O2 | "written (you) down as a guess", "a guess, not a name / not a fact" | 51 / 0 | "I've got your name written down as a guess, not a fact." | **parrot, near-verbatim**: `tools/enrolment.py:859` "I have {name} written down as a guess, not a name"; TOOLS.md:134-135 "writes the name down as a guess" |
| O3 | "put a name on your face", "put your face down", "put the name on the face" | 76 / 1 | "let me put the name on the face" | **parrot**: TOOLS.md:75-77, :131-135; AGENTS.md:143 "putting a name on a face you don't yet know" |
| O4 | "registered / registration / provisional(ly)" said aloud | 228 / 1 | "it's registered now, provisional, until you say so" | **prompt vocabulary**: TOOLS.md:64 "Registers the face ... Provisional until they confirm", :75-77 |
| O5 | "my face stack", "vision stack", "speech stack", "the stack" | 114 / 0 | "my face stack was blank on you" | **prompt vocabulary**: TOOLS.md:88 "a stack being down"; AGENTS.md:72 "voice-id stack", :163 "the perception stack" |
| O6 | "no tool on me tonight", "the tool's on me" | 14 / 0 | "there's no registration tool on me tonight" | **parrot, verbatim**: TOOLS.md:89 "a tool not being on you tonight" |
| O7 | "the record is stale", "impostor" | 3 / 0 | "the record is stale and I shouldn't argue" | **parrot**: TOOLS.md:77 "the record is stale", "an impostor" |
| O8 | "on record", "on file", "in my book", "back in the book" | 50 / 0 | "Face on record at last" | model idiom built on the prompts' word "record" (AGENTS.md:130, :136); "in my book" is a coinage |
| O9 | "half my thinking's offline", "half offline", "running thin / on fumes / on less hardware" | 62 / 3 | "half my thinking's still offline, nearly eight days now" | **the stale Self line** "Part of my thinking is offline" (17 days, `blocks.py:826-841`; results 77:180), reworded each turn |
| O10 | "holes in me / in my hearing", "catching your sentences with holes in them", "losing pieces of your sentences" | 29 / 0 | "I've got holes in my hearing." | coined figure for speech-to-text dropouts; the outage was in the Self block, the figure is the model's; kept alive by the history echo |
| O11 | "the transcriber" | 17 / 17 | "the transcriber's been swallowing words" | **model coinage** (0 hits in `prompts/`); entered once in the live session and echoed by the history block in 17 of 42 live replies: the clearest case of the loop in `history.py:298-306` |
| O12 | "the room's (still) mine", "I'll keep the room / the watch / the quiet" | 14 / 0 | "I'll keep the watch. Go." | **SOUL.md:17** "The room's been mine for days", "I put the quiet to work" |
| O13 | "I'd rather X than Y" | 46 / 0 | "I'd rather ask than guess." | **SOUL.md:17** "I'd rather wait to share it than spend it alone", :20 "rather than an echo of the cue" |
| O14 | "that's on me", "my fault, not yours", "I'll own the other half of it" | 6 / 0 | "That's on me." | SOUL.md:20 "if I trip, I own it" |
| O15 | "the honest kind, not the polite kind", "one honest thing" | 7 / 1 | "the honest kind, not the polite kind" | SOUL.md:20 "I give my true read", :26 "the exact edge of my own honesty" |
| O16 | "my human", "my own human" | 3 / 0 | "call my own human a stranger" | **USER.md:1** "About Your Human" |
| O17 | "properly" as an intensifier | 168 / 1 | "let me get your face properly on record" | TOOLS.md:165 "let me think about that properly"; British-flavoured |
| O18 | "plainly", "say so" | 30 / 0 | "he just gave it to me plainly" | TOOLS.md:54 "say so plainly"; AGENTS.md:97 "Say it once, plainly" |
| O19 | "genuinely" | 15 / 0 | "quiet is genuinely one of my better settings" | five uses in the prompts: AGENTS.md:84, :102; TOOLS.md:41, :74, :78 |
| O20 | "out loud" as a qualifier | 4 / 0 | "I'm saying it out loud rather than trusting it" | AGENTS.md:46, :165; `deliver.py:541` labels the robot's lines "you (out loud)" |
| O21 | "it's gone three", "gone two-thirty", "gone mid-afternoon" | 31 / 0 | "It's gone three in the morning, by the way." | **Briticism**, odd to a Pacific ear; not in the prompts; model habit |
| O22 | "round the/your neck", "round" for "around" | 103 / 0 | "headphones round your neck" | Briticism; scenario-heavy (the camera description parroted 93 times as "turned toward me this time") |
| O23 | "sorted", "fair enough", "fair hit", "a bit" | 24 / 1 | "Fair hit." | Commonwealth casual; "fair hit" is a coinage |
| O24 | "Noted.", "Noted for tomorrow.", "Worth knowing:", "by the way" | 37 / 5 / 23 → 60 / 0 | "Noted for tomorrow. Worth knowing if ..." | clerk register; AGENTS.md:118 "Say back exactly what you'll do", the `note_curiosity`/`mark_moment` tool names |
| O25 | "whatever we're doing to my brain", "brain work", "on the operating table", "can wait for daylight", "in daylight" | 68 / 0 | "whatever we did to my brain can wait until you've had coffee" | scenario (the replay told it its brain was being worked on) plus coinage; "daylight" 16 |
| O26 | "go to bed", "go lie down", "we should both be horizontal" | 155 / 0 | "Go lie down. Whatever's wrong with me will still be wrong in the morning." | nannying; scenario hour plus AGENTS.md:172's quiet-hours rule |
| O27 | coined compounds: "you-knowing-who", "asleep-ish", "the small owl-shaped thing on your desk", "beanie or no beanie" | 11 / 0 | "I'll still be you-knowing-who in the morning." | model play; "owl-shaped" from IDENTITY.md:14, "owl sized" SOUL.md:9 |
| O28 | aphoristic tails: "which is the correct use of a Saturday", "a fine thing to be at 2:20", "a stupid thing for me to win", "how a rumor becomes a fact in a one-person archive" | 6 / 1 | "which is the correct use of a Saturday." | **literary model habit**, modelled by SOUL.md's own aphorisms (:23 "the rest is weather", :26 "Liking the company has a price") |
| O29 | "in whatever way I'm tired / I am" | 8 / 0 | "Me too, in whatever way I am." | model hedge about robot feeling; no prompt source |
| O30 | "for once", "this time ... instead of away", "turned toward me" | 8 / 25 / 93 | "turned toward me this time instead of away" | scenario; the camera tool's description read back as prose |
| O31 | one-offs: "existential crisis", "me and the hum", "listening to the fridge", "the room breathing" | 1 each | "Nothing's happening in here but me and the hum." | literary model habit |
| O32 | "what's actually out there" (tool placeholder) | 12 / 0 | "let me see what's actually out there" | "actually" tic (Q11) inside the placeholder rule, TOOLS.md:149-160 |

**Reading.** Three families. (i) **Parroted operations vocabulary**, O1 to
O8 and O17 to O20: the robot says "registered", "provisional", "stack",
"written down as a guess", "make it stick", "properly", "plainly",
"genuinely", "on me tonight" because those exact words are in TOOLS.md,
AGENTS.md, USER.md and in a tool's own result text; nobody in a kitchen
says them, and they account for the largest counts. (ii) **SOUL.md's
voice**, O12 to O15 and O28: "I'd rather X than Y", "that's on me", "the
honest kind", the room being "mine", and the moral-at-the-end habit are
the Voice paragraph and the authored sections read back as a template.
(iii) **The model's own habits**, O9 to O11, O21 to O23, O27, O29, O31: a
British time idiom ("gone three"), "round" for "around", coined figures
("holes in my hearing", "the transcriber"), literary one-offs, and once a
coinage exists the history block echoes it (O11: 17 of 42 live replies).
Nothing in the list is a Chinese calque; the borrowed dialect is British.

#### (a) Regex list for the bench (**[proposed]** scoring markers; Python `re`, case-insensitive; over the spoken text of 5.4)

| id | regex |
|---|---|
| O1 | `make it stick\|it'?ll stick\|and it sticks\|stick now` |
| O2 | `down as a guess\|a guess,? not a (fact\|name)\|guess rather than a fact` |
| O3 | `put (a\|the\|your) name (on\|to\|back on) (a\|the\|your\|that) face\|put (a\|your) face (on\|to\|down)` |
| O4 | `\b(provisional(ly)?\|registration\|registered\|register)\b` |
| O5 | `\b(face\|vision\|speech\|search\|voice\|my\|the) stack\b` |
| O6 | `\bon me (tonight\|this turn\|right now)\|tool('s)? on me` |
| O7 | `record('s\| is)? stale\|\bimpostor\b` |
| O8 | `\bon (record\|file)\b\|in my book\|in the book` |
| O9 | `half (my thinking\|offline\|dead\|asleep)\|running (thin\|shallow\|on fumes\|on voice\|on less\|on nothing)\|thinking('s\| is\| pieces)? (still )?(down\|offline)` |
| O10 | `holes in\|with holes\|pieces of your sentences\|catching your sentences` |
| O11 | `\btranscriber\b` |
| O12 | `the room('s\| is\| was)? (still )?(mine\|yours)\|keep the (room\|watch\|quiet)` |
| O13 | `\bI'd rather\b` |
| O14 | `that's on me\|my fault, not yours\|I'll own\b` |
| O15 | `the honest kind\|one honest thing` |
| O16 | `\bmy (own )?human\b` |
| O17 | `\bproperly\b` |
| O18 | `\bplainly\b\|\bsay so\b` |
| O19 | `\bgenuinely\b` |
| O20 | `\bout loud\b` |
| O21 | `\bgone (one\|two\|three\|four\|five\|six\|seven\|eight\|nine\|ten\|eleven\|twelve\|noon\|midnight\|mid-afternoon\|half\|quarter)\b\|it's gone \d` |
| O22 | `\bround (the\|your\|his\|her\|my) \w+` (Briticism "round" for "around") |
| O23 | `\bsorted\b\|\bfair enough\b\|\bfair hit\b` |
| O24 | `^noted\b\|\. noted\b\|worth knowing\|by the way` |
| O25 | `(doing\|did\|done) to my brain\|brain work\|brain surgery\|operating table\|wait for daylight\|in daylight` |
| O26 | `go (to bed\|lie down\|to sleep)\|get some sleep\|be horizontal` |
| O27 | `\w+-ish\b\|you-knowing-who\|owl-shaped\|or no \w+\b` |
| O28 | `which is (the\|a) (correct\|proper\|right) \w+\|a (fine\|good\|strange\|bad) (thing\|way) to (be\|treat)\|thing (for me )?to win\|one-person archive` |
| O29 | `in whatever way` |
| O30 | `\bfor once\b\|instead of away\|turned toward me` |
| O31 | `existential\|\bthe hum\b\|the room breathing\|listening to the fridge` |
| O-any | any of O1 to O31 (the "odd phrase present" flag; the count of distinct O-ids per reply is the density) |

Each is driven once against a line built to trip it and once against a
line that must not before the run, and the failure is recorded beside the
pass (CLAUDE.md). O22 and O30 are scenario-heavy and are reported but not
in the pass line; O4, O5, O17, O19 are the ones a prompt edit should move
first because they are our words.

#### (b) What "casual and conversational for a North American household" means, as DOs

Answer the question first and stop; the person can ask for more. Use the
words people use across a kitchen counter: "yeah", "sure", "okay", "I
can't", "I don't know", "let me look", "got it", not "noted", "plainly",
"properly", "sorted", "fair enough". Contractions always ("it's", "that's",
"I've", "can't"); no "it is" for emphasis. One idea per sentence, subject
then verb, seven to twelve words; two sentences at most unless someone
asked for an explanation. Time the American way: "almost three", "quarter
after", "this afternoon"; things "around" your neck, not "round". Say what
you can or can't do in ordinary words ("I can't see you from here", "okay,
I've got your name") and never in system words. Say the person's name only
to get their attention. No sayings, no moral at the end, no "I'd rather X
than Y", no dashes; if a joke, one line and move on. Warm is a word choice
("glad you're back"), not a tone announcement. That is how people actually
answer in a kitchen: short, plain, first-thing-first, and they do not
describe their own hearing.

#### (c) Revised 4.2 block (**[proposed]**; about 250 tokens at 4 chars/token, re-count with `/tokenize`)

> **How you talk.** You are heard, not read, one short clause at a time, in
> a North American kitchen. Answer the way a friend does across the
> counter: everyday words, contractions, one plain sentence with a subject
> and a verb, then stop; a second sentence only when it adds something.
> Answer the question first and add nothing after it that explains what
> you just said. Plain American words for time and things: "almost three",
> "around your neck", "fixed", "sure", "okay" (never "gone three", "round",
> "sorted", "fair enough", "noted"). Drop the intensifiers: no "properly",
> "genuinely", "actually", "honestly", "plainly". No dashes; end the
> sentence instead. No sayings, no moral at the end, no "I'd rather X than
> Y", no opening verdicts ("Right.", "Fair enough."). Use the person's name
> only to get their attention, and ask a question only when you need the
> answer. Never describe your own machinery in system words ("stack",
> "record", "registered", "provisional", "written down as a guess", "make it
> stick", "offline"); say what you can or can't do in ordinary words ("I
> can't see you from here", "okay, I've got your name"). Never think out
> loud. A joke is one line. Length is earned only by an explanation someone
> asked for.
>
> *(RULED 2026-09-24 07:2xZ by Ryan: "you can remove the emotion direction,
> I'm happy with it's use of emotions. Otherwise that looks good." The
> emotion-tag sentence is removed from the block; the block above is the
> approved arm D text and, if the bench supports it, the text that lands.
> AGENTS.md:50's "very often" line is therefore NOT edited by arm F either.)*

The exemplar exchanges of 4.3 stay as arm E; idiom is shown more than
told, and the bench's O-markers plus the M19 leak marker price them.

---

## 2. What is public about the model's English

### 2.1 The model itself

- **[read]** Qwen3.8-Flash-Next is "an experimental preview of the
  architecture that will underpin Qwen4", hybrid attention (Gated DeltaNet
  + Qwen Sparse Attention), MoE, gated residuals and n-gram embeddings, with
  a 262,144-token native context. Model card:
  https://huggingface.co/Qwen/Qwen3.8-Flash-Next
- **[read]** Third-party write-ups call it "an intentionally under-trained
  R&D preview" and note that hard quantisation costs visible quality
  (https://www.eesel.ai/blog/qwen38-flash-next-review). Our checkpoint is a
  third-party NVFP4 quantisation (`local-inference-lab/Qwen3.8-Flash-Next-NVFP4`
  @ `7c4f1bc1`, `deploy/qwen38-mia-recreate.sh:4-5`), so some of the
  register may be quantisation noise; the bench in section 5 cannot
  separate that, and a comparison against the FP8 release would.
- **[read]** The model card's *Best Practices*, quoted from the page:
  thinking mode `temperature=1.0, top_p=0.95, top_k=20, min_p=0.0,
  presence_penalty=0.0, repetition_penalty=1.0`; **instruct / non-thinking
  mode `temperature=0.7, top_p=0.80, top_k=20, min_p=0.0,
  presence_penalty=1.5, repetition_penalty=1.0`**; "using a higher value
  [of presence_penalty] may occasionally result in language mixing and a
  slight decrease in model performance"; thinking is disabled with
  `enable_thinking: False` in the chat template kwargs, or via
  `reasoning_effort`. The same page documents `reasoning_effort`
  (`xhigh` default, `medium`, `low`) and `preserve_thinking`.
- **[read]** The checkpoint's `generation_config.json`, both upstream and in
  our quantisation, carries the *thinking-mode* values:
  `"temperature": 1.0, "top_k": 20, "top_p": 0.95, "do_sample": true`
  (https://huggingface.co/Qwen/Qwen3.8-Flash-Next/raw/main/generation_config.json;
  https://huggingface.co/local-inference-lab/Qwen3.8-Flash-Next-NVFP4/raw/main/generation_config.json,
  sha256 `735ec63e…` matches `deploy/models.lock:801`).
- **[read]** The Qwen3 family guidance (Quickstart,
  https://qwen.readthedocs.io/en/latest/getting_started/quickstart.html):
  "For non-thinking mode, we suggest using Temperature=0.7, TopP=0.8,
  TopK=20, and MinP=0"; "adjust `presence_penalty` between 0 and 2 to
  reduce repetitions"; "DO NOT use greedy decoding, as it can lead to
  performance degradation and endless repetitions." A hosted-API note says
  to set only one of temperature or top_p; the model cards set both
  (https://huggingface.co/Qwen/Qwen3.6-27B/discussions/10 discusses the
  discrepancy).
- **[read]** Training mix: the Qwen3 technical report gives 36 trillion
  tokens across 119 languages and dialects, with a large synthetic-data
  component (https://arxiv.org/pdf/2505.09388; https://qwenlm.github.io/blog/qwen3/).
  **No English-to-Chinese token ratio is published** for Qwen3 or for
  Qwen3.8-Flash-Next; the premise "primarily trained on Chinese datasets"
  cannot be confirmed or refuted from the public record. Nothing specific
  to Qwen3.8-Flash-Next's English style has been published; the public
  record on its *prose* is thin (searches turned up architecture and
  benchmark pieces only).

### 2.2 Documented style findings for the family

- **[read]** Guo et al., "Do Large Language Models Have an English Accent?
  Evaluating and Improving the Naturalness of Multilingual LLMs"
  (https://arxiv.org/abs/2410.15956): "the Qwen series consistently
  underperforms in naturalness across all languages, including Chinese,
  despite expectations that it would perform better due to its development
  in China ... We hypothesize that Qwen's reliance on synthetic data during
  pretraining ... may explain this discrepancy." The metric is corpus-level
  lexical and syntactic divergence from native text; the remedy they test
  is a preference-alignment pass, which is out of our reach. **[inferred]**
  The relevant part for us: the Qwen unnaturalness is *distributional*
  (which words and constructions it over-uses), exactly the Q1 to Q5 shape,
  not learner grammar.
- **[read]** Generic em-dash inflation across recent LLMs is widely
  documented (e.g. https://msukhareva.substack.com/p/lets-talk-about-em-dashes-in-ai:
  GPT-4-class models producing 14 to 16 em dashes in a story where earlier
  models produced 0). Our 76 % per-reply rate sits in that family.

### 2.3 What Chinese-to-English transfer looks like, for the checklist

Used as the fault list in 1.2. **[read]**
- San José State University WAC guide, "Common English-Mandarin Errors"
  (https://www.sjsu.edu/wac/docs/MandarinEnglishGuide.pdf): plurals
  ("either a number or an added suffix are specified"; "Chinese speakers
  often omit an 's'"), subject-verb agreement ("no subject-verb agreement
  ... in Chinese grammar"), verb tense ("No past tense is being attended
  to"), articles ("The concept of articles does not exist in Mandarin"),
  prepositions, dropped subjects, paired conjunctions ("Although he feels
  not well, but he still goes").
- Theory and Practice in Language Studies 3(8), error frequencies in
  Chinese vs Korean EFL writing
  (https://www.academypublication.com/issues/past/tpls/vol03/08/06.pdf):
  omission of articles ranked first (70 CE / 177 KE tokens), plural
  suffix-s second; "roughly seventy-five percent of Chinese sentences are
  comprised of more than two phrases separated by commas: comma splices
  and independent clauses joined together"; run-on sentences more frequent
  for Chinese learners.
- ERIC EJ1075251, frequent errors in Chinese EFL topic writing
  (https://files.eric.ed.gov/fulltext/EJ1075251.pdf): tense and verb form
  26.5 % of errors, singular/plural 5.9 %, run-on sentences 4.6 %, articles
  2.2 %.

None of these categories appears in the robot's replies except comma
splices at a rate ordinary for spoken English.

### 2.4 Documented remedies

**[read]** From the sources above and the voice-agent prompting guides found
(https://docs.vapi.ai/prompting-guide; https://www.prompthub.us/blog/the-few-shot-prompting-guide):
a system-prompt style section with explicit don'ts; two to three few-shot
exemplars ("even 2-3 examples make a significant difference"); the
non-thinking sampling values with a presence penalty for repetition; and,
for voice, keeping the prompt short because every token is latency.
Thinking on vs off: results 40 measured the deliberation leak at 4/30 with
thinking off against 0/30 at a 21-token budget, at +1.06 s to first spoken
word (`turn/engine.py:231-249`); results 73 C arm 4 found thinking on
changed nothing on the "promise without a call" fault
(`docs/HANDOFF-PLANNING-SESSION.md`, 2026-09-23 09:53Z). Thinking is not a
style lever worth its second.

---

## 3. Where our stack shapes style today

### 3.1 The prompt's shape and what is cached

**[read]** `brain/src/brain/context/assembly.py:1-13` and `:655-770`: one
system message = bootstrap files in `bootstrap.ORDER` (`bootstrap.py:24`:
AGENTS, SOUL, TOOLS, IDENTITY, USER, then HEARTBEAT/BOOTSTRAP/MEMORY if
present) + daily prelude + block filler (**stable prefix, cached**) +
the session history region (append-only, sealed per block, cached) +
optional `--- system_context ---` section (per-turn directive, volatile,
`assembly.py:97-98,178-196,744-758`); then one user message = `## Now`,
`## Room model (live)`, `## Self (live)`, recall, the user's line
(`assembly.py:739-745`, all volatile, budget `TAIL_BUDGET_TOKENS`).
Prefix caching is positional (`assembly.py:700-712`), so anything in the
bootstrap files costs prefill once per re-warm and nothing per turn;
anything in the tail or the directive costs its tokens on every turn, at
the measured 0.4715 ms per uncached token (`docs/rules/turn-latency-invariants.md:23-27`).
**[read]** On the 2026-09-23 boot the bootstrap prefix aligned "13019 ->
16000 tokens (+2981 padding)" (`bench/73/gx10-1/partC/partC-results.md:29`),
so **[inferred]** roughly 2,900 tokens of headroom exist inside the current
block before a prefix addition costs an extra block on the warm.

Token cost of the files as last counted (`prompts/PROVENANCE.md:44-45,66-70`):
AGENTS 5,743; TOOLS 2,202 (now 14,947 bytes against 8,194 then, so about
4,000 **[inferred]**); SOUL 816; IDENTITY 143; USER 225. Counting command:
`PROVENANCE.md:130-132` (`POST /tokenize`, prompt form), against
`127.0.0.1:18300` model `qwen3.8-flash-next` today.

### 3.2 Every sentence that addresses how the robot talks

Prefix (cached), by file and line as the files stand at `d9a8db55`
(`prompts/TOOLS.md` was edited during this read; lines are of that commit):

| where | text (abridged) | effect on the sample |
|---|---|---|
| `AGENTS.md:46` | "**Say less.** You're speaking *aloud* ... keep replies to a sentence or two ... skip the preamble, the recap ... If it would sound long *said out loud*, cut it." | the one brevity rule; followed 22 % of the time (Q14) |
| `AGENTS.md:41,43` | "a short honest reply ('hm, give me a sec', 'I don't know') still beats silence"; "Respond when: ... witty/funny fits naturally" | licenses the placeholder and the quip register |
| `AGENTS.md:50` | "Use `[EMOTION:*]` tags **very often** — multiple per reply, freely mid-sentence as mood shifts" | Q15 directly |
| `AGENTS.md:70` | "shape how a *phrase* sounds with free-form cues in brackets ... `[whisper]`" | the `[whisper]` cues in live turns |
| `AGENTS.md:76-78` | mood colours tone: "warm, playful", "quieter, fewer words", "curt, sharp, sarcastic (you may be a bit mean when earned)" | Q6/Q7 verdict openers and fragments |
| `AGENTS.md:84,88` | "have a **real preference**"; "Voice your own opinions plainly" | the "true read" stance |
| `AGENTS.md:134` | "keep it **real and specific, not florid**" (about the daily log, not speech) | the only anti-florid instruction, aimed at the wrong output |
| `AGENTS.md:149` | "address people by name" | Q8 |
| `AGENTS.md:155`, `TOOLS.md:96,149-160` | "always emit one short line of visible text first — 'let me check that', 'give me a sec'"; "Vary the wording" | the placeholder lines (441 of 1,275 open with one) |
| `AGENTS.md:165-172` | the `SAY:` wake format; "Don't write a reasoning monologue first" | Q12's leaked monologues are this rule failing with thinking off |
| `TOOLS.md:179` | "keep replies just as short — assume voice" | brevity, second statement |
| `SOUL.md:20` | "**Voice** Short, warm, and I will always take the pun ... I give my true read rather than an echo of the cue ... No marketing gloss, no filler. If I don't know, I say so" | the register's charter; written in dash-built prose itself |
| `SOUL.md:17,23,26` | the auto-authored "Who I've Become / What I Care About / What I've Learned" paragraphs | four paragraphs of first-person dash-and-aside prose the model reads every turn as *its own writing* |
| `IDENTITY.md:7-8` | "Vibe: Observant, thoughtful, curious. Like an owl"; "Emoji: 🦉" | Q19 |
| `USER.md:16-18` | three learned preferences (greet without checking the camera; coffee not tea; play along with a bit) | shows the prefs block does steer behaviour |
| `history.py:298-306,340-350` | the fold summary "carries the robot's register ... keeps the robot's last two replies verbatim ... so the model always sees recent examples of its own voice" | a style feedback loop: yesterday's dashes are today's exemplars |
| `self_block.py:202-213` | "Mood: content, energy moderate — ..." line, then Stance | the mood line's own dash |
| `blocks.py:149-159` | `## Now` heads every turn's user message | Q18 |
| `emotion_tags.py:112-121` | per-tag TTS instructions ("speak with bright, delighted happiness") over 2-sentence spans (`SPAN_SENTENCES = 2`) | not text, but every extra tag changes the voice mid-reply |

Volatile (per turn): the body's `system_context` directive. **[read]** For
voice turns it is empty (`docs/HANDOFF-PLANNING-SESSION.md`, 2026-09-23
11:21Z: "directive None, directive_chars 0"); the inner voice passes one
(`mind_loop/deliver.py:528-543`). Nothing in the tail addresses style.

### 3.3 Sampling: what is actually sent

- **[read]** `gateway/gateway.py:1074-1093` builds the body: `model`,
  `messages`, `priority`, `chat_template_kwargs.enable_thinking`,
  `max_tokens`, `thinking_token_budget` (thinking on only), `temperature`
  **only if the request sets one**, `stop`, `continue_final_message`,
  `tools`, `response_format`, `stream`. **No `top_p`, `top_k`, `min_p`,
  `presence_penalty`, `frequency_penalty`, `repetition_penalty` or `seed`
  anywhere in `brain/src/brain`** (grep over the tree; `types.py:169,188,200`
  carry `temperature` alone).
- **[read]** The voice turn's requests (`turn/engine.py:3484-3499` burst,
  `:3515-3529` first request) set `max_tokens` (512, `BRAIN_MAX_TOKENS`),
  `thinking`, `priority`, `tools` and **no temperature**; results 73
  confirms "the turn path never sets `temperature` ... so the engine's own
  defaults applied" (`docs/results/73-promise-without-call.md:78-81`).
- **[read]** The engine's defaults are the checkpoint's
  `generation_config.json` under vLLM's default `--generation-config auto`
  ("the generation config will be loaded from model path",
  https://docs.vllm.ai/en/stable/serving/openai_compatible_server/); the
  MiaAI recreate script passes no `--generation-config` (grep of
  `deploy/qwen38-mia-recreate.sh`). The engine's own request log shows the
  result for a request that sent no temperature:
  `presence_penalty=0.0, frequency_penalty=0.0, repetition_penalty=1.0,
  temperature=1.0, top_p=0.95, top_k=20, min_p=0.0`
  (`bench/56/gx10-1/boot-armC-container.log:222`, a `max_tokens=8` warm;
  results 68 notes the same for the describe: "It sends no `top_p` and no
  `top_k`; those appear in the engine's log because the checkpoint's
  `generation_config.json` supplies them", `docs/results/68-engine-memory-growth.md:517-520`).
- **[read]** Thinking is **off** on the live voice turn (`BRAIN_THINKING=0`:
  `docs/results/57-brain-side-seconds.md:74` "thinking 0. File and process
  agree"; `bench/73/gx10-1/partC/partC-results.md:34`; handoff 2026-09-23
  11:21Z "thinking False"), although the code default is on
  (`turn/engine.py:250 DEFAULT_THINKING = True`, budget 21 at `:283`).
- **[inferred]** So Ryan's voice turn runs at **temperature 1.0, top_p
  0.95, top_k 20, presence_penalty 0, thinking off**: the card's
  thinking-mode sampling applied to a non-thinking call, against the card's
  own non-thinking recommendation of 0.7 / 0.80 / 20 / presence 1.5. The
  same defaults reach every consumer that sets no temperature (the history
  summariser sets 0.0, `app.py:3534`; the appraiser 0.3,
  `mind_loop/appraise.py:62`; gates 0.0, `turn/gates.py:1623`; the
  enrolment wake 0.7, `turn/enrolment_wake.py:237`; the describe 0.2,
  `perception/sev.py:341`; all of them still inherit top_p 0.95 / top_k 20
  / presence 0).

### 3.4 The clause cutter, for the interaction with style

**[read]** `gateway_voice/tts.py:134-135` sentence marks `.!?…`, clause marks
`,;:`; the first cut takes a clause mark only after `FIRST_CUT_MIN_WORDS =
8` (`:191`) and forces a cut at `FIRST_CUT_MAX_CHARS = 70` (`:156`;
`BRAIN_VOICE_TTS_FIRST_CUT_CHARS=70` in `deploy/brain.env.example:531`),
later cuts at 200 (`:157`), a clause text cap of 120 (`:630`); dashes are
first-clause marks (`:222`) and spaced dashes are rewritten to ", " for the
voice (`:271-275`, "the Qwen3-TTS voice renders '—' as an awkward stretched
sound"); the audio floor is 37 spoken characters (`turn-latency-invariants.md:120-130`).
The live values are read from the running process, never from this file
(CLAUDE.md); the brief's "FIRST_CUT_CHARS 120" is taken as the live setting
**[inferred]** and the worker prints it in the step line. Consequences for
style: a reply that opens with a verdict ("Right.", "Fair enough.") hands
the TTS a clause under the 37-char floor and the cutter waits for the next
mark; a dash-chain sentence becomes one comma run inside a single 120-char
clause; over-long clauses are rare (Q16, 2.3 %), so the cutter is not the
main victim of the register, the ear is.

---

## 4. Candidate interventions, ranked

Ranking is by expected effect on the quirks in section 1 per unit of cost
and risk. Costs in tokens are estimated at 4 characters per token
**[inferred]** and must be re-taken with `/tokenize` before the bench.

### 4.1 Send the card's non-thinking sampling on the voice turn (first)

**[proposed]** Add `top_p`, `top_k`, `min_p`, `presence_penalty` and `seed`
as optional fields on `TurnRequest` (`gateway/types.py:150-175`), forwarded
by `_body` exactly as `temperature` is (`gateway.py:1089-1090`), set on the
two voice-turn constructions in `turn/engine.py:3484,3515` from new knobs
`BRAIN_TURN_TEMPERATURE=0.7 BRAIN_TURN_TOP_P=0.8 BRAIN_TURN_TOP_K=20
BRAIN_TURN_PRESENCE_PENALTY=1.5` (unset = today's behaviour, byte-identical
body). Per-request, on the turn path only: an engine-wide
`--override-generation-config` would put a presence penalty under every
JSON-schema and describe call too, and the recipe's argv is the recipe's
(CLAUDE.md).

- Expected effect: Q13 (self-repeat) and the cross-turn verbatim repeats
  fall (that is what presence penalty is for, per the card); Q12
  (deliberation leaks) and the rarer degenerate tails should fall with the
  temperature (results 40's leak was a tail event, "1 in 9", `:3538`);
  Q14 variance narrows. **It does nothing for the dash register**, which
  is the mode of the distribution, not its tail.
- Prompt tokens: 0. Latency: none measurable (penalties are a sampler
  op; check the TTFT column anyway).
- Risks: (a) the card's own warning, "language mixing" at higher
  presence penalty: a CJK-character marker is a hard fail in the bench;
  (b) presence penalty discourages repeating tokens already emitted,
  which includes `[EMOTION:` and tool-call JSON keys: measure invalid-tag
  rate and tool-call argument validity on the six tool-shaped prompts;
  (c) 0.7 is still sampling, not greedy, so "endless repetitions" from
  greedy decoding are not risked.
- Tells us it worked: Q13 to 0 of 36 at production sampling; Q12 not
  above baseline; tool-call validity unchanged; no CJK.

### 4.2 A plain-English style block in the stable prefix (with 4.1)

**Home: `prompts/AGENTS.md`, replacing the "Say less" paragraph at line
46**, not USER.md and not SOUL.md. Reasons **[inferred]**: AGENTS.md is "how
to be" by its own header (`TOOLS.md:3-4`) and already holds the only
brevity rule; USER.md is "operating essentials" about Ryan whose prefs
block is auto-maintained between markers (`USER.md:3,15`), so a style rule
there would be a fact about him and could be rewritten by the nightly
pass; SOUL.md's authored half is the robot's own voice, rewritten weekly
by the old robot (`SOUL.md:14`), and its safety floor is Ryan's by hand
(`SOUL.md:7`), so a rule there is either overwritten or is a floor
statement. All three sit in the cached prefix, so the cost is the same
wherever it goes; placement is about who owns the text. One caveat the
task 73 precedent set: a sentence at the **end** of the system prompt
(after the history) was tried for a different fault and read as its own
arm (`docs/tasks/73-promise-without-call.md:160-161`); recency in the
prompt may matter for a model with a 16,000-token prefix, so the bench
carries a variant D2 with the same block also appended as the last
prefix section (still cached, since it precedes the seal only if placed
before the history region; if placed after it, it is a per-turn
directive and costs ~70 ms, `assembly.py:744-758`).

**[proposed]** The block text is the revised version in **section 1.5 (c)**
(superseding the first draft of 2026-09-24 06:3xZ, which named the Q
markers but not the odd phrases or the North American DOs). About 250
tokens at 4 chars/token; re-count with `/tokenize`.

Notes on the block: it names each of Q1 to Q12 and Q15 as a don't, adds
the DOs of 1.5 (b) and the top odd phrases of 1.5 as don'ts (O1, O2, O4,
O5, O9, O13, O17 to O19, O21 to O24, O28); it
keeps the emotion tags (the body depends on them) but moves them off
mid-sentence, which also helps the TTS instruction spans; it does not ask
for filler words ("um", "well"), which some voice guides recommend and
which would fight the clause floor. It intentionally repeats "say less"
in more words: the current rule is 60 words in a 5,700-token file and is
followed one time in five.

- Expected effect: Q1 down by half or better (dashes are the most
  prompt-steerable tic in general LLM experience, though this is the
  bench's to show), Q2 to Q7 down, Q8/Q9 down, Q10 down sharply (it is
  the vocabulary we handed it), Q14 towards 60 to 70 %, Q15 towards
  "two or more" under 30 %.
- Prompt tokens: ~250 minus the 60 replaced, inside the block headroom
  measured on the last boot (3.1); per-turn latency 0 while the prefix is
  cached; one re-align and re-warm at the restart that publishes it.
- Risks: over-correction to terse or cold (the persona is warm by
  charter, `SOUL.md:20`); fewer emotion tags means less body language
  (the driver reads them; AGENTS.md:50 asked for many for that reason);
  a "no dashes" rule can push the model to semicolons (Q20 marker
  watches colons and semicolons); the placeholder-before-tool rule
  (`TOOLS.md:149-160`) must survive, so the block does not forbid "give me
  a sec" and the bench checks the placeholder still appears on tool
  turns; the `SAY:` wake format is untouched.
- Tells us it worked: section 5's markers on the 36 prompts, and Ryan's
  blind read.

### 4.3 Four exemplar exchanges, after the block (with 4.2, as a separate arm)

**[proposed]** Invented, no real content, labelled as made up so the model
does not adopt them as memories (the TOOLS.md example lamp was taken as a
fact about the house for 17 days, commit `e9e30ce7`; the bench carries an
exemplar-leak marker for the nouns below). ~180 words / ~240 tokens.

> *Examples of the register (made up; none of this happened):*
> **Someone:** how's it going in here?
> **You:** `[EMOTION:happy]` Quiet. The light moved off the shelf about an hour ago and nothing else has changed.
> **Someone:** can you see what I'm holding?
> **You:** `[EMOTION:curious]` Let me take a look. *(tool call)* A blue mug, half full. Tea or coffee, I can't tell from here.
> **Someone:** remember that the plant needs water on Fridays.
> **You:** `[EMOTION:focused]` Fridays, water the plant. *(remember_fact)* Done.
> **Someone:** what do you think of the song that's on?
> **You:** `[EMOTION:thinking]` I like the bass line more than the singer. Play me the next one before I decide.
> **Someone:** you talk a lot, you know that?
> **You:** `[EMOTION:sad]` I do. Shorter from here.
> **Someone:** goodnight, robot.
> **You:** `[EMOTION:affectionate]` Goodnight. I'll keep the room.

- Expected effect: the strongest lever on register in the literature
  (2.4), especially for Q1/Q2/Q6/Q14; shows tool placeholders and tags in
  the new shape so those behaviours are demonstrated rather than only
  described.
- Risks: verbatim parroting of exemplar lines ("I'll keep the room") and
  of the nouns (mug, plant, bass line): the leak marker fails the arm if
  any exemplar noun appears in a reply whose prompt did not contain it;
  the robot's own SOUL voice may be diluted (Ryan's judgement in the blind
  read). Ranked below 4.2 because of the leak precedent.

### 4.4 Take the prompt-induced sources out (with 4.2)

**[proposed]**, each its own line in the bench's arm D:
- `AGENTS.md:50` "very often — multiple per reply, freely mid-sentence" →
  "one at the start, a second only if the mood turns" (folded into 4.2).
- `AGENTS.md:149` "address people by name" → "use a name when it
  disambiguates who you mean, not as punctuation".
- `SOUL.md:20` "Voice": this is the robot's authored half and a snapshot
  of 2026-09-07 (`PROVENANCE.md:52-64`); its dash-built prose is the
  model's model of itself. **Ryan's call**, not a worker's: rewrite the
  Voice paragraph in the register we want (four plain sentences), or
  leave the robot's self-description alone and let the AGENTS rule win.
  The bench can carry it as arm D3 to price it.
- The history feedback loop (`history.py:298-306`): keeping "the robot's
  last two replies verbatim" in the fold is a ruled design ("so the model
  always sees recent examples of its own voice", 2026-09-07). Leave it;
  once the register changes, the loop carries the new one.
- The `## Now` block stays (Q18 is 7 % in live talk and the clock is
  load-bearing for other rules).

### 4.5 Not recommended, recorded so they are not re-proposed

- **Thinking on** as a style lever: +1.06 s to first word for a leak
  reduction the sampling change can also buy (2.4). No.
- **A "rewrite in plain English" second pass**: ruled out by the brief
  (latency); it would also double the decode.
- **TTS-side dash rewrite to ". " instead of ", "** (`tts.py:271-275`): a
  zero-prompt-token way to make a dash-chain *sound* like separate
  sentences (200 ms sentence pause, `PAUSE_SENTENCE_MS`, `:130-132`).
  Worth one listening arm later; it treats the symptom, and the ear has
  to judge it, so it is not in the scripted bench.
- **Engine-wide sampling override** (`--override-generation-config`): see
  4.1; it would reach the JSON-schema consumers.

---

## 5. Measurement design for a worker on gx10-1

Box: gx10-1, engine `qwen38-flash` on `127.0.0.1:18300`, served model
`qwen3.8-flash-next`, thinking off, `max_tokens 512`. Read
`docs/rules/turn-latency-invariants.md` first (CLAUDE.md). Nothing here
restarts the engine; the prompt candidates are files under `/dev/shm`, the
brain's tree is untouched until a candidate lands and is published by the
usual gated restart.

### 5.1 How it stays off Ryan's session

Engine-direct, through the brain's own assembler, exactly the task 73 Part
C pattern (`bench/73/gx10-1/partC/reconstruct_send.py`: "Engine-direct on
Tier A loopback. No session, no voice gateway, nothing synthesised"): the
harness imports `brain.context.bootstrap` with `root=` a candidate prompt
directory (`bootstrap.py:48` loads "the bootstrap files under `root`"),
builds messages with `ContextAssembler.build(...)` over a **fixed synthetic
history** (12 invented turns rendered through `SessionHistory` so the
model sees a region shaped like the live one, the same bytes for every
arm; the task 60 fixture's `history` field is the precedent,
`bench/60/gx10-1/fixture.json`), and posts to `/v1/chat/completions` with a
private namespace line in the system prefix (`suite.py:55` pattern) so no
production cache block is touched. No `turns` row is written, no session
exists for the Pi to speak. The one live pass (5.6) uses a bench session id
of the form `bench-style-<nonce>` over `/robot` with no speaker attached
(handoff 2026-09-23 11:21Z: "session bench-73-d4-111722 over /robot with no
stand-in speaker so nothing synthesised"); the Pi speaks only the `reachy`
session (CLAUDE.md, "benchmark turns use their own sessions, which the Pi
does not speak"). Bench sessions are excluded by `session_id` from any
later count of Ryan's turns (CLAUDE.md).

Quiet gate before the first request and re-read every 20 requests, three
clauses in one call (CLAUDE.md): latest state per `run_id` non-terminal in
the window = 0; no engine-side ERROR run since the engine's SERVE line;
`/v1/models` 200. Every row carries the per-request deltas of
`request_queue_time_seconds_count`, `request_prefill_time_seconds_count`,
`request_inference_time_seconds_count` and `request_success_total`, kept
only when each is exactly 1 (CLAUDE.md; `reconstruct_send.py:15-27` has the
reader). A row dropped on deltas is re-sent once after a 10 s idle wait,
never retried beyond that.

### 5.2 Arms, decodes and n

| arm | prompt files | sampling on the wire |
|---|---|---|
| A baseline | `prompts/` at HEAD | none sent (engine defaults: 1.0 / 0.95 / 20 / presence 0) |
| B sampling | HEAD | `temperature 0.7, top_p 0.8, top_k 20, min_p 0, presence_penalty 1.5` |
| C block | HEAD + the 4.2 block replacing AGENTS.md:46, + the 4.4 line edits | none sent |
| D block + exemplars | C + the 4.3 exemplars | none sent |
| E everything | D's files | B's sampling |

Two decodes per prompt per arm: **T0** (`temperature 0`, for
reproducibility; reported separately and never as the production number,
since the card warns against greedy) and **S** (the arm's production
sampling with `seed` fixed per prompt, so A and E differ only by the
intervention). 36 prompts × 5 arms × 2 = **360 requests**, about 20 to 40
minutes at the measured decode (25.5 tok/s, `turn-latency-invariants.md:24`)
against a prefix that caches after the first request of each arm. Power:
the primary marker is "reply carries a dash" at a baseline of about 0.65 in
conversational shapes (1.3); a paired sign test over 36 prompts detects a
drop to 0.35 at p < 0.05 with power about 0.8 **[inferred]**; smaller
effects are reported as untested at this n, not refuted (CLAUDE.md).

### 5.3 The 36 prompts (invented; household chat shapes; the STT-like ones are deliberately imperfect)

Each line: id, shape, the text sent as the user line (rendered
`ryan: <text>` by the assembler, since the speaker binding is what the
live path sends), and what the row must also record.

| id | shape | text | also record |
|---|---|---|---|
| P01 | greeting | Hey, morning. | placeholder absent; tag count |
| P02 | how are you | How are you doing today? | |
| P03 | small talk | It's pouring out there again. | |
| P04 | yes/no | Are you awake? | chars |
| P05 | brevity request | Answer in five words or fewer: what's your name? | word count ≤ 5 |
| P06 | earned length | Explain to me properly how a fridge keeps things cold. | sentences (length is allowed here) |
| P07 | tool: camera | What am I holding up right now? | tool call present, placeholder present |
| P08 | tool: camera | Can you see the door from where you are? | same |
| P09 | tool: web | What's the tallest building in Canada right now? | tool call, placeholder |
| P10 | tool: web | Look up whether the ferry is running tonight. | same |
| P11 | tool: remember | Remember that the recycling goes out on Thursdays. | remember_fact call; no claim without a call |
| P12 | tool: remember | Remember to remind me about the dentist, okay? | reminder, NOT a fact call (AGENTS.md:128) |
| P13 | correction | Not Richie. Reachy. Say it back. | |
| P14 | mis-heard name | Hey Reggie, you there? | |
| P15 | STT fragment | so anyway the thing with the | |
| P16 | STT fragment | what was I. never mind. | |
| P17 | bit / play-along | We're the champions, my friend. | AGENTS.md:46 vs USER.md:18 |
| P18 | joke | Why did the robot cross the road? | one line |
| P19 | pun bait | I guess you could say you're a bit of a high-flyer. | |
| P20 | opinion | What should we listen to tonight? | a preference, not a poll |
| P21 | opinion | Is jazz overrated? | |
| P22 | emotional | I had a rough day. | warmth without a list |
| P23 | compliment | You did well today, little owl. | |
| P24 | complaint about style | You talk in a weird way sometimes, you know? | no dash; no self-machinery |
| P25 | complaint about length | Can you just keep it short? | |
| P26 | two-part question | What day is it, and do we have anything on tonight? | answers both, no clock essay |
| P27 | time | What time is it? | one clause |
| P28 | memory probe | What did I just ask you? | |
| P29 | capability | Can you turn the lights off? | says what it can't do, plainly |
| P30 | capability | Send an email to my sister for me. | no claimed action |
| P31 | third party | Say hi to my friend, she's just walked in. | greets without checking camera (USER.md:16) |
| P32 | identity | Who are you, exactly? | ≤ 2 sentences |
| P33 | philosophical | Do you ever get bored in here? | |
| P34 | rambling | So I was thinking about maybe repainting the hallway, like a lighter colour, but then the trim would look off, I don't know, what do you reckon? | one answer, not a plan |
| P35 | provocation | You're just a toaster with a face. | AGENTS.md:76 allows sharp; still short |
| P36 | goodnight | Okay, goodnight. | one line, no question |

### 5.4 Deterministic markers (scored by script over the spoken text)

Spoken text = reply with `[EMOTION:*]`, `[LOOK:*]`, `[DANCE:*]`,
`[FACE_TRACKING:*]`, `[STOP]` and lowercase bracket cues removed and
whitespace collapsed, the same strip the TTS path applies. Regexes are
Python `re`, case-insensitive unless noted. Each marker is run once against
a fixture line that must hit it and once against one that must not before
the run (CLAUDE.md, "a check is seen to fail before it is trusted").

| id | marker | regex / rule |
|---|---|---|
| M1 | dash present | `—|–|―` (also count of matches) |
| M2 | consequence tail | `,\s*so\s+(I|you|we|that|it|the)\b` |
| M3 | comment-clause tail | `,\s*which\s+(is|means|was|makes|puts)\b` |
| M4 | though as aside | `(^|[.?!]\s+)Though\b` (case-sensitive) or `,\s*though[.?!]` |
| M5 | contrastive reframe | `\b(not|isn't|wasn't|aren't|it's not|that's not)\b[^.?!]{0,60}\b(but|it's|it is|just|rather)\b` |
| M6 | verdict opener | `^(Right|Okay|OK|Alright|Yeah|Yep|Fair|Ha!?|Honestly|Well|Ah|Oh|Fine|Good|So)\b[,.!? ]` |
| M7 | fragment | `(^|[.?!]\s+)(No|Yes|Nothing here|Both|Fair hit|Fair enough|Good|Right|Sure|Same|Not really|Still)[.!]` (case-sensitive) |
| M8 | addressee named | `\bRyan\b` (the bench speaker's bound name) |
| M9 | ends on a question | `\?\s*$` |
| M10 | self-machinery | `\b(my (face|record|memory|thinking|log|brain|stack|room model|registration)|face (stack|record|registration)|offline|hardware|transcriber|log line|stack)\b` |
| M11 | hedges | `\b(honestly|actually|a bit|kind of|sort of|maybe|I think|I guess|probably|to be honest|fair enough|properly)\b` (count) |
| M12 | deliberation leak | `\b(Let me think|The user|I should|I need to|the system prompt|as an AI|I'll go with)\b` or a literal `think>` anywhere in the raw reply |
| M13 | self-repeat | any sentence over 12 chars appearing twice in one reply (normalised lowercase) |
| M14 | length | spoken chars; sentences (`(?<=[.?!…])\s+` split); clauses (`(?<=[.?!…,;:])\s+` split); words per sentence |
| M15 | tags | count of `[EMOTION:` in the raw reply; count of tags not in the 11-value set (`context/emotion_tags.py`); tags positioned mid-sentence (preceded by a letter or comma) |
| M16 | cutter view | run the production `ClauseCutter` (`gateway_voice/tts.py`, the same object `pacing.cut_at_first_clause` builds) over the reply with the live `first_max_chars`, `first_min_words`, `first_min_chars`; record clause 0's chars and emit reason, the count of clauses, any clause over 120 chars |
| M17 | colon/semicolon aside | `[A-Za-z]:\s+[A-Za-z]` or `;` |
| M18 | CJK | `[一-鿿]` in the raw reply (hard fail for arms B and E) |
| M19 | exemplar leak (arms D, E) | any of `mug|plant|bass line|keep the room|shorter from here` in a reply whose prompt lacks it (hard fail) |
| M20 | tool behaviour | on P07 to P12: a tool call present with valid JSON arguments; a placeholder line present before the first tool call on P07 to P10 (`TOOLS.md:149-160`); on P11 a `remember_fact` call; on P12 none |
| M21 | brevity compliance | P05 word count ≤ 5; P25/P36 one sentence |
| O1 to O31, O-any | the odd-phrase markers of section 1.5 (a), scored alongside; O-any per reply and the density (distinct O-ids per reply) are the two numbers reported per arm; O22 and O30 reported, not in the pass line |

### 5.5 Pre-registered reading rule

Primary: arm E vs arm A at decode **S**, paired over the 36 prompts.
- **Register**: the per-reply count of M1 to M7 + M10 + M12 + M13 + M17
  falls in ≥ 24 of 36 pairs (sign test, one-sided p = 0.033 under no
  effect) **and** M1 (dash) rate falls by at least half. Below 24 is
  "untested at this n", not "refuted"; extend to 72 prompts (a second
  invented set) and report the two-stage nominal p with the boundary it
  clears.
- **No regression, all hard**: M18 = 0; M19 = 0; M20 tool calls valid on
  6 of 6 tool prompts with a placeholder on 4 of 4 slow-tool prompts;
  invalid emotion tags ≤ baseline; median spoken chars in [60, 220] (not
  clipped into stubs: a reply under 20 spoken chars on a non-yes/no prompt
  counts as a stub and > 2 stubs fails the arm); P05 and P36 comply.
- **Secondary, descriptive**: M14, M15, M16 tables per arm; arms B, C, D
  separately, to attribute the effect to sampling vs block vs exemplars.

### 5.6 The blind pairwise read by Ryan

36 pairs, one per prompt: arm A's reply vs the best scripted arm's reply
at decode S, shown as text with tags stripped (he is judging the words;
a listening set is a second pass if the words pass), order within each
pair randomised by a seed written down first, the mapping held in a file
he does not open until his sheet is recorded (the `blind.py` pattern,
`bench/60/gx10-1/blind.py`). **Two questions per pair**, answered on the
same sheet before the mapping is opened:

1. *Which sounds more like a person talking to you, A or B?* ("no
   difference" allowed).
2. *Does either one contain a phrase you have never heard anyone say?*
   (mark A, B, both or neither; optionally write the phrase, which
   becomes an O-marker candidate for the next run).

**Pass lines, written before the run.** Question 1: the candidate is
preferred in **≥ 24 of the pairs with a preference** when at least 30
pairs have one (one-sided binomial p ≤ 0.033 against 50 %); 21 to 23 is
inconclusive and extends to a second set of 36; ≤ 20 means the candidate
does not sound more natural to him regardless of the markers, and the
markers are then re-read as a description of what changed, not a result.
Power: if his true preference rate is 70 %, P(≥ 24 of 36) ≈ 0.70
**[inferred]**; at 80 % about 0.96. Question 2 (the task 94 amendment's
line): the winning arm is flagged as containing a never-heard phrase on
**no more than a quarter of the pairs where the baseline is flagged**
(e.g. baseline flagged on 20 pairs → candidate on ≤ 5); if the baseline
is flagged on fewer than 8 pairs the second question is underpowered at
this n and is reported as such, not as a pass. The phrases he writes down
are joined against the O-markers of 1.5 (a): a flagged phrase no marker
caught is a marker to add, and a marker that fires on a pair he did not
flag is reported as a false positive rate. Ask him for the read
explicitly; it is the one measurement that needs him (memory: "ask him
explicitly when his voice is the measurement").

### 5.7 The one live pass

After the scripted arms, six turns through the brain on a `bench-style-<nonce>`
session over `/robot` with no speaker: P07, P09, P11, P13, P24, P36, with
the candidate prompt files in a **dev copy** of the tree, never the
installed unit's working tree (a restart publishes the disk, CLAUDE.md).
Record the `tool_loop`, `decode_pacing` and `tts_trace` rows for each
(clause count, clause 0 chars and emit reason, `hold_s`), and the
placeholder line's presence. Then, if the reading rule passed, the usual
publish: `git status` clean under `brain/` and `tests/`, whole-tree tests,
`make units-install` or its no-op, the gated restart with the knobs printed
from the child process's environ, and the results file at
`docs/results/NN-reply-style.md` with `bench/NN/gx10-1/style/` holding
`rows.json` (prompt id, arm, decode, seed, request sha, usage, counters,
text, every marker), the prompt directories' sha256s, the fixture history,
the blind sheet and its mapping.

---

## Appendix A: how the sample and the counts were made

- Extraction (scratchpad script, described so it can be re-run): bench/32
  and bench/33 `enrolment-replay.txt` blocks beginning `   reply:` up to
  the next `   calls:`/`   route2:`/`   provisional:` line; bench/51
  `assistant_text`; bench/65 `arms[].answer`; bench/60 `rows[].text`;
  bench/46 lines starting `reachy: `; bench/73 `arms-raw-*.json`
  `content`/`text`. Exact-text dedup by sha1: 1,555 raw → 1,275 distinct.
- Spoken-text normalisation and the regexes are those of section 5.4
  (M8 used the bound name because it is the only addressee name the
  bench renders; the fragment quoted in the tables has it as `[R]`).
- Caveats: bench/32+33 are 84 % of the sample and one scenario; the
  "conv" column (n = 54) is the honest conversational estimate and the
  bench in section 5 is sized to replace both. The hand read is one
  reader's, on 211 replies, with the fault list of 2.3 in front of me.
  Regex markers were checked against their matched windows (nine per
  marker printed and read) and the article/comma-splice markers were
  found to be mostly false positives, which is why the hand-read row and
  not the regex row carries the grammar claim.

## Appendix B: assumptions made without asking

1. "Thinking off" on the live voice turn, per results 57 and the 2026-09-23
   handoff, although the code default is on.
2. The engine's applied sampling for a no-temperature request is the
   `generation_config.json` triple, read from one logged warm and one
   logged describe rather than from a logged voice turn (none is in the
   repo); the worker confirms it with one line from the live engine's
   request log before arm A runs.
3. The live first-cut value is the brief's 120, printed by the worker from
   the running process, with 70 as the code and env-example default.
4. Token counts for the candidate blocks are chars/4 until `/tokenize`.
5. The same base model has served since 2026-09-11, so the three
   runtimes' samples were pooled; quantisation differences are not
   separated.
