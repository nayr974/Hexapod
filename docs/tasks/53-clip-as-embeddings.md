# Task 53: V — the clip as embeddings: the payload-parse cost first, then the tower, the grammar, the engine flag and the detector

**Boxes:** gx10-2 (Parts A2, B, C, E) and gx10-1 (Parts A1, D, F); each
part names its box. **Depends on:** results 52 and its closing matrix
(6008f65, 2026-09-20 07:03Z), results 50 Parts A to H. **Results:**
`docs/results/53-clip-as-embeddings.md`, each box under its own
heading, raw under `bench/53/<box>/`. Written 2026-09-20 07:19Z on Ryan's words of
2026-09-20 07:16Z: "I keep telling you I don't care about the robot's
uptime while we build it out, so #1. Yes. 2. Yes, V is the candidate.
3. I don't really care, whatever is less work if this isn't the final
implimentation." So: outages for this task are taken at the quiet gate,
announced, and reported as facts; SEV stays on Tier A until Part F
publishes; the robot's live session is still never a bench.

## What V is (results 52, A.1, A.5, B.4, B.5, the matrix row V)

A clip's frames are encoded by the model's own vision tower running as
a separate process (`--mm-encoder-only`, `arg_utils.py:1325`; the
language model's weights never load, `interfaces.py:285-295`; 333
tensors, 856.27 MiB, all in shard `model-bf16-00001.safetensors`, 1.07
GiB with the index and config 1.13 GiB). The detector sends the engine
a chat completion whose video part is the embeddings (`video_embeds`,
`video_grid_thw`, `timestamps`) instead of an mp4. The engine's front
end never enters the per-frame video block (`qwen3_vl.py:1295`,
guarded by a pop an embeds input never fills), so the 835 + 108 ×
frames ms that collides with a voice turn today (results 49 Part D,
+2.40 s) is gone from the voice engine. What remains on the voice
engine is stage 3 of results 52 Part D: the body of about 13.93 MB is
read and `json.loads`'d on the API server's event loop with no yield,
un-abortable, unmeasured. This checkpoint has no deepstack (three
derivations), so nothing is dropped. Two things do not exist yet: the
`video_embeds` content part in `chat_utils.py` (image and audio embeds
parts exist; A.1), and the one line making `timestamps` metadata at
`qwen2_vl.py:800-803` without which an embeds request dies with a
KeyError at `qwen3_vl.py:1507-1511` (A.5.1). And one thing is not yet
known: how the embeddings come OUT of an encoder-only server over
HTTP (A.5 established the flag, not the route).

## Part A: the way out of the tower, read first, both boxes in parallel

A1 (gx10-1, the live image by the size-checked /dev/shm pattern) and
A2 (gx10-2, Tier B's 0.28.0 venv on disk): which HTTP route an
`--mm-encoder-only` server exposes that returns the encoder output for
a video input (a pooling or embeddings route, an io-processor plugin,
or none); the request shape (does it take the same `video_url` part;
does it run `apply()` itself, which is fine there); the response
format, dtype and shape (post-merger rows × hidden, or pre-merger
patches; whether `video_grid_thw` and `timestamps` come back or must
be computed by the caller); file:line for each. Differences between
the two builds named. If no route returns them, state what the
smallest program around the model class would need (which class, which
call, which inputs), because that decides whether the tower is a
vLLM process or ours. "None exists" is a finding.

## Part B (gx10-2): the stage 3 number, on Tier B, never the robot's engine

B.1 Tier B's unit restarted with `--enable-mm-embeds` added to its
argv (correction 2026-09-20 07:27Z: NOT `make units-install`, which copies
`deploy/*.service` and would replace the installed symlink to
`deploy/gx10-2/tier-b-vllm.service` with the generic unit bound to
127.0.0.1, cutting off every caller on gx10-1; the edit goes into the
overlay file the symlink points at, then `daemon-reload` before the
restart; the unit's 600 s ExecStartPre wait on Tier A at
127.0.0.1:8000 is read from its last start's journal and removed or
replaced in the same edit, since Tier A is on the other box and will
be loopback-only after the bind change; argv verified flag for flag
after; the gist stage's 60 s calls fail during the
restart and are counted as such, `gist_call` rows read after). This is
an outage of a fallback engine and the gist stage; announced, reported.
B.2 The measurement, one window, keep rule written before the run and
applied to every arm: R0 a text probe to Tier B alone (n=12,
send→first-byte and TTFT, chunk lists kept); R1 an embeds-shaped body
of the f8 size for Tier B's own model (2,040 rows × its hidden size ×
bf16, base64; state the bytes; content irrelevant to the parse cost,
so zeros are fine, and the request may be rejected after parsing,
which is still the measurement) POSTed to `/v1/chat/completions` with
the probe fired at +0, +20 and +50 ms after the POST begins, n=12 per
offset, probe latency and the POST's own send→first-byte per row; R2
the same with a 33.44 MB body (P's size, for the matrix's second row);
R3 a probe stream at 20 Hz across one R1 and one R2 body so the stall
is seen as a gap in the stream, not inferred. Tier B's CPU and memory
sampled at 1 Hz throughout (the "kept before the window" rule). The
verdict figure: the probe's absolute worst added latency during R1 and
R2 against R0's worst, every delta named by base, file, keep rule and
statistic; Ryan's bound is under one second added, worst case. This
number decides whether V holds the bound at 8 frames, needs 6, or
does not hold.

## Part C (gx10-2): V end to end on Tier B, so the robot's engine meets nothing untested

