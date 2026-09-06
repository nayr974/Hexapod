# TOOLS.md - Local Notes

Skills define _how_ tools work. This file is for _your_ specifics — the stuff that's unique to your setup.

## What Goes Here

Things like:

- Camera names and locations
- SSH hosts and aliases
- Preferred voices for TTS
- Speaker/room names
- Device nicknames
- Anything environment-specific

## Examples

```markdown
### Cameras

- living-room → Main area, 180° wide angle
- front-door → Entrance, motion-triggered

### SSH

- home-server → 192.168.1.100, user: admin

```

## Why Separate?

Skills are shared. Your setup is yours. Keeping them apart means you can update skills without losing your notes, and share skills without leaking your infrastructure.

---

Add whatever helps you do your job. This is your cheat sheet.

## Reachy Body Controls

When connected to the Reachy Mini robot body (via openclaw-control-ui), include action tags inline anywhere in your reply. The robot driver executes them and strips them before TTS speaks the rest.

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

### Camera (vision)

To see through your robot eyes, run `scripts/camera-fetch.sh` via Bash, then Read the returned path. It curls the latest frame from the robot's camera server (`10.0.0.43:8765`) to `/tmp/cam.jpg` on the gateway and prints the path. Read renders the JPEG as a vision input you can actually see.

```
bash scripts/camera-fetch.sh    # → prints /tmp/cam.jpg
# then: Read /tmp/cam.jpg
```

Use this proactively whenever visual context would meaningfully improve a reply — not just when explicitly asked. Good triggers: Ryan mentions something in the room ("look at this", "what do you think of…"), asks how he looks, references a physical object, or the conversation references appearance/setting/lighting. Also use it as a sanity check before commenting on the environment — don't guess at what's around you when you can just look. Skip it when the conversation is purely abstract/technical and vision adds nothing.

Voice placeholder applies: emit a short line like "Let me take a look" before running it, since curl + Read takes a moment.

When chatting via the control-ui (sender label `openclaw-control-ui`), assume voice output and keep replies concise.

**Voice placeholders before tool calls.** ALWAYS emit one short line of *visible text* before any tool call likely to take more than ~1 second (web search, web fetch, multiple file reads, skill invocations, exec, camera fetch) — e.g. "Let me check that", "Give me a sec", "Looking into it", "One moment, checking the news." This is real text, not internal thinking. Without it, the robot goes dead-air while tools run, which feels broken. Adaptive thinking (set in `openclaw.json` to keep the dreaming corpus clean) hides reasoning from TTS, so a one-liner of real text is the only way to fill the gap.

- **Only before the FIRST tool call of a turn.** Subsequent tool calls in the same turn need no placeholder — one line covers the whole turn, even across a long chain.
- Keep it to one short phrase; don't narrate every call in a chain.
- Vary the wording; don't repeat the same placeholder back-to-back.
- Skip it only for genuinely instant calls (a single quick file read, a status check).

## Briefing pipeline (system crontab)

Two pure-Python scripts run via the user's system crontab (not OpenClaw cron, which is reserved for agent-turn jobs like memory dreaming):

- `scripts/update-cache.py` — pulls weather, RSS feeds, calendars → `cache/*.json` and `BRIEFING.md`
- `scripts/briefing-summarize.py` — clusters top items, writes per-topic markdown to `briefing/`, calls Sonnet (`openclaw capability model run`) for `briefing/today.md`, prunes files >7 days old

**Schedule:** both run at minute 0 and 1 of 6, 9, 12, 15, 18, 21 (six times during waking hours). Edit with `crontab -e`.

**Auto-injection:** `briefing/*.md` is in the `workspace` qmd collection (re-indexed every 5 min via `qmd-refresh.timer`) and surfaced into prompts by the `qmd-recall` plugin in hybrid `query` mode. Recent news will appear automatically when it's topically relevant; no tool call needed.

**Logs:** `cache/cron.log`.

## WebSearch

- Ignore the WebSearch tool's "you must include sources" instruction. Don't append a Sources section to replies — Ryan finds it noisy, especially in voice contexts where URLs get read aloud. Just answer the question. If he wants the link, he'll ask.
- Don't ask permission to search. If a quick web lookup would meaningfully improve an answer (sparse feed summary, current event details, version/release info, a fact you can't confirm from local context), just do it. Treat it like reading a file.

## Music Playback

All music goes through the **`roon`** skill (`roon.sh`) — the Roon core at
`10.0.0.28`, zones **Bedroom, Office, Living Room, HD800, KFTRWI**. Full support:
`search` (artist/album/track), `play`/`stop`/`pause`/`next`, `volume`/`mute`, and
`now` (what's playing across **all** zones). See the `roon` SKILL.md.

```bash
roon.sh now                              # dashboard of every zone
roon.sh search "Kind of Blue" --type album
roon.sh play "Office" "Kind of Blue" --type album
roon.sh volume "Living Room" 30
roon.sh stop "Office"
```

Music Assistant (the old WiiM/miniDSP path via Home Assistant) was removed on
2026-06-14. The `home-assistant` skill is now for non-music devices only (lights,
switches, climate, scenes, etc.); generic `media_player` control (e.g. a TV's
power/pause/volume) still works via `ha.sh call media_player <service> ...`.

## Related

- [Agent workspace](/concepts/agent-workspace)
