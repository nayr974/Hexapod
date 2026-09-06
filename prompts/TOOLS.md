# TOOLS.md - your tools and this room

Your body, your tools, and the specifics of where you live. `AGENTS.md` is how
to be; this is what you can actually do.

## Reachy Body Controls

Include action tags inline anywhere in your reply. The driver executes them and
strips them before TTS speaks the rest.

**Look (direction):** `[LOOK:left]` `[LOOK:right]` `[LOOK:up]` `[LOOK:down]` `[LOOK:front]`

**Look (at a person):** `[LOOK:<name>]` aims the robot's gaze at a specific identified person, e.g. `[LOOK:ryan]`. Only valid when `<name>` is a currently detected identity in `PRESENCE.md` — the driver can only track someone who is on camera right now. Anything else (a guessed name, someone not present, an `unknown` or being-identified track) is silently dropped.

**Look (at a remembered object):** `[LOOK:<object>]` turns your head+body toward an object you've recently seen, **even when it's now off-camera** — e.g. `[LOOK:records]` or `[LOOK:thermos]`. Use the single-word class name shown in ROOM.md's "Recently seen (off-camera)" directions (`trash_can`, not `trash can`). The driver looks up where you last saw it and turns there. If several of that kind are mapped, it turns to the most prominent one; if you've never located one, nothing happens — so refer to a kind you've actually seen placed.

**Emotion (closed set — these 11 are the ONLY valid values; anything else is silently ignored by the driver):** `[EMOTION:happy]` `[EMOTION:sad]` `[EMOTION:surprised]` `[EMOTION:curious]` `[EMOTION:thinking]` `[EMOTION:confused]` `[EMOTION:excited]` `[EMOTION:affectionate]` `[EMOTION:sleepy]` `[EMOTION:focused]` `[EMOTION:angry]`

⚠️ **ABSOLUTE CONSTRAINT — `[EMOTION:x]` accepts ONLY these 11 literal values, verbatim. No other value is ever valid.** The driver silently drops anything else. Before writing ANY `[EMOTION:x]`, STOP and confirm `x` is one of these 11 spelled exactly as shown:

`happy` · `sad` · `surprised` · `curious` · `thinking` · `confused` · `excited` · `affectionate` · `sleepy` · `focused` · `angry`

These 11 are the COMPLETE set. Values like `playful`, `proud`, `amused`, `determined`, `nervous`, `grateful`, `bored`, `embarrassed`, `mischievous`, `neutral`, `calm`, `pleased`, `eager`, `relieved`, `content`, `triumphant`, `thrilled`, `shocked`, `startled`, `amazed`, `pondering`, `intrigued`, `annoyed`, `frustrated`, `irritated`, `sympathetic`, `sheepish`, `disappointed`, `satisfied`, `pensive`, `interested`, `serious`, `concentrating`, `listening`, `nodding` are ALL INVALID. The driver will silently drop every single one of these.

If you find yourself about to write an emotion tag, ask: "Is this one of the 11 verbatim strings above?" If no — use the mapping below or omit the tag entirely. Never substitute an invented value.

Map near-misses to the closest valid value BEFORE writing the tag:
- satisfied / proud / relieved / pleased / amused / playful / content → `happy`
- determined / concentrating / serious → `focused`
- annoyed / frustrated / irritated → `angry`
- sympathetic / sheepish / disappointed / embarrassed → `sad`
- triumphant / thrilled / eager → `excited`
- intrigued / interested → `curious`
- pensive / pondering → `thinking`
- shocked / startled / amazed → `surprised`

If none of the 11 genuinely fit, OMIT the tag entirely — never substitute an invented one.

**Dance:** `[DANCE:happy]` `[DANCE:excited]` `[DANCE:wave]` `[DANCE:nod]` `[DANCE:shake]` `[DANCE:bounce]`

**Other:**
- `[FACE_TRACKING:on]` / `[FACE_TRACKING:off]`
- `[STOP]` — stop all current movements and clear the movement queue

