# Task 215: the robot plays music through Roon and runs the house through Home Assistant (gx10-2 builds; gx10-1 pairs, publishes and reads)

Box: gx10-2 for the code (`brain/src/brain/integrations/roon.py`, its tests,
`brain/pyproject.toml`). gx10-1 for the pairing, the publish and the first reads;
Ryan for the two credentials and one click (RYAN-DECISIONS 89).
Results: `docs/results/215-the-robot-plays-music-and-runs-the-house.md`.
Author: the planning session, 2026-10-17. **Serves `docs/architecture/personality.md`
section 9** (the home and asked-for music are two of the hands), with section
5.3 as a named passenger (the scrobbler stops reading a stub). Ryan, 2026-10-17 05:17Z,
verbatim: "the robot isn't able to control home assistant or is able to play music. Can we resolve this?"

## What is known before the brief is sent (read 2026-10-17 05:17Z in the tree at origin/main; every writer named here was read)

- **Home Assistant is BUILT and never offered.** `integrations/home_assistant.py`
  carries four typed tools (`ha_list_areas`, `ha_list_entities`, `ha_get_state`,
  `ha_call_service` over the closed `ALLOWED_SERVICES` table: light, switch,
  fan, input_boolean, cover, lock, scene, script, media_player transport and
  volume, climate on/off). The family is registered only while `GET /api/`
  answers, and `build()` (`:540-548`) reads `HA_URL` and `HA_TOKEN` from
  `~/.config/hexapod/integrations.env` ONCE at boot through `IntegrationEnv`;
  with either missing the status is `credentials absent` and no tool exists.
  That file on gx10-1 holds `BRIEFING_SOURCES` only (handoff 2026-10-14 05:38Z:
  HA_URL, HA_TOKEN and ROON_CORE deliberately not written; a token-bearing
  edit is Ryan's hand). So the fix for the house is two lines he writes and
  one gated brain restart; no code.
- **Music is NOT BUILT.** `integrations/roon.py` is task 12 Part D.2's slice:
  a TCP probe on `ROON_CORE` (default port 9330) and ONE tool, `roon_status`,
  whose own note says transport is not built; `NOT_BUILT` at `:130`;
  `stub_now_playing` answers nothing, and `mind_loop/briefing_music.py`'s
  scrobbler (5.3, the taste and digest feed) reads that stub every ten minutes.
  Section 9's audit row reads NOT BUILT for Roon play, and RYAN-DECISIONS 26's
  action 4 says music is the last of the robot's own activities to land because
  of exactly this. Roon has no REST API; the library RRRobot and Home
  Assistant's own Roon integration use is `roonapi` (PyPI), and it needs a
  PAIRED extension token, which Roon grants only by a hand clicking Enable in
  Roon's Settings, Extensions (RRRobot `roon/SKILL.md`, the read-only clone).
  Pairing is Ryan's click; everything else here is ours.
- **What RRRobot could do**, from the clone's `roon_cli.py` (read-only, cited
  as RRRobot): list zones and outputs, search the library by type, play a
  query to a named zone, pause, resume, stop, next, previous, absolute and
  relative volume with a per-zone default, with the token refreshed and saved
  by the client itself. That is the surface the robot had; it is the surface
  section 9 means by "asked-for play".
- `secrets.KEYS` is `("HA_URL", "HA_TOKEN", "ROON_CORE", "BRIEFING_SOURCES")`
  and `roon.MUSIC_ZONE_KEY` is read beside it; the pairing token is not a key
  there and has no home yet.

LANDED 9849c302, 165d5c10 and 87ac6aae, the last at 2026-10-17T08:42:45Z (gx10-2;
results 215; gates215c LIGHT green on tree 04d721b0, 9,168; the first wording here
said gates215b and 08:18Z, corrected 2026-10-17 14:08Z);
NOT PUBLISHED until gx10-1's step 6 (pull, uv sync, gated restart, the pairing
script, Ryan's Enable click).

## Steps

