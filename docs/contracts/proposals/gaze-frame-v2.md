# Proposal: the gaze frames for body protocol v2 (Phase 5)

Status: proposed 2026-09-11, not frozen. Body protocol v1
(`docs/contracts/body-protocol-v1.md`) carries no gaze frame; today the
Pi pulls `faces.json` at 4 Hz from perception's debug server and hints
its own Coral tracker with a 2 s ROI (`docs/rules/perception.md`
section 12). Task 31 keeps that path alive from the console API. This
proposal is what replaces it when the thin body app (Phase 5) is
written, so that Phase 4's gaze work and Phase 5's body app are built
to the same shape. It adds two frames and changes nothing existing.

## Brain to body: `gaze`

Sent by perception at 10 to 15 Hz while a target exists, and once with
`target: null` when it stops. The body's spring voices smooth and lead
the target (6.3), so the rate and the link's jitter are tolerated.

```json
{"type": "gaze",
 "ts": "2026-09-11T23:20:14.512Z",
 "frame_ts": "2026-09-11T23:20:14.480Z",
 "target": {"yaw_deg": -12.4, "pitch_deg": 3.1},
 "image": {"x": 0.62, "y": 0.41, "w": 0.08, "h": 0.11},
 "track_id": 17,
 "label": "ryan",
 "confidence": 0.87,
 "ttl_ms": 400}
```

- `target` is in the head frame (yaw positive left, pitch positive
  up, degrees), computed by perception from the image position through
  the camera intrinsics and the head pose it last received; it is what
  the body drives toward. `image` is the same target as a normalised
  bbox of the frame perception decoded, for the body's own tracker to
  lock onto (the ROI hint it uses today), so a body with a local
  tracker and a body without one both work from one frame.
- `track_id` is stable while the person is tracked; a change drops the
  body's local lock, as today. `label` is the identity or null.
- `ttl_ms`: the body holds the target this long past `ts` and then
  releases to its own behaviour (idle glances); a null `target` releases
  at once. Nothing in the body ever waits on this frame: no frame, no
  change.
- `frame_ts` is the Pi's frame time as perception received it, so
  staleness is measurable on the body: `ts - frame_ts` is perception's
  latency, arrival minus `ts` is the link's.

## Body to brain: `head_pose`

Sent by the body at 10 Hz and on every commanded move's completion.

```json
{"type": "head_pose",
 "ts": "2026-09-11T23:20:14.500Z",
 "yaw_deg": -8.0, "pitch_deg": 2.5,
 "moving": true}
```

Perception uses it for the bearing of every entity (rules 4's
camera-motion compensation needs the head's motion) and for "absent
across two viewpoints" (rules 1). Until it exists, perception takes
the head as fixed (the identity TF the plan names for Phase 4).

## Holding the head (added 2026-09-12 03:47Z)

Task 31 C.3 could not record a person sequence because the Pi's own
face tracker panned the head across the room during the take, and
nothing in the brain can command the head to hold still: `rest`
suppresses sound-seeking turns and idle glances but not
face-following, and parks no pose. So `gaze` needs one more shape, a
hold: `{"type": "gaze", "hold": {"yaw_deg": 0.0, "pitch_deg": 0.0},
"ttl_ms": 120000}` commands the body to hold a head pose and ignore
its local tracker until the TTL lapses or a `gaze` with `target` or
`hold: null` arrives. Without it no recorded sequence involving a
person is reproducible, which makes this a Phase 5 requirement rather
than a refinement.

## What does not change

`tool_call` with `camera_look` stays an example in the contract, not a
frame. The Pi's own tracker stays the fallback behind a flag (6.3): if
the measured round trip (perception latency plus the link, read from
`frame_ts`) is worse than the Pi's local loop, the body ignores `gaze`
and keeps the ROI hint from `faces.json`.

## Freezing it

`frame_ts` cannot be filled from today's endpoint (task 31 C.5,
2026-09-12): the Pi serves no frame timestamp, its ETag is a counter
and its `Date` header has one-second resolution, so the staleness
split above needs a Pi-side change (a frame timestamp header on
`latest.jpg`, or the timestamp in the H.264 branch) before it can be
measured. Until then perception's latency and the link's are measured
on gx10-1 alone: 12.5 ms per frame empty and 16.0 with a person, the
link 18.8 / 28.0 / 43.3 ms (p50 / p95 / max), 31.3 ms p50 together,
slower than the Pi's locked tracker and faster than its cold
acquisition, so a threshold between about 20 and 50 ms reproduces the
division of labour 6.3 describes.


This becomes a v2 section of the body protocol when Phase 5's brief is
written, with the schema added to `body-protocol-v1.schema.json`'s
successor and the contract test on both sides. Numbers to settle
before then, all from task 31: perception's latency per frame, the
link's, and the Pi's local loop, so the fallback rule has a measured
threshold rather than a guess.