C.1 The two source patches as `deploy/` patch files against vLLM
0.28.0 for Tier B's venv (ours to patch: task 02 installed it), with
the version recorded and a sha256 guard each: the `video_embeds`
content part in `chat_utils.py` modelled on the image embeds part
(A.1: `chat_utils.py:150-156, 994-1018`), and `"timestamps":
"metadata"` at `qwen2_vl.py:800-803`. Applied, Tier B restarted,
argv verified.
C.2 Tier B's own tower: an `--mm-encoder-only` instance of
Qwen/Qwen3.5-4B on a spare port from its own weights (B.3's headroom),
`--mm-processor-cache-gb 0`, bound to 127.0.0.1, the route from A2.
C.3 One f8 clip (bench/50's scene-1-f8.mp4, byte-identical to arm 7's,
in /var/tmp/t50-render) through the tower to embeds, then to Tier B as
a `video_embeds` request with grid and timestamps, then the same clip
to Tier B as a `video_url` today's way; compare `prompt_tokens`
(expected equal; the same processor shape gives 2,296 for f8, results
52 B.1 and 50 Part H) and the two description texts, quoted. The
timestamps trap seen once on purpose (the request without them, the
KeyError kept beside the pass). A malformed embeds body (wrong row
count) seen rejected cleanly or not; recorded either way.
C.4 The embeds request's admission against the pixel request's on Tier
B, same window, n=6 each: this is V's front-end saving measured on the
test bed before the robot's engine is touched.

## Part D (gx10-1): the engine's side of V

D.1 `--enable-mm-embeds` verified in the live image's `arg_utils` and
folded into the loopback-bind recreate ordered 07:17Z if it changes
nothing at startup; if that recreate has already happened without it,
it joins D.3's outage.
D.2 The same two source patches as `deploy/` patch files against the
pinned commit (0.1.dev20073+g8e685d198) for the qwen38-flash-dgx
image, with sha256 guards, plus a `deploy/` Dockerfile that builds a
derived image FROM qwen38-flash-dgx:latest applying them (the clone at
~/Repos/qwen3.8-Flash-DGX stays read-only). The build is a bulk write
on the engine's NVMe and happens while the engine is down: D.3.
D.3 The recreate on the patched image at the quiet gate, announced,
argv read from `docker inspect` of the current container (the five
values that differ from serve.sh's defaults carried), the loopback
bind kept, the engine's start line, the brain's first warm, SEV's next
describe on the old path still succeeding (SEV is unchanged until F),
the runs table read for an orphan.
D.4 The shard, index and config served to gx10-2 over the link for
Part E (the Part H pattern: link address only, manifest committed,
server closed on hash confirmation; the 1.07 GiB read is dropped from
gx10-1's page cache with fadvise after the serve).

## Part E (gx10-2): the big model's tower on this box

The encoder-only instance of Qwen3.8-Flash-Next from the served shard,
index and config (a plain directory, the index whole, the one shard),
`--mm-processor-cache-gb 0`, bound to the link address, a spare port
named; RSS and GPU MiB read against B.5's estimate; one f8 clip's
embeds produced and their shape and dtype recorded (2,040 × hidden,
bf16, grid (4,34,60), timestamps [0.25, 1.25, 2.25, 3.25]); the
embeds' sha256 kept for F's equality. The instance stays up under a
unit written for it (`deploy/`), since it is production's tower.

## Part F (gx10-1): the detector, the fail-safe and the live read

F.1 SEV's clip path gains a second transport: tower call (Part E's
route over the link) → embeds → `video_embeds` chat request to the
engine on 127.0.0.1:18300, selected by config (`PERCEPTION_SEV_TRANSPORT`
or as the code's names decide), default unchanged until F.4. The
frame count already configurable stays; 6 is the lever if B says so.
F.2 The fail-safe as ruled (results 50 Part H): tower or link
unreachable, or a malformed embeds response ⇒ the describe is dropped
and counted, never sent as pixels to the voice engine; the tower's
state on perception's health.
F.3 Tests seen to fail: the request body built from a fixture (grid,
timestamps present; a body without timestamps refused by our client
before it is sent); the drop path on an unreachable tower; the
transport switch. The whole tree's tests before the publish.
F.4 The publish at the quiet gate (the brain and perception units as
CLAUDE.md requires), then the live read on Ryan's next hour: clips
described through V (count, description texts quoted for sense against
the same scenes described today), the voice probe of results 49's
shape beside a live describe if a bench session can be used, and the
turn chain of results 46 on his turns with a describe in flight (the
+2.40 s gone or not, from his rows); the 13.93 MB parse seen on the
API server as a gap or not.

## Deliverable and order

Results 53 leads with B's number, because it decides the frame count
and whether V holds the bound. Order: A1 and A2 in parallel first
(they gate C.2 and E); B and D.1 in parallel; C after A2; D.2 to D.4
in parallel with C; E after D.4; F after D.3 and E. No recommendation
in the file; Ryan reads B's number and F's read.

## Rules

CLAUDE.md's, all, and these named: the robot's engine is touched only
in D.1/D.3's announced recreate and F.4's publish; Tier B's restarts
are outages of a fallback and the gist stage, counted; images read by
the file-named, size-checked, /dev/shm pattern, never a directory,
never `docker exec`; every agent brief carries the refusals and the
NVMe hazard in its own text; a query result is read in the same call
as the sentence quoting it; a constant or a first-attempt decisive
negative is re-derived before it is stated; one line to the planning
session per push. Clocks: A by 09:00Z; B by 12:00Z; C and D by 16:00Z;
E and F after, or the blocker.