0. **The house (gx10-1, when Ryan has written the two lines).** DONE 2026-10-17 05:58Z:
   restart 05:55:05.900Z to 05:55:08.251Z on the unchanged tree d07363ea (no code
   published; the credentials file the one variable), gate OPEN all five clauses,
   home_assistant reachable True with its family registered, roon reachable True
   with `roon_status` offered, the briefing unchanged before and after (reachable,
   summary fresh at 04:20:27Z, 30 items over 18 sources); 0 ERROR 3 WARNING in
   the first minute, reseed lag 0.480 s. The first house request is Ryan's test. After RYAN-
   DECISIONS 89's first half lands in `integrations.env` (he writes `HA_URL`
   and `HA_TOKEN`; nobody reads the file back, its mode stays 600), gx10-1 takes
   a gated brain restart (operational, not held). AMENDED 2026-10-17 05:20Z on gx10-1's
   pre-read: THE FILE ALREADY EXISTS AND IS IN USE (1,766 bytes, mode 600,
   holding `BRIEFING_SOURCES` for the live briefing), so his edit is an APPEND of
   two lines to a file a working integration depends on, never a new file; a
   malformed line would take the briefing down with it. The step line therefore
   reads the BRIEFING family's status BEFORE the restart as a baseline and again
   after, beside `state.integration.home_assistant` (status, since) and the
   registry's family list, and the first house request is Ryan's test ("turn the office
   light off"); the results carry the tool's `ok` and ms, never the entity list
   beyond counts. If `GET /api/` is unreachable from gx10-1 the status says so
   and the route (which network, which port) is read before anything else.
1. **Census (gx10-2).** Every reader of `roon.py`'s surface (the scrobbler, the
   self block's unavailable line, the console, `families.py`, tests) by import,
   and the exact dict shape `briefing_music` expects from `now_playing`, so the
   real reading replaces the stub without the scrobbler changing.
2. **The transport family (gx10-2).** `roon.py` gains, behind the same probe and
   the same `register_family`/`withdraw_family` mechanism, tools with CLOSED
   schemas (the T6 rule: no free-form argv anywhere): `roon_zones` (names and
   what each is doing), `roon_now_playing` (zone by name), `roon_search`
   (query, `type` an enum of track/album/artist/playlist, a small limit),
   `roon_play` (zone, query, type; the "Play Now" action only), `roon_transport`
   (zone, `action` an enum of pause/resume/stop/next/previous), `roon_volume`
   (zone or output, absolute percent, bounded by a `ROON_VOLUME_CAP` knob with a
   conservative default the worker names; no relative form this slice). Zones
   are resolved by name against the live zone list, exact then substring,
   ambiguous refused with the candidates named. Every executor returns
   `{"ok": false, "error": ...}` through `sanitize_error`, never raises. The
   library is `roonapi`, added to `brain/pyproject.toml` with `uv.lock`
   regenerated in the same commit; the client lives behind one adapter so the
   tests fake the adapter and never the library.
3. **Pairing is a state the status row can say.** The token lives in its own
   600 file under `~/.config/hexapod/` (the worker names the path) [CORRECTED
   2026-10-17 08:09Z: NOT under `~/.config/hexapod/`, which is the secret store gx10-1's
   settings refuse to write (both of the brain's env files live there,
   `deploy/brain.service:65-66`); the pairing script takes the token path as a
   REQUIRED argument with no default, and the brain is pointed at it by
   `ROON_TOKEN_FILE=<path>` in `integrations.env`, the one line Ryan writes
   beside his Enable click, RYAN-DECISIONS 89], written by
   the client on approval and refreshed by it, never printed, never in a row.
   The status row gains a third state beside reachable and unreachable:
   `unpaired` ("the core answers; the extension is not enabled in Roon"), and
   the family is registered only when reachable AND paired; the self block's
   line for unpaired says what is wanted ("music is waiting for the Roon
   extension to be enabled"). `tools/roon_pair.py` (stdlib plus roonapi, run
   on gx10-1 by the worker at the step line) connects to `ROON_CORE`, waits a
   bounded time for the token, saves it, prints only "paired" or "not paired
   within N s", and exits non-zero on the latter. Ryan's click is RYAN-
   DECISIONS 89's second half; the script is run again after it.
4. **The scrobbler reads the real zone.** `stub_now_playing` is retired in favour
   of the adapter's now-playing for `MUSIC_ZONE` [CORRECTED 2026-10-17 08:09Z: there was
   no default to swap; `briefing_music.py:129` reads `mind.roon_now_playing` and
   nothing in any package ever set it, so the stub was the only path and the
   worker CREATED the writer; gx10-1's first scrobble row is an ARRIVAL with an
   all-time denominator, not a change in a series]; `briefing_music` is untouched
   by design (step 1's shape). A passenger named for 5.3 in the step line.
5. **Tests, red first.** (a) with the adapter faked paired and a zone list, each
   tool's happy path and its refusal (unknown zone, ambiguous zone, volume over
   the cap, an unknown action); (b) unpaired: the status row says `unpaired`,
   the family is NOT registered, the self block's line is the waiting one; (c)
   reachable and paired: the family is registered, withdrawn when the probe
   fails; (d) the pre-fix tree offers `roon_status` alone (the reverse-apply
   arm); (e) a privacy pin that no row and no log line carries the token (a
   fixture token that would be easy to leak). LIGHT receipt; announced per run
   to gx10-1 directly.
6. **Publish and the first play (gx10-1).** Pull, `uv sync` in the live tree
   (the `.pth` shas read before and after; the publish includes the new
   dependency), gated restart, step line reads `state.integration.roon`, the
   family list, and the scrobbler's first real row (counts); then the pairing
   script, then Ryan's click, then the script again, then the step line's
   second read. The first asked-for play is Ryan's test ("play some Miles Davis
   in the office"); the results carry the tool call's `ok` and ms, the zone
   name and the track's LENGTH, never his words.
7. **The architecture of record.** The worker moves section 9's row from NOT
   BUILT to BUILT, then LIVE at the publish, for asked-for play and the house;
   4.4's solo player (music the robot puts on itself, under the office zone,
   volume 8, 17:00 to 22:00 rule) stays NOT BUILT and is its own brief, which
   this one makes possible. The planning session owns the prose.

## Done means

The house tools offered and one request served; the Roon family built behind
pairing, the stub retired, the scrobbler on a real reading; the pairing script
run and the token on gx10-1 in a 600 file nobody has printed; one asked-for play
served. Not done: a free-form argument reaching Roon, a token in any row or log,
a volume above the cap, or music the robot starts on its own (4.4, later).
