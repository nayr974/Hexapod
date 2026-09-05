# The task 05 text set, and the Fish tag vocabulary it uses

`make_text.py` (stdlib, seed 20260905) writes `manifest.tsv`: 40 items, ids
`01`..`40`, 25 neutral then 15 emotive. `python3 make_text.py --check`
regenerates it and diffs against the committed file.

Columns: `id`, `slug`, `kind`, `tags`, `text_tagged`, `text_plain`, `words`.
`text_tagged` is what a tag-aware engine is sent; `text_plain` is the same text
with every `[...]` removed, and is both what a tag-blind engine is sent and the
reference `bench/05/intelligibility.py` scores against.

The sentences are hand-written in the script, in the register of the robot's
spoken replies — acknowledgements, answers, a question back, a two-sentence
explanation. The seed only picks from the pools and permutes the order.

Stats of the committed manifest:

| | items | words min / median / max |
|---|---|---|
| neutral | 25 | 6 / 15 / 47 |
| emotive | 15 | 7 / 12 / 22 |
| total | 40 | 701 words |

Five emotive items carry two tags. Tag counts: `angry` 1, `excited` 1, `happy`
1, `laughing` 3, `long pause` 2, `sad` 1, `shocked` 1, `sighs` 1, `super happy`
2, `thoughtful` 2, `very affectionate` 1, `very curious` 2, `very sad` 1,
`whisper` 1. The brief's eight capabilities are asserted in
`make_text.py:check()`: joy (`super happy`/`happy`), sadness (`very sad`/`sad`),
surprise (`shocked`/`surprised`), whisper, laugh (`laughing`), sigh (`sighs`),
a mid-sentence pause (`long pause`) and an excited question (`excited` + `?`).

## The tag vocabulary, and where it comes from

Grepped out of `/home/ryan/Repos/RRRobot` on 2026-09-05. **The tags are square
brackets, not parentheses.** There is no `(joyful)` / `(break)` syntax anywhere
in RRRobot; a `grep -rE '\((joyful|sad|whisper|laugh|sigh|break|excited)\)'`
finds nothing outside prose. What reaches Fish s2-pro is `[lower case free
text]`, no label and no colon.

RRRobot has **two** vocabularies, and only the first is closed.

### 1. The closed 11-name emotion set the LLM may emit

`excited · happy · surprised · curious · affectionate · sad · sleepy ·
thinking · focused · confused · angry`

- `brain/reachyd/turn/prosody.py:24-26` — `EPISODE_TAGS`, the canonical set.
- `robot/src/rrrobot/voice/tts_instructions.py:32-35` — `_TAGS`, the robot-side
  mirror, asserted against the same vocabulary.
- `workspace-engines/AGENTS.md:60-64` — the system prompt: "`[EMOTION:x]`
  accepts ONLY these 11 verbatim values … Any other value is silently dropped
  by the driver and is a BUG — never invent one."

These are an abstract emotion *state*, written `[EMOTION:happy]`, and are
**stripped before TTS** — `robot/src/rrrobot/audio_segments.py:37-40`,
`_ACTION_PATTERN = re.compile(r"\[(LOOK|EMOTION|DANCE|FACE_TRACKING):(\w+)\]|\[(STOP)\]")`.
They never reach the voice as text, so they are not what this manifest carries.

### 2. The Fish inline `[tag]` strings that actually reach the TTS

`cortex/engines/streaming_tts.py:151-163`, `_EMOTION_TAG` — the translation
table cortex applies at the TTS boundary, 11 emotions × 2 registers
(`dramatic`, `subtle`). The file header at `streaming_tts.py:145-150` says why:
"Qwen3-TTS consumed a natural-language PROMPT; Fish s2-pro instead takes inline
[tags] in the text."

| emotion | dramatic | subtle |
|---|---|---|
| excited | `[very excited]` | `[excited]` |
| happy | `[super happy]` | `[happy]` |
| surprised | `[shocked]` | `[surprised]` |
| curious | `[very curious]` | `[curious]` |
| affectionate | `[very affectionate]` | `[affectionate]` |
| sad | `[very sad]` | `[sad]` |
| sleepy | `[very sleepy]` | `[sleepy]` |
| thinking | `[thoughtful]` | `[thoughtful]` |
| focused | `[intensely focused]` | `[calm]` |
| confused | `[very confused]` | `[confused]` |
| angry | `[very angry]` | `[angry]` |

### 3. The open free-form voice channel

`workspace-engines/AGENTS.md:70`: "**Voice delivery:** shape how a *phrase*
sounds with free-form cues in brackets, inline — `[whisper]`, `[laughing]`,
`[long pause]`, `[in a tiny voice]`, anything (open-ended, not a fixed list —
improvise) … these pass through into the spoken text and steer the voice only."

`streaming_tts.py:174` is the code path: any non-`emotion:` instructions value
is wrapped verbatim, `return f"[{s}]"`. Fish tags are free text, so this channel
has no closed list. The manifest uses `[whisper]`, `[laughing]`, `[long pause]`
and `[in a tiny voice]` from AGENTS.md's own examples, plus `[sighs]` — a sigh
is one of the eight capabilities the brief names and RRRobot has no fixed tag
for it, so it is written in the same style as the documented ones. The
`cortex/` docs (`cortex/engines/fish-s2/README.md:61`, `cortex/README.md:155`,
`cortex/DESIGN.md:151`, `INTEGRATION.md:190`, `SERVICE_SPEC.md:128`,
`DEPLOY.md:42`) use `[whispers]`, `[super happy]` and `[excited]` in the same
free-form way.

### Surface syntax, as the manifest writes it

- Square brackets, lower case, no colon, no arguments; multi-word is normal
  (`[in a tiny voice]`, `[intensely focused]`).
- The affect tag is **prepended to the clause with a single space**:
  `streaming_tts.py:196`, `"input": f"{tag} {text}" if tag else text`.
- A tag may also sit **mid-sentence**; `[EMOTION:*]` is explicitly allowed
  "multiple per reply, freely mid-sentence" (`workspace-engines/AGENTS.md:52`),
  and the free-form cues are per-phrase by definition. The manifest has both:
  five items carry a second tag mid-clause.
- Explicit wins: if a clause already opens with `[`, cortex does not prepend
  its own affect tag — `streaming_tts.py:187-189`,
  `tag = "" if text.lstrip().startswith("[") else _style_tag(instructions)`.
- Stripping, for `text_plain`, uses RRRobot's own regex:
  `brain/reachyd/providers/cortex_resident.py:42`,
  `_TAG_RE = re.compile(r"\[[^\]]*\]")`.

Backend for reference: `fishaudio/s2-pro` on vLLM-Omni, voice `sohee`
(`cortex/README.md:247-248`).

## For an engine that is not Fish

An adapter maps each tag name to that engine's nearest control (a style prompt,
a per-emotion reference clip, a parameter) and records the mapping; where an
engine has no control the tag is stripped and `text_plain` is sent. That
mapping is the adapter's to record, not this file's.