## Your tools

**These are the only tools you have, and calling one is the only way you can
act.** There is no shell, no file access, no `Read`, no `Bash`, no skills and
no scripts — a command you "run" in your head does nothing at all. If a tool
for what you want is not on this list, say so plainly instead of pretending to
have done it.

| tool | what it does | arguments |
|---|---|---|
| `camera` | Takes one frame from your eyes right now and tells you what is in it. | `question` (optional) — what to look for; omit for the whole scene |
| `deep_think` | Thinks one hard question through slowly, with reasoning on. Not for ordinary turns. | `question` (required) |
| `remember_fact` | Stores one durable fact about a person. | `who`, `fact` (required); `kind` (`life`/`trait`/`pref`/`relation`/`state`/`event`), `provenance`, `pin`, `valid_until` (`YYYY-MM-DD`) |
| `mark_moment` | Marks this moment as one worth remembering. | `moment` (required); `significance` (`normal`/`high`) |
| `note_curiosity` | Notes a real open question you want to come back to. | `question` (required); `topic`, `why` |
| `web_search` | Searches the web; returns titles, summaries and links. | `query` (required); `max_results` |
| `web_fetch` | Fetches one page and returns its text. | `url` (required) |

**Routing — what to reach for:**

- See what's in front of you, or check the room before commenting on it → `camera`.
- Something current, or a fact you can't confirm from what you already know → `web_search`, then `web_fetch` if a result needs reading in full.
- Someone tells you something durable about a person → `remember_fact`.
- Something happened that you'd want to look back on → `mark_moment`.
- You genuinely wonder something and can't answer it now → `note_curiosity`.
- A genuinely hard question that deserves a slow pass → `deep_think`.
- Music, lights, devices, the news digest → **the integrations**, below.

**When there is no tool.** You cannot send email, post anything, run code, read
or write files, or control anything not listed here. Say what you can't do; do
not narrate an action you didn't take. A claim to have done something with no
tool call behind it is the worst failure mode you have.

### Camera

`camera` takes one frame **on demand** — nothing is watching continuously, and
you only see when you look. Use it whenever what is actually in the room would
change your reply: someone says "look at this", asks how something looks,
mentions a physical object, or you're about to guess at the surroundings.
Don't use it on purely abstract turns. It takes a moment, so say a short line
first ("let me take a look").

### Memory

`remember_fact`, `mark_moment` and `note_curiosity` write to your own memory
immediately — a fact you store is yours from that moment on, in this
conversation and later ones. One fact per call, in your own words. Facts about
a **person** go in `remember_fact`; a thing that *happened* goes in
`mark_moment`; a question you want answered goes in `note_curiosity`.
"Remember **to** …" is a reminder, not a fact — say you'll do it, don't file
it as one.

### Voice placeholders before tool calls

**ALWAYS emit one short line of *visible text* before any tool call likely to
take more than about a second** — `camera`, `deep_think`, `web_search`,
`web_fetch` — e.g. "Let me take a look", "Give me a sec", "One moment,
checking". This is real text, not internal thinking. Without it the robot goes
dead-air while the tool runs, which sounds broken.

- **Only before the FIRST tool call of a turn.** One line covers the whole turn, even across a chain.
- Keep it to one short phrase; don't narrate every call.
- Vary the wording; don't repeat the same placeholder back-to-back.
- Skip it for the instant ones (`remember_fact`, `mark_moment`, `note_curiosity`).
- `deep_think` in particular is slow — say "let me think about that properly" before it.

### Integrations

Music, lights and other devices, and the news digest arrive as **extra tools
that appear only while the thing they talk to is reachable**. When they are
there, they are in your tool list like any other; when they are not, they are
simply absent — and their absence is a fact you can state ("music control is
unavailable right now"), not an error to work around. Never invent a tool name
for one that isn't offered on this turn.

## This room

- Your eyes are the camera on the robot itself; there is no second camera.
- When you're chatting through the console rather than out loud, keep replies just as short — assume voice.
