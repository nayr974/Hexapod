# The body's camera: extracted rules and constants

Source: `/home/ryan/Repos/RRRobot` at `487a4db` (Sun Sep 6 09:09:04 2026 +0000), read 2026-09-14
(`git -C /home/ryan/Repos/RRRobot log -1 --format='%h %ad'`). The Pi's camera code is
`robot/src/rrrobot/` (the app) and `robot/tools/camera_override/` (the daemon wrapper deployed to
`/opt/reachy_overrides/`). Paths below are relative to that repo; line numbers are from the files
as read.

**The installed bytes are the same bytes.** Every app file cited here was diffed against the wheel
the robot runs, `body/env/wheels/rrrobot-0.2.566-py3-none-any.whl`, unpacked read-only into the
scratchpad: `camera_pipeline.py`, `camera_worker.py`, `main.py`, `debug_api.py`, `jpeg_camera.py`,
`lores_camera.py`, `_camera_override.py` and `config.py` are byte-identical to the checkout. No
read touched the robot. `robot/tools/camera_override/` is not in the wheel — it is deployed to the
Pi separately and is not verifiable from here (see "Not found").

Reasons are quoted from the comment or from the introducing commit
(`git -C /home/ryan/Repos/RRRobot log -S '<value>' --format='%h %ad %s'`). **Every camera commit in
this tree has a useless message**: the whole camera pipeline, `RRROBOT_OWN_CAMERA`, the per-branch
rates and the wedge comment all arrive in `766b91b 2026-07-10 "camera override"`, `420a9b1
2026-07-10 "use hardware encoder"` and `a29efaa 2026-07-10 "code"`. So every reason below comes
from a comment (with 2026-07-10 as the date it entered the tree), from
`robot/docs/cpu-contention-review.md` (a dated, measured review — section 8), or from a Hexapod
results file. `reason not recorded` means none of those gives one for that specific value.

Port note vocabulary: **carry** (verbatim), **re-derive** (keep the rule, re-measure or
re-implement the value), **drop** (not carried).

Comments and dead code in this tree mislead (perception.md section 15, and section 10 below);
where the comment and the code disagree, both are recorded and the running one is named.

The motion half — the integrator, force bus, voices, emotion specs, the attention loop,
`look_at_image`, the Coral sidecar, RT priority, touch — is `docs/rules/body-motion.md`. Where the
camera touches motion this file points there rather than restating it. The consumer side of these
frames on the GX10 is `docs/rules/perception.md` (section 4, camera-motion compensation).

Task 38 brief C.1 cites "the codec wedge, results 34; section 9's row" — in this file that is
**section 4**.

---

## 1. Who owns the camera: `RRROBOT_OWN_CAMERA` and the two-sided handoff

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| `RRROBOT_OWN_CAMERA` | env, read once at app start; `"1"`/`"true"`/`"yes"` (case-folded, stripped) is on; **code default `"0"`** | `main.py:340-342` | "Own-camera (bypass) mode: rrrobot owns libcamerasrc in-process (camera_pipeline.py) instead of consuming the daemon's camera IPC … Eliminates the ~54% app-core IPC receive + the daemon's camera pipeline + the tee-branch fragility, and does hardware JPEG natively. When on, the IPC lores/JPEG sources below are skipped. Off by default; RRROBOT_OWN_CAMERA=1 to enable (A/B against the IPC path)." (`main.py:331-338`, 2026-07-10) | **carry the switch as a fact, drop the default.** The default in the tree is off; the deployed robot runs it ON — the daemon launcher's own comment says so ("rrrobot owns the camera in-process (camera_pipeline.py, RRROBOT_OWN_CAMERA=1)", `daemon_launcher.sh:29-31`) and results 37 C.2 confirms the daemon runs `--no-media`. The shell has no IPC path to A/B against, so it owns the camera unconditionally |
| What the ON side switches | the in-process `CameraPipeline` becomes the source of **both** inference lores and the `/camera/latest.jpg` snapshot, and **the full-res capture loop is never started** | `main.py:396-427`, `camera_worker.py:386-390`, `875-898` | "Own-camera (bypass) mode: rrrobot owns libcamerasrc in-process via camera_pipeline, so there is NO SDK full-res stream to capture at all. Never run the capture loop; inference reads the pipeline's lores branch and the snapshot endpoint reads its hardware-JPEG branch." (`camera_worker.py:875-880`) | **carry.** This is the shell's shape |
| What the OFF side switches | three daemon-IPC sources: `LoresCameraSource` (`REACHY_ENABLE_LORES`, default `"1"`), `JpegCameraSource` (`REACHY_ENABLE_HW_JPEG`, default `"1"`), and the SDK full-res `media.get_frame()` capture loop with a software `cv2.imencode` | `main.py:429-454`, `466-492`, `camera_worker.py:900-936` | each guarded `if … and camera_pipeline is None` (`main.py:433`, `470`) — the two paths are mutually exclusive by construction, not by config discipline | **drop.** Section 7: with `--no-media` the daemon serves no camera socket, so none of it can start |
| The camera handoff has two shapes, chosen at runtime | if `robot.media_manager.camera is None` (daemon `--no-media`) → inject a **calibration-only stand-in** object (`camera_specs`, `K`, `D`, `resolution`); else → `robot.client.release_media()` and keep the client's real camera object | `main.py:343-395` | "look_at_image (face-pixel -> head-pose — the whole point of head tracking) reads the camera calibration (K/D/resolution) from media_manager.camera. rrrobot owns the camera HARDWARE, so we make that (static, no-frame) calibration available two ways … Either way head tracking works while CameraPipeline owns v4l2." (`main.py:344-356`) | **carry the fact, re-implement the mechanism.** The shell does not inherit the SDK client object model; what carries is "owning v4l2 must not cost you the intrinsics" (section 9) |
| `release_media()` is the WRONG call when the daemon owns media | the branch uses the raw client RPC, "NOT full `release_media()`, which calls `media_manager.close()` and NULLS the camera" | `main.py:352-355`, `386` | quoted at `352-355` | **carry as a warning.** It is the trap the next person hits reverting the bypass |
| Daemon launch line that makes this possible | `python -u /opt/reachy_overrides/daemon_main.py --wireless-version --no-wake-up-on-start --no-media` | `daemon_launcher.sh:41`; confirmed live as pid 925 in results 37 C.2 | "`--no-media`: the daemon does NOT own the camera/mic/WebRTC … This removes the daemon's camera pipeline entirely — no tee/IPC, no camera grab at boot, no release_media handoff. Motors, IK and app-management are unaffected." (`daemon_launcher.sh:29-33`) | **carry.** Results 37 B.1.5 / C.2: no daemon tee, one app at a time, so the app that is current owns the camera and nothing else can see it |
| The documented way back | "Revert the bypass: drop `--no-media` here AND set `RRROBOT_OWN_CAMERA=0`." — both, not either | `daemon_launcher.sh:40` | quoted | **carry.** It is a two-sided switch; half a revert is a camera nobody owns |
| Start is gated on a real frame, not on PLAYING | `cp.start() and cp.wait_for_first_frame(timeout=5.0)`; on failure the pipeline is stopped and `camera_pipeline` stays `None` | `main.py:409-424`, `camera_pipeline.py:436-439` | "Block until the lores branch delivers its first frame (**proves the pipeline actually streams, not just reached PLAYING**)" (`camera_pipeline.py:437-438`) | **carry.** Same rule as the shell's 503-until-first-frame (brief C.1); results 37 C.9 measured ~29 s for the old app to reopen the device after an app switch |
| Failure is total, with no fallback | "On failure rrrobot has no camera (there is no daemon fallback in bypass mode), so callers gate on `start()` and `wait_for_first_frame()`" | `camera_pipeline.py:53-56` | quoted | **carry** |
| `PLAYING` failure names its own cause | `StateChangeReturn.FAILURE` logs "camera busy — is the daemon still holding it? needs `--no-media` / `release_media`" | `camera_pipeline.py:392-400` | quoted | **carry the message.** It is the one error an operator will actually hit |
| Camera must be free of pipewire | stated as a precondition of own-camera mode | `robot/.env.sample:137-138` | "Needs the camera free of pipewire (non-issue in production — nobody logged in)." | **carry as a deployment note.** A logged-in desktop session takes the camera |

## 2. The one pipeline: source caps, format, autofocus

Own-camera mode runs exactly one `Gst.parse_launch` graph, built as a string (`camera_pipeline.py:321-358`).

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Capture mode | `CAM_WIDTH 2304`, `CAM_HEIGHT 1296`, `CAM_FPS 30` | `camera_pipeline.py:81-83`, used at `344-347` | "2304x1296 is the IMX708 wide's 2x2-binned full-sensor mode (**full FOV, so off-axis faces are visible**) — matches what the daemon override selected." (`camera_pipeline.py:77-80`). The daemon-side story is longer: the SDK default `R1280x720at30fps` "reads only a 3072x1728 crop of the 4608x2592 sensor — a 1.5x crop that throws away ~33% of horizontal and vertical field of view. The robot can't see faces off to the sides because the sensor never sees them." (`daemon_main.py:13-19`) | **carry.** The FOV argument is the whole reason for the mode, and the hexapod's camera sits lower and turns more, not less |
| Capture format | `YUY2` (YUYV), packed | `camera_pipeline.py:346` | "YUY2 (YUYV) is the ISP's native packed format and is accepted directly by `v4l2convert` and `v4l2video31jpegenc`." (`camera_pipeline.py:79-80`) | **carry.** It is what makes every branch a hardware convert with no software colour pack |
| Source element | `libcamerasrc af-mode=continuous` | `camera_pipeline.py:345` | reason not recorded at this line. The daemon-side patch gives the mechanism: "AfMode defaults to 0 (manual) — lens parks wherever it boots" (`daemon_main.py:907-908`) | **carry.** `af-mode=continuous` and nothing else — see the next two rows |
| AF metering is whole-frame, and that is deliberate | `AF_USE_CENTER_WINDOW = False`, `AF_WINDOW_FRACTION = 0.5` (unused while the switch is off) | `daemon_main.py:285`, `297` | "DISABLED pending a fix: the first attempt at this (af-windows in 4608x2592 sensor coords) **appears to have landed the window off-centre** — the af-windows units are relative to ScalerCropMaximum, whose coordinate space we need to confirm for the binned 2304x1296 capture mode. With the window mis-placed, AF metered background, focused wrong, and the face went persistently soft → intermittent MediaPipe detection. Until the coordinate space is confirmed, fall back to whole-frame AF metering (af-metering=auto), which is the behaviour from when face tracking was last solid." (`daemon_main.py:287-296`) | **carry the disabled state and the warning.** "Head tracking as focus-following" (`daemon_main.py:915-923`) is an attractive idea that has already gone wrong once; if it is retried, the af-windows coordinate space is the thing to confirm first |
| …and in own-camera mode the daemon AF patch cannot run at all | `_configure_autofocus()` wraps `GstMediaServer._build_libcamera_source` (`daemon_main.py:892`, applied at `1038`). With `--no-media` the daemon builds no media pipeline (results 37 C.2), so there is no `libcamerasrc` for it to configure. The only AF setting that reaches the hardware is the app's own `af-mode=continuous` | `daemon_main.py:934-936`, `1038`; `camera_pipeline.py:345` | structural, not commented — `reason not recorded` | **carry the finding.** Whatever the shell wants from AF, it must set on its own source; nothing in `/opt/reachy_overrides/` will do it |
| `Gst.init` once per process | `_ensure_gst_init()`, double-checked under a lock | `camera_pipeline.py:111-124` | "Initialise GStreamer once per process (idempotent; first call wins)"; the sibling module adds "so racing constructors can't double-initialise" (`jpeg_camera.py:83-86`) | **carry** |
| DMABUF zero-copy, on by default | `use_dmabuf=True` → `v4l2convert output-io-mode=dmabuf-import capture-io-mode=dmabuf` and `v4l2video31jpegenc output-io-mode=dmabuf-import`; empty string → default mmap | `camera_pipeline.py:293`, `300-306`, `335-342` | "import the tee's dmabuf into each v4l2convert's OUTPUT (sink) queue instead of the default mmap, which copies the full 2304x1296 YUYV frame (**~5.9 MB**) into the codec input buffer per frame per branch (**~200 MB/s of memcpy — the dominant camera-pipeline cost, measured input-bound not color-bound**). ISP output is dmabuf, so the import is zero-copy." (`camera_pipeline.py:300-305`) | **carry.** The one measured optimisation in the file, and it is what makes the rate caps "only bound the appsink receive copies" (`main.py:400-402`) rather than the ISP work |
| Every appsink | `emit-signals=false drop=true max-buffers=1 sync=false` | `camera_pipeline.py:331-333` | "the receive thread always pulls the newest frame, never a backlog" (`camera_pipeline.py:322-324`) | **carry** |
| Every branch queue | `queue leaky=downstream max-size-buffers=2` | `camera_pipeline.py:330` | "Leaky queues absorb the tee so a slow consumer can't stall the camera." (`camera_pipeline.py:324-325`). The daemon side states the failure it prevents: "A default (non-leaky) queue that fills — slow client, or no client — **blocks the `tee` and stalls EVERY branch**" (`daemon_main.py:613-617`) | **carry, non-negotiable.** A non-leaky queue on any branch is a camera outage on all of them |
| One drain thread per sink | `_AppSinkReader` thread named `<sink>-receive`, daemon thread, `join(timeout=2.0)` on stop | `camera_pipeline.py:171-184`, `204-241` | "each appsink is drained by its own thread caching the newest frame/bytes" (`camera_pipeline.py:42-43`) | **carry the shape**; see section 6 for what these threads do *not* report |
| Publication discipline | the reader thread only ever **rebinds** the cache under the lock, never mutates a published value; readers take a lock-guarded snapshot | `camera_pipeline.py:139-141`, `186-199`, `226-231` | quoted at `139-141` | **carry** |

## 3. The branches that survive, and their rates

Two branches run on the robot today. The header's ASCII diagram shows three
(`camera_pipeline.py:33-36`) because it was written when three were built — see section 4.

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Branch 1, lores (inference) | `cam. → queue(leaky,2) → [identity drop] → v4l2convert → BGR 320x180 → appsink lores_sink`; `LORES_WIDTH 320`, `LORES_HEIGHT 180` | `camera_pipeline.py:87-88`, `311-312`, `348-349` | "Inference lores — must match the tracker's expected input (see `camera_worker._INFERENCE_WIDTH`). BGR to match the existing consumer." (`camera_pipeline.py:85-86`); the 16:9 choice: "16:9 to match the IMX708 wide sensor modes" (`daemon_main.py:203`) | **carry the branch.** Re-derive the size against whatever detector the hexapod runs — 320x180 is bound to `_INFERENCE_WIDTH`, not to the sensor |
| `_INFERENCE_WIDTH` | `320`, hard-coded | `camera_worker.py:57` | "The native camera frame is roughly 640×480 BGR (~921 KB per frame); shipping that at 25 Hz floods the IPC pipe at ~23 MB/s … Downsampling to 320×240 (≈230 KB / 5.7 MB/s) keeps detection accuracy fine — MediaPipe face detection is robust well below this" (`camera_worker.py:50-56`) | **re-derive.** The comment's whole arithmetic is for a **640×480** source and a **320×240** target; the camera runs 2304x1296 and the branch emits 320x**180**. The value that runs is 320; the reason attached to it describes a camera this robot has not had for months |
| Branch 2, JPEG (the wire) | `cam. → queue(leaky,2) → identity drop → v4l2convert → I420 1920x1080 → v4l2video31jpegenc → image/jpeg → appsink jpeg_sink`; `JPEG_WIDTH 1920`, `JPEG_HEIGHT 1080` | `camera_pipeline.py:99-100`, `313`, `350-352` | "1920x1080 is the largest 16:9 the hardware still-JPEG encoder (video31) accepts (**it caps at 1920 wide**) and matches the wide-face SCRFD-1920 input, so recognition is unaffected. A full-FOV downscale of the 2304x1296 sensor (no crop)." (`camera_pipeline.py:95-98`) | **carry.** Two independent constraints land on the same number; note perception.md section 15 item 3 — the GX10 side has floors documented "at 2304x1296" while the wire carries 1920x1080 |
| The JPEG encoder | `v4l2video31jpegenc` = `/dev/video31` = `bcm2835-codec-encode_image` | `camera_pipeline.py:341-342`; device identity confirmed in results 34 (row 2 of the elimination table) | "the JPEG compression runs on the dedicated still-image encoder (`/dev/video31`)" (`camera_pipeline.py:40`) | **carry the identity.** It is the piece of hardware section 4 is about |
| JPEG quality | `jpeg_quality=65`, set via the V4L2 control `controls,compression_quality=65` through `Gst.util_set_object_arg`; **non-fatal if it fails** — the encoder default is 80 | `camera_pipeline.py:289`, `376-383` | "matches the old cv2.imencode quality of ~65" (`camera_pipeline.py:281-282`). The software path gives the measurement: "Quality 65 (was 85): **~480 KB -> ~200 KB per frame**. The consumers are detectors (SCRFD/pose/depth on the Mac), not humans — recall is insensitive to this range, and transfer time over the robot's WiFi was the perception feed's bottleneck. Resolution is untouched (the SCRFD-1920 distant-face tuning depends on it)." (`debug_api.py:265-269`) | **carry 65, re-derive the bottleneck.** The reason is WiFi transfer time to a Mac; the hexapod's link is not that link |
| Quality is set by a string deserialiser, on purpose | `Gst.util_set_object_arg(enc, "extra-controls", "controls,compression_quality=65")` | `camera_pipeline.py:379-381` | "GstStructure-valued property — set through the string deserialiser, same trick the daemon AF patch uses" (`camera_pipeline.py:374-375`); the daemon patch explains why: PyGObject "raises `TypeError: unknown type GstValueArray`" on direct `set_property` (`daemon_main.py:925-930`) | **carry.** A direct `set_property` here silently is not an option — it raises |
| Per-branch rate cap mechanism | `identity drop-probability=<p> silent=true`, inserted **before** the convert/encode; `p = clamp(1 - target_fps/CAM_FPS, 0, 0.95)`; `p=0` (no element) when `target_fps <= 0` or `>= CAM_FPS` | `camera_pipeline.py:127-132`, `326-333` | "Each branch is rate-limited to what its consumer needs (an `identity drop-probability` before the scale, so **dropped frames cost no ISP/encode work**)" (`camera_pipeline.py:41-43`); "Rate caps drop BEFORE the scale/encode." (`camera_pipeline.py:325`) | **carry.** Note it is probabilistic, not a clock: the branch is capped in the mean, not paced |
| Constructor rate defaults | `lores_fps=20.0`, `jpeg_fps=15.0`, `hd_fps=25.0` | `camera_pipeline.py:290-292` | reason not recorded | **drop.** These are never what runs — every call site overrides them (next row) |
| **The rates that actually run** | `RRROBOT_LORES_FPS` default **15**, `RRROBOT_JPEG_FPS` default **8**, `RRROBOT_HD_FPS` default 25 | `main.py:405-407` | "Per-branch rate caps are env-tunable (**DMABUF makes the scale ~free, so these only bound the appsink receive copies**): lores>=tracker rate, jpeg>=endpoint poll (~4 Hz) — bump for a smoother live view." (`main.py:399-402`) | **carry the rule (each branch ≥ its consumer, with margin); re-derive the numbers.** At 8 fps the drop probability is 0.733; at 15 fps, 0.5 |
| What those rates measure out at | `jpeg_sink 7.8 Hz`, `lores_sink 14.6–16.7 Hz`, from the pipeline's own 10 s counter | results 34, "The two-branch experiment", 2026-09-13T02:50Z (`docs/results/34-reverse-channel-and-the-speaker.md:542-543`) | measured on the robot; Hexapod-side record, not re-measured here | **carry as the baseline** the shell's first window is measured against (brief C.3) |
| Consumer poll rate the JPEG branch is sized for | `FACE_WIDE_POLL_HZ` default `4.0` | `config.py:188` | "endpoint is polled at ~4 Hz by the wide-face service and the brain's camera tool" (`jpeg_camera.py:8-9`); the daemon's dormant branch uses the same logic with a different number: "endpoint is polled at ~4 Hz; 6 keeps it fresh with margin" (`daemon_main.py:232`) | **re-derive.** Perception on the GX10 is the consumer now; its poll rate sets this |
| Tick rate reading the lores branch | `_TICK_HZ 25.0` | `camera_worker.py:113-114` | "Keep at the original 25Hz so face-tracking smoothness is unchanged across the main → subprocess inference move." | cross-reference **body-motion.md** — the tick is the motion/attention loop's clock; recorded here only because it sets the floor under `lores_fps` |
| Lores read is best-effort with a software fallback | tick reads `camera_pipeline.get_lores_frame()`; `None` → `_downsample_for_inference(frame)`; in own-camera mode `frame` is always `None`, so **there is no fallback** — a stale lores branch means no inference frame that tick | `camera_worker.py:1410-1435`, `1401-1402`, `875-898` | the fallback's own cost: "`INTER_LINEAR`: fast (~5 ms) but at a 7.2× ratio it samples only 4 of every ~52 source pixels — severe aliasing that degrades the face (intermittent MediaPipe detection) and spawns face-like artifacts"; the two-stage `INTER_AREA` it uses instead runs "~15-20 ms" (`camera_worker.py:1216-1225`) | **drop the software downsample** (there is no full-res frame to downsample in this architecture) and **carry the finding**: in own-camera mode the lores branch has no understudy |

## 4. The third branch, and the codec wedge — which has now happened twice

This is the section the surviving design is shaped by. **A third branch carrying a `v4l2convert`
into the Pi's `bcm2835-codec` has wedged the whole camera pipeline twice, in two different
processes, three months apart.** Neither time was a root cause found.

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| **Wedge 1 — the daemon, ~2026-07-10.** Adding a hardware-JPEG branch (`v4l2convert` + `v4l2video31jpegenc`) to the daemon's live shared pipeline killed **every** branch | branch disabled by a master switch: `ENABLE_JPEG_BRANCH = False` | `daemon_main.py:244`, gate at `774-775` | "CURRENTLY OFF: adding this branch's `v4l2convert` + `v4l2video31jpegenc` to the daemon's live pipeline **wedged the WHOLE shared pipeline (lores + full-res + jpeg all stopped delivering — sockets bound, zero frames, stuck pre-PLAYING)**. Root cause under investigation (suspected bcm2835 codec-instance interaction with the real ISP dmabuf source, which the isolated software-jpegenc tests did not reproduce). Leave FALSE until the branch is validated against the live pipeline in isolation." (`daemon_main.py:237-244`, 2026-07-10) | **carry the switch's lesson, drop the branch.** The daemon has no camera pipeline under `--no-media` |
| The avoidance that produced the current design | move the whole media path in-process, where the topology is plain appsinks instead of the daemon's IPC sinks | `camera_pipeline.py:16-22`, `30-31` | "The daemon's shared GStreamer pipeline is FRAGILE: teeing a hardware `v4l2video31jpegenc` branch into it (for hardware /camera/latest.jpg) wedged the whole pipeline — lores + full-res + jpeg all stopped delivering. **The wedge is specific to the daemon's IPC-sink topology (multiple `unixfdsink`/`shmsink` wait-for-connection sinks); an in-process pipeline with plain appsinks does not have it (verified standalone: 2304x1296 → tee → [lores + hardware-JPEG] runs clean).**" (`camera_pipeline.py:18-22`) | **carry with the correction below.** This diagnosis — "it is the IPC sinks" — is the claim wedge 2 falsified |
| **What the "verified standalone" claim actually covers** | **two** branches: "2304x1296 → tee → [lores + hardware-JPEG]" | `camera_pipeline.py:22` | results 34: "`camera_pipeline.py:17-22` asserts the in-process version is safe because it was 'verified standalone' — **but that verification was of two branches, and the deployed configuration runs three. That is the topology the kernel is complaining about.**" (`docs/results/34-…:447-450`, 2026-09-13) | **carry as the hard limit.** The validated topology is two branches. Brief C.1 states it as a rule: "exactly two branches … and never a third" |
| **Wedge 2 — the app, 2026-09-06 / 09-11 / 09-12.** Three camera deaths on the Pi, with the app running three branches | the third branch is the 960x540 ASD HD branch — GStreamer's `queue2`, whose streaming task `queue2:src` is the thread the kernel names | results 34 §"What actually wedges" (`:428-436`); kernel trace at `:231-245` | "a thread parks uninterruptibly in `v4l2_m2m_fop_poll` and never comes back. **Nobody takes the camera away from the app; the app still owns it, wedged, right up to the moment it is SIGKILLed.**" (`docs/results/34-…:200-203`). The kernel: `task:queue2:src state:D` … `v4l2_m2m_fop_poll+0x38/0x80 [v4l2_mem2mem]`, repeating to **1208 s** then `Future hung task reports are suppressed` (`:234-245`) | **carry the whole finding.** The in-process topology did **not** immunise the pipeline; only the branch count changed the outcome |
| The three-signal differential between a real wedge and a clean restart | (1) `App did not stop within timeout, forcing termination`; (2) `bcm2835-codec … device_run: Failed submitting ip buffer` / `vc_sm_cma_import_dmabuf … failed`; (3) `videobuf2_common: driver bug: stop_streaming … leaving buffer N in active state`. **Not** fault markers: the `dw9807` AF-VCM I2C errors and the USB reset, which appear in all four events including the control | results 34 `:308-315`, control at `:296-307` | "The differential between a real fault and a clean restart is exactly three things, present in events 2 and 3 and absent in C" | **carry.** This is the shell's wedge detector, already validated against a control |
| The fix that was taken | `ASD_BINDER_ENABLED=false`, dropping to two branches, at **2026-09-13T02:50:00Z** | results 34 §"The two-branch experiment" (`:523-552`); `config.py:581` (default is already `"false"` in the tree); results 37 B.1.3 confirms `ASD_BINDER_ENABLED=false` on line 194 of the live `.env` | "**No `hd_sink` line after the restart.** The third branch — `queue2:src`, the one the kernel named parked in `v4l2_m2m_fop_poll` — **is gone, and the two the app's own comment says were verified are the two that remain.**" (`:545-547`). Proof is the pipeline's own start line, which names its branches: `CameraPipeline started: 2304x1296@30fps -> lores 320x180, JPEG 1920x1080 (q65)` with no `HD 960x540` (`:540-541` against `:304`) | **carry.** Two branches is the shipped, dated, attributable state |
| What it is **not** | not a root cause, not a proof | results 34 `:549-552`, `:420-424` | "Dated so the next death, or its absence, is attributable: from 2026-09-13T02:50:00Z the Pi runs two branches. **If the codec wedges again on two, the branch count is excluded and the SDK pin to 1.8.4 is the next experiment — and that one is Ryan's**, being 38 packages." (`:549-552`) | **carry the open question.** A shell that wedges on two branches is evidence, not a bug to chase alone |
| The cost paid for two branches | the Pi's mouth-motion active-speaker binder | results 34 `:554-559` | "the brain's own speaker binder is meant to replace it — **but it has never bound**: `speaker_bindings` has 0 rows … **So the replacement is a few hours old and unproven**, and this trade is a real one until a binding appears." | **carry the ledger entry.** ASD is audio's; slice 3 inherits this debt, not slice 2 |
| Where the third branch is wired, if it is ever wanted again | `enable_hd=config.ASD_BINDER_ENABLED` at construction; `hd_frame_source()` adapts it to the ASD worker's `get_frame()/start()/stop()` interface with no-op lifecycle | `main.py:404`, `540-546`; `camera_pipeline.py:314-319`, `441-465` | "the HD mouth-crop copy only runs while ASD is actively pulling frames (a fresh face in view), not continuously" (`camera_pipeline.py:314-316`) | **drop from slice 2.** If audio ever wants it back, it is a branch-count change and therefore a wedge experiment, announced as one |
| Constant kept for the record | `HD_WIDTH 960`, `HD_HEIGHT 540` | `camera_pipeline.py:92-93` | "~3x the mouth pixels of the 320x180 stream so a few feet of recession still leaves a usable ROI." (`camera_pipeline.py:90-91`) | **drop** |
| The related transport trap, same hardware, same week | a JPEG branch cannot be served over `unixfdsink` | `jpeg_camera.py:31-33`; `daemon_main.py:677-683` | "the lores branches use `unixfdsink` because raw video is dmabuf-backed and unixfd passes memory by file descriptor. The JPEG encoder emits regular (non-fd) CPU memory, **which unixfd silently cannot transport (0 frames flow)**." (`daemon_main.py:677-682`) | **carry as a caution.** "Connects and delivers nothing" is the same symptom as the wedge and a different cause; `wait_for_first_frame` is what separates them |

## 5. The JPEG route to the wire: `/camera/latest.jpg`

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| Route | `GET /camera/latest.jpg` on the app's debug API, port 8765 | `debug_api.py:119`, `424`, `451-452`; brain side `brain/reachyd/tools/camera.py:23` | "The camera endpoint is the integration point" (`debug_api.py:5-7`) | **carry the path.** Contract v2 4.10.4 freezes its response shape |
| Fast path | `camera_worker.get_latest_jpeg()` → `(seq, bytes)` straight to the wire; no full-res pull, no `cv2.imencode` | `debug_api.py:216-241`; `camera_worker.py:787-797` (`src = self.camera_pipeline or self.jpeg_source`) | "the daemon's hardware JPEG encoder already produced compressed bytes … Serve them straight to the wire" (`debug_api.py:222-224`) | **carry** |
| ETag shape | `"<salt>-j<seq>"` on the hardware path; `"<salt>-<seq>"` on the software path | `debug_api.py:230`, `251` | "The 'j' ETag prefix keeps this seq space distinct from the software path's **so a mid-run fallback can't 304-collide**." (`debug_api.py:225-226`) | **carry verbatim.** Contract v2 4.10.4 has already frozen `"<boot salt>-j<encoder sequence>"` |
| The salt | `f"{int(time.time()):x}"`, taken once at server construction | `debug_api.py:149` | "the capture seq resets on daemon restart, so an unsalted `f<seq>` could **falsely 304-match a client's etag from the PREVIOUS boot**. Boot-time salt disambiguates." (`debug_api.py:147-148`) | **carry** |
| The seq is a counter, not a clock | `_AppSinkReader._seq += 1` per converted sample, per process | `camera_pipeline.py:226-231`, `194-199` | the counter's own purpose: "Frame IDENTITY for consumers that cache derived artifacts — the debug API keys its encoded JPEG (and its ETag) on this, so an unchanged frame is never re-encoded or re-sent." (`camera_worker.py:415-418`, the parallel full-res counter) | **carry the counter, and add what it cannot do.** Results 31 C.5.2 / contract 4.10.4: the Pi puts **no** frame timestamp on the wire, the headers are exactly Server, Date, Content-Type, Content-Length, Cache-Control, ETag — **no Last-Modified** — so perception cannot split its own latency from the link's. That is what slice 2 Part C's `frame_ts` fixes |
| Conditional GET | `If-None-Match` equal to the current ETag → `304` with `ETag` + `Cache-Control` and **no body** | `debug_api.py:231-236`, `252-257` | "Unchanged frame -> 304 with no body — no encode, no ~200 KB transfer (**304 MUST NOT carry a body**)." (`debug_api.py:249-250`) | **carry exactly** (results 37 B.2: preserve the shape) |
| `Cache-Control` | `no-cache` on the 200 and the 304 — overriding the `_respond_bytes` default of `no-store` | `debug_api.py:206`, `234`, `239`, `255`, `282` | "no-cache (NOT no-store): **permits exactly the If-None-Match revalidation** the presence CameraFetcher already sends." (`debug_api.py:280-281`) | **carry.** `no-store` here would silently disable the 304 path |
| No frame → 503, never a stale frame | `503 {"error": "no camera frame available"}`; `503 {"error": "camera_worker not initialized"}` before the worker exists | `debug_api.py:218-220`, `246-248` | results 37 C.8: the shell reported `frame_source: "none"`, `camera: "unknown"` — "the shell does not pretend to a camera it has not got, which is why `/camera/latest.jpg` answers 503 and not a stale frame" | **carry.** Also the wedge's own app-level signature: `503 38B` while the tick still ran at 24.7–24.9 Hz (results 34 `:224-227`) |
| Software fallback (OFF path only) | pull full-res frame + seq, `cv2.imencode(".jpg", frame, [IMWRITE_JPEG_QUALITY, 65])`, cached by seq under a lock | `debug_api.py:243-285`, `258-277` | "The Mac's presence daemon polls at 4 Hz with If-None-Match; encoding per-request at quality 85 (~480 KB) cost **0.4-1.1 s per fetch** on the CM4 + WiFi and **capped the whole perception feed at ~1 Hz**. Encode ONCE per new capture, answer 304 for unchanged frames (ThreadingHTTPServer → lock)." (`debug_api.py:141-144`) | **drop the path, carry the number.** It is the cost the hardware encoder exists to avoid |
| Body cap on the brain's side | `MAX_BYTES = 4_000_000`, `DEFAULT_TIMEOUT_S = 4.0`; fail-soft dict, never an exception | `brain/reachyd/tools/camera.py:24-25`, `36-48` | "guard against a runaway/streamed body" (`:25`); "Fail-soft: a dict with `ok=False` + reason, never a raised exception (the model decides whether to retry / narrate)." (`:6-7`) | **carry.** A 1920x1080 q65 frame is ~100–400 KB (`daemon_main.py:738-739`), so 4 MB is ~10× headroom |
| The endpoint is unauthenticated, and the brain already sends a bearer anyway | `Authorization: Bearer <cfg.token>` sent if configured | `brain/reachyd/tools/camera.py:5-6`, `31` | "The endpoint is unauthenticated today; we send the shared bearer (`cfg.token`) so it keeps working once the robot adds auth" | **carry.** Pi-side item 15 (the unauthenticated daemon API) is slice 3's; this row records that the client side is already ready |
| Consumer-side error-log throttle | first failure logs immediately; a heartbeat at most once per `_fail_log_interval_s = 60.0`; one recovery line; every retry still **counted** | `service/app/presence.py:536`, `605-608`; asserted in `service/tests/test_camera_throttle.py:14-45` | "a camera that's down for hours must not write one log line per retry (**that grew stderr.log to 624 MB**)" (`service/tests/test_camera_throttle.py:1-3`) | **carry the rule.** GX10-side now, not Pi-side — but the shell's own camera-fault logging needs the same shape, and the test is the model: a flood of 500 retries produces one line and a count of 500 |

## 6. Staleness, demand gating, and what the pipeline does not report

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| `_STALE_S` | `0.5` s — `get_lores_frame()` / `get_hd_frame()` return `None` past it | `camera_pipeline.py:104`, `186-192` | "`get_*_frame()` returns None once the cache is older than this — the pipeline stalled (camera lost, element error). Callers fall back / re-init." (`camera_pipeline.py:102-103`); numeric value: reason not recorded | **carry the rule, re-derive the number** against the shell's lores rate |
| `_JPEG_STALE_S` | `2.0` s | `camera_pipeline.py:105`, `432-434` | the sibling module gives the arithmetic: "At ~6 fps a 2 s window tolerates transient hiccups without dropping the endpoint to 503." (`jpeg_camera.py:72-76`) | **re-derive** from the shell's JPEG rate the same way (≈12–16 frames of slack) |
| `_DEMAND_WINDOW_S` | `0.5` s of hysteresis; `get()` stamps `_last_demand`, the reader **drains the sample anyway** and skips only the copy | `camera_pipeline.py:108`, `186-187`, `218-220` | "only run the (expensive) per-frame convert while a consumer pulled recently. **The appsink is still DRAINED every tick so the pipeline never backs up** — we just skip the copy when nobody wants it. Used for the HD/ASD branch (~1.5 MB/frame) … ~0.5 s hysteresis so brief gaps don't thrash." (`camera_pipeline.py:155-160`) | **carry the pattern, drop the instance.** The only demand-gated branch is the HD one, which is gone (section 4). The pattern — drain always, copy on demand — is worth keeping for any future optional branch |
| Staleness is silent | the stale check returns `None` and logs nothing | `camera_pipeline.py:190-192` | results 34's recommendation 2: "Today the staleness check exists but is **per-read and silent** (`camera_pipeline.py:190`, returns `None`, logs nothing)." (`:479-481`) | **re-derive as a fault, not a `None`.** The shell should log one ERROR and set a health flag when lores returns `None` for more than N seconds — results 34's own recommendation 2 |
| The throughput counter cannot report zero | every 10 s the reader logs `%d frames / %.1fs = %.1f Hz`, **but the log line sits after the blocking `pull-sample`** | `camera_pipeline.py:212`, `233-240` | results 34's recommendation 3: "Move the 10 s throughput log off the blocking path, or give `pull-sample` a timeout. As written, **the one counter that would say `0.0 Hz` can never print, because it sits after the call that hangs.**" (`:482-484`) | **re-derive.** A health counter that cannot express the unhealthy state is not a health counter. This is also why "no sink lines at all" is the wedge's app-level signature (results 34 `:226-227`) rather than a `0.0 Hz` line |
| No GStreamer bus watch | `get_bus()` / `add_signal_watch()` appear **nowhere** in `robot/src/rrrobot/*.py` (verified by grep at `487a4db`) | absence; results 34 `:485-487` | "`CameraPipeline` never calls `get_bus()` / `add_signal_watch()`, so **`GST_MESSAGE_ERROR` from the wedged encoder is thrown away.**" | **re-derive: add one.** The pipeline's own error channel is the cheapest instrument nobody was reading |
| No self-heal | nothing tears the pipeline down and rebuilds it when frames stop; recovery is an operator's `restart-current-app` | absence in `camera_pipeline.py` / `camera_worker.py`; results 34 `:496-498` | "**Have the app reclaim the camera** — a watchdog that tears the `CameraPipeline` down and rebuilds it when frames stop, which is what the manual `restart-current-app` achieves in **51 s** today." | **re-derive with care.** Results 34 `:292-294`: at the wedge the Python camera-worker thread exits cleanly in 5 s but the **process** cannot exit and is SIGKILLed 15 s later, because another thread is parked in the kernel on the codec. An in-process rebuild may not be able to free the device |
| Stop order | readers stopped (2 s join each) before the pipeline goes to `NULL` | `camera_pipeline.py:413-420`; app teardown at `main.py:1409-1413` | reason not recorded | **carry** |

## 7. The dormant IPC path — what is dead code in this architecture

Kept because the files are in the wheel and will be read by whoever ports next. **None of it can run
on the robot today**: the daemon runs `--no-media` (results 37 C.2), so it binds no camera socket,
so every `start()` below returns `False`.

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| `LoresCameraSource` | `unixfdsrc` client of `/tmp/reachymini_camera_lores_socket`, 320x180 BGR; `_LORES_STALE_S 0.5` | `lores_camera.py:96`, `105-108`; daemon side `daemon_main.py:195`, `202-203`, `598-651` | "The rescale runs on the Pi's `bcm2835-codec` ISP block via `v4l2convert` — zero CPU." (`lores_camera.py:19-20`) | **drop the module.** The idea (hardware prescale for inference) is carried by branch 1 |
| `JpegCameraSource` | `shmsrc` client of `/tmp/reachymini_camera_jpeg_socket`; `_JPEG_STALE_S 2.0`; the daemon branch it reads is `ENABLE_JPEG_BRANCH = False` | `jpeg_camera.py:65`, `76`, `137-151`; `daemon_main.py:244` | the module's whole premise was wedge 1's branch (section 4) | **drop.** It is a client for a branch that has never been enabled since the day it wedged |
| `wait_for_first_frame` as a fail-closed gate | full-res capture loop is skipped only if the JPEG source is **both** configured **and** proven to deliver within `3.0 s` | `camera_worker.py:900-917`; `jpeg_camera.py:217-227` | "The pipeline reaching PLAYING is **not proof of delivery** — a connected-but-silent stream (wrong transport, stalled encoder) would otherwise black out /camera/latest.jpg with no fallback. Gating on a real first frame makes a broken JPEG path fail closed" (`camera_worker.py:900-906`) | **carry the rule.** The own-camera path already applies it with a 5 s timeout (`main.py:409`) |
| Daemon full-res throttle | `THROTTLE_MAIN_IPC = True`, `MAIN_IPC_FPS = 8` | `daemon_main.py:257-258` | "the SDK serves it at the camera's 30 fps and the client burns ~40% of a CM4 core converting every frame to BGR … Only safe with the lores branch on — lores then feeds inference, so the full-res branch is no longer on the tracking path." (`daemon_main.py:246-254`). **And the wedge left a fingerprint here:** "(Was briefly lowered to 4 for the hardware-JPEG experiment; restored to 8 with that branch disabled — see ENABLE_JPEG_BRANCH above.)" (`:255-256`) | **drop** |
| App-side full-res throttle | `_CAPTURE_THROTTLE_HZ = 6.0`, applied only when `lores_source is not None` | `camera_worker.py:64`, `974-981` | "With lores active the full-res `_capture_loop` only serves the ~4 Hz /camera/latest.jpg endpoint (FACE_WIDE_POLL_HZ), so pulling flat-out (~15-18 fps, **~47% of a core**) is wasted CPU. ~6 Hz keeps the endpoint fresh with margin." (`camera_worker.py:59-63`) | **drop the loop, carry the ratio rule** (a branch runs at its consumer's rate plus margin, never at the sensor's) |
| `wait-for-connection` dormancy | daemon sinks set `wait-for-connection=True`, `async=True` (raw) / `sync=False` (JPEG); `shm-size = 8 MB` | `daemon_main.py:638-639`, `740-745` | "the branch goes dormant (`queue:src` parks, `v4l2convert` idles) instead of draining the tee at 30 fps and burning a core for nobody … **This is what makes the HD branch FREE when the ASD client isn't connected.**" (`daemon_main.py:632-637`) | **drop, and note the irony**: the branch that was "free" when nobody connected is the branch that wedged the codec once someone did |
| Daemon WebRTC branch | replaced by a `fakesink`; "Side effect: dashboard video goes blank" | `daemon_main.py:68-71`, `1032` | "At 2304x1296 the WebRTC branch breaks because the Pi's hardware H264 encoder (`/dev/video11`) maxes out at 1920x1920. `v4l2h264enc` fails caps negotiation, GStreamer propagates the error across the `tee`, **the whole pipeline tears down — including the IPC branch that rrrobot actually uses.**" (`daemon_main.py:30-37`) | **carry the hardware fact** (H264 capped at 1920x1920, and an error on one tee branch takes down all of them), **drop the patch.** The H.264/RTP branch is explicitly out of scope for slice 2 and is "a later measurement against the wedge row" (brief, Out of scope) |
| SDK version the patches were confirmed against | `reachy_mini` **1.7.3** at `/venvs/mini_daemon/` | `daemon_main.py:104-105` | "Confirmed against reachy_mini installed at /venvs/mini_daemon/ at SDK version 1.7.3 (see daemon_status.version reported in journalctl)." | **carry as a caveat.** Results 34 `:420-424`: an SDK update is "the sole surviving correlate" of wedge 2 and the pin back to **1.8.4** is the untried experiment — so the version that is installed now is neither 1.7.3 nor established |
| The patches announce their own breakage | "If any signature changes, the patches log loudly to journald and fall through to vanilla SDK behaviour; the daemon still starts. Worst case you lose FOV but the robot keeps running." | `daemon_main.py:170-174` | quoted | **carry the principle** into any shell-side monkey-patching: fail loud, fall through, keep the robot up |
| The documented recovery | `rm /etc/systemd/system/reachy-mini-daemon.service.d/override.conf`, `systemctl daemon-reload && systemctl restart reachy-mini-daemon.service` | `daemon_main.py:172-174`; `override.conf.template:10-11` | quoted | **carry.** This is the way back for the daemon half of section 1's two-sided switch |

## 8. What the throttles cost and what they saved (measured, `robot/docs/cpu-contention-review.md`)

Every percentage quoted as a reason above traces to one document in the RRRobot tree,
`robot/docs/cpu-contention-review.md` (375 lines, "Status: Phases 1+2 complete (2026-05-21)").
It is a real, dated, measured review, not a comment, and it is the origin of the rule that each
branch runs at its consumer's rate. Its numbers are from **2026-05-21 on the CM4**, before the
in-process pipeline existed — they justify the shape, not the values.

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| The finding the whole design rests on | the three camera threads total ~129 % — ~68 % of the main process, ~1.3 of the Pi's 4 cores | `robot/docs/cpu-contention-review.md:78-80`, summary at `:16-19` | "**The camera path is the entire CPU problem** — ~129 % of the main process's ~190 %. A global capture downscale was considered and **rejected** (the `/camera/latest.jpg` endpoint genuinely needs full resolution). The fix **splits the full-res path from the inference path**" (`:16-19`, 2026-05-21) | **carry the split.** Two consumers at two resolutions is why there are two branches, and section 4 is why there are not three |
| The per-thread baseline | `camera-capture` ~47 % (`media.get_frame()`), `queue0:src` ~42 % (SDK YUY2→BGR convert), `camera-worker` ~40 % (`_downsample_for_inference` 2304→320), `movement-loop` ~8 % (47 Hz SCHED_RR) | `:66-74` | measured, "Run 3 — per-thread, resolved", 2026-05-21 | **re-derive on the hexapod.** Cross-reference **body-motion.md** for the `movement-loop` row (the RT priority split) |
| The two consumers, stated as a table | `/camera/latest.jpg` 2304×1296 at ~4 Hz; local face tracking 320×180 at 25 Hz | `:100-104` | "The waste: `_capture_loop` pulls full-res **flat-out (~15–18 fps, ~47 %)** and `_tick_loop` `INTER_AREA`-downsamples full-res (~40 %) — far more than *either* consumer needs." (`:106-110`) | **carry the method**: write the consumer table first, then size the branches |
| Phase 1 + 2 measured outcome | `camera-capture` ~47 % → ~21 %, `camera-worker` ~40 % → ~20 %, `queue0:src` ~40 % → ~16 %, `main` ~190 % → ~110 %; vision inference **~130 ms → ~37-40 ms**; tick skips ~70 per 5 s → ~4 per 5 s | `:129-133`, `:150-158`, `:186-188` | "Decisively: **vision inference ~130 ms → ~37-40 ms** … vision now keeps up with the 25 Hz tick and face tracking holds a lock across hundreds of consecutive frames." (`:154-158`) | **carry as the standard of proof.** The throttle was judged by whether tracking locked, not by the CPU number |
| Where `MAIN_IPC_FPS 8` / `drop-probability 0.733` come from | the daemon's own log line, quoted from the run | `:151-154` | "`Main-IPC throttle: full-res IPC branch rate-limited to ~8 fps (identity drop-probability=0.733, src=30 fps)`" | **carry the arithmetic** (`1 - 8/30 = 0.733`), **drop the branch** (section 7). The same formula is what `camera_pipeline._drop_probability` computes |
| Why the lores receive thread exists at all | polled once per 25 Hz tick, `get_frame()` **missed on ~½ the ticks** and the expensive software downsample ran as the fallback | `:160-167` | "the in-process lores GStreamer streaming thread is scheduled in bursts … Fix: `LoresCameraSource` now runs a dedicated `lores-receive` thread that blocking-pulls frames and caches the newest; `get_frame()` just reads the cache. **The tick no longer races the streaming thread**" (`:160-168`, Phase 3, 2026-05-21) | **carry.** This is why `_AppSinkReader` is a thread and not a callback — the pattern predates the in-process pipeline and was measured before it |
| **An idle branch is not a free branch** | a `unixfdsink` left at the default `wait-for-connection=false`, with the app stopped, burned **~42 % of a daemon core** (daemon total ~141 %) | `:212-238`, cause and cost at `:222-229`, symptom at `:218-220` | "With no client connected — whenever the app is stopped — the sink discards buffers as fast as they arrive instead of blocking, so `queue_lores:src` drains the tee at 30 fps and runs `v4l2convert` for no consumer … The daemon is a persistent systemd service, not restarted per app run, so **the load carries into every later run and starves the 47 Hz motion loop**." (reported 2026-05-21) | **carry the rule.** A branch nobody reads must be dormant or absent; the symptom was "robot performance degrades after 3–4 app start/stop cycles, motor movements pause", correlated with restart count and not run duration — a camera bug that presented as a motion bug |
| The acquire-path rate cap | full-range detector capped to ~5 Hz from 23 Hz; slow-path CPU ~100 % of a core → ~25 %; worst-case acquire latency ~80-160 ms → ~280-360 ms | `:240-346` (§10, 2026-05-23); the table at `:334-340` | "when the local face tracker loses its primary track AND the wide-face hint is unavailable, inference falls back to the full-range BlazeFace detector running on the whole 320×180 frame at ~100-150 ms/inference. At 23 Hz camera tick rate this saturates a core" (`:8-15`, 2026-05-23) | cross-reference **body-motion.md** — this throttles the tracker, not the camera; recorded here only so the next reader knows §10 of that document is not a camera rule |
| Discarded, with the reason | a global capture downscale to `R1280x720at30fps` | `:201-206` | "rejected: `/camera/latest.jpg` and the wide-face recognition service need the full 2304×1296." | **carry the constraint** if it still holds; the JPEG branch now serves 1920x1080, so re-check what the GX10's detector actually needs |

## 9. Calibration: the camera's intrinsics (the consumer is in body-motion.md)

The **camera** owns these numbers; the control loop that uses them — `look_at_image`, loop gain,
overshoot — is `docs/rules/body-motion.md`. Recorded here once, not twice.

| rule or constant | value | source | reason (quoted, dated) | port note |
|---|---|---|---|---|
| `IMX708_WIDE_HFOV_DEG` | `98.0`, defined **twice** and required to stay in sync | `_camera_override.py:73`; `daemon_main.py:273` | "98°, **NOT the 102° 'Camera Module 3 Wide' datasheet headline — that 102° is the DIAGONAL FOV.** … 98° is derived from the SDK's own factory-calibrated intrinsics: `ReachyMiniLiteCamSpecs.K` … has fx≈2001.8 px at the 3840×2592 readout … so at the 2304×1296 2×2-binned full-sensor mode fx≈1000.9 px → HFOV = 2·atan((2304/2)/1000.9) ≈ 98.0°." (`_camera_override.py:53-69`) | **carry the number and the derivation; name it once.** Two constants that "must be kept in sync" is a bug waiting; the shell has one process |
| What the SDK gets wrong | `scale_intrinsics` scales fx and fy by different ratios for a 16:9 target from a 3:2 reference, producing `fx != fy` — "geometrically impossible for square sensor pixels" | `_camera_override.py:135-145`; `daemon_main.py:51-58` | two statements of the magnitude disagree: `_camera_override.py:143-145` says "The resulting K **overestimates** focal length by ~30%, `look_at_image` **underestimates** angular offsets by the same factor, and head tracking visibly **undershoots**"; `daemon_main.py:57-58` says "`look_at_image()` then underestimates angular offsets by ~30% and head tracking visibly undershoots" | **re-derive from first principles.** Both comments agree on the *direction* (undershoot) and the ~30 %; the patched form is the one to carry, not the arithmetic story |
| The replacement K | `fx = fy = (W/2)/tan(HFOV/2)`, `cx = W/2`, `cy = H/2` | `_camera_override.py:150-151`, `193-198` | "square-pixel pinhole … centred principal point" (`:150-151`) | **carry** |
| Where the patch applies | **only** full-FOV (`abs(crop_scale - 1.0) < 1e-6`) **and** 16:9 (`abs(target_aspect - 16.0/9.0) < 0.01`); every other case falls through to the SDK | `_camera_override.py:176-191` | "Only override the specific case the SDK gets wrong: full-FOV 16:9 targets. Other cases fall through unchanged." (`:176-177`) | **carry the narrowness** |
| Stated trade-off, still open | nominal lens HFOV, "±5-10%" per-unit lens tolerance | `_camera_override.py:153-156` | "For a tighter fit, run the SDK's `tools/camera_calibration/acquire.py` and bake the per-unit K into `camera_specs.K` — then remove this patch." | **re-derive: calibrate the hexapod's own lens.** The patch is explicitly a stand-in for a calibration nobody ran |
| Patched in both directions | `camera_base.scale_intrinsics` **and** `camera_utils.scale_intrinsics` are both rebound | `_camera_override.py:206-207` | "both processes need the fix because the daemon and client each construct their own MediaManager / GStreamerCamera and each run scale_intrinsics in their own process." (`:158-162`) | **carry the finding** (two import sites for one function), **drop the patch** |
| Import-time, unconditional | `_camera_override` runs its patches at module import; "Imported for side-effect at the top of `main.py` — must run before any `reachy_mini.media` import" | `_camera_override.py:24-25`, `214-224` | "K-matrix override is independent of the spec/default override above — it kicks in whenever a 16:9 full-FOV target is asked for, including the SDK's bare-default 1280x720 mode. So apply it unconditionally." (`:221-223`) | **carry the ordering constraint** if any SDK shim survives |
| Mode discovery (**which branch this robot takes: section 11.1**) | `REACHY_CAMERA_MODE` env first, else `GET http://localhost:8000/api/camera/specs` with a `2.0 s` timeout; on failure "using SDK defaults" | `_camera_override.py:48`, `76-91` | "Fall back to querying the daemon's `/api/camera/specs` endpoint so we converge on whatever the daemon decided regardless of env inheritance." (`:20-22`) | **carry the converge-on-the-daemon rule.** The silent-caps-mismatch failure it prevents is worth quoting: "the client negotiates caps for the SDK's bare-default `R1280x720at30fps` while the daemon emits e.g. `R2304x1296at30fps`. Result: **a silent caps mismatch where `media.get_frame()` perpetually returns None** and no frame ever reaches camera_worker." (`:11-15`) |
| Native pixel dims when there is no full-res frame | parsed from `REACHY_CAMERA_MODE` by `r"R(\d+)x(\d+)"`, falling back to `(2304, 1296)` | `camera_worker.py:799-812`, set at `887` | "Used to fill `_native_frame_size` for look_at_image when the full-res capture loop is skipped (hardware-JPEG mode). Falls back to the daemon's default full-FOV mode 2304x1296 if the env is unset/unparseable." (`:801-805`) | **carry the rule.** The pixel coordinate frame `look_at_image` works in is the **2304x1296 sensor frame**, not the 320x180 lores frame or the 1920x1080 JPEG — three coordinate spaces, one loop. Consumer detail: **body-motion.md** |

## 10. Caveats: where the comment and the code disagree

Each row names which one runs.

1. **The module header draws three branches; two run.** `camera_pipeline.py:33-36` diagrams
   lores + HD + JPEG, and `:49-51` lists three consumers. **The code runs two** since
   2026-09-13T02:50Z, because `enable_hd=config.ASD_BINDER_ENABLED` (`main.py:404`) and the live
   `.env` has `ASD_BINDER_ENABLED=false` (results 37 B.1.3, line 194; tree default `config.py:581`).
   The diagram is not wrong about what the code *can* build — it is wrong about what is deployed,
   and section 4 is why that distinction matters more here than anywhere else in this file.
2. **`.env.sample` says the HD branch is not wired in own-camera mode; it is.**
   "ASD mouth-crop (HD branch) not wired in this mode yet" (`robot/.env.sample:136`) against
   `main.py:540-541` (`self._asd_hd_lores = self._camera_pipeline.hd_frame_source()`) and
   `camera_pipeline.py:441-465`. **The code runs**: it is wired, and gated on `ASD_BINDER_ENABLED`.
3. **`.env.sample` says own-camera "calls `release_media()`"; it usually does not.**
   `robot/.env.sample:131` against `main.py:357-390`, which calls `release_media()` **only** when
   the daemon still holds a camera object, and injects a calibration stand-in otherwise. Under
   `--no-media` — the deployed configuration — the injection branch is the one that runs.
   `camera_pipeline.py:24-28` and `main.py:333-334` hedge correctly ("a no-op if the daemon runs
   `--no-media`"); `.env.sample` does not.
4. **`_add_jpeg_branch`'s docstring says `unixfdsink`; the code makes a `shmsink`.**
   `daemon_main.py:659` against `:683`. **The code runs**, and the distinction is the entire point
   of `:677-682` eleven lines below the docstring that gets it wrong.
5. **`_INFERENCE_WIDTH`'s reason describes a different camera.** `camera_worker.py:50-56` reasons
   from "roughly 640×480" native and a "320×240" target; the camera is 2304x1296 and the branch is
   320x180. **The value 320 runs**; its stated justification is stale (section 3).
6. **`camera_pipeline.py:18-22`'s wedge diagnosis is narrower than the evidence.** It attributes the
   wedge to "the daemon's IPC-sink topology (multiple `unixfdsink`/`shmsink` wait-for-connection
   sinks)" and says "an in-process pipeline with plain appsinks does not have it." Results 34
   (2026-09-13) found the in-process pipeline with plain appsinks wedging the same codec. **The
   code's two branches run; the comment's explanation for why two is safe does not hold.** What
   survives is the empirical rule, not the mechanism: two branches were validated, three were not.
7. **`main.py:306-330` is a 25-line comment about the daemon lores branch attached to the
   own-camera block.** It describes `REACHY_ENABLE_LORES`, "Phase 1 of the CPU-contention fix" and
   a latency-jitter story, and it runs straight into the own-camera comment at `:331` with no
   blank line. The block it documents is at `:429-454`. **Nothing between `:306` and `:330`
   describes the code at `:339-427`.**
8. **The `~54 %` figure has no source in the tree.** `main.py:334-335` and
   `camera_pipeline.py:12-14` both attribute "~54 % of rrrobot's main core" to receiving and
   deserialising frames over sockets. `robot/docs/cpu-contention-review.md` — which is cited by the
   three comments around them (`main.py:308`, `camera_worker.py:63`, `964`) and which does carry
   measured per-thread numbers — has no ~54 % row: its measured receive-side costs are
   `camera-capture` ~47 % and `queue0:src` ~42 % separately (section 8). ~54 % may be a later
   measurement in the own-camera era; **it is not in that document**, and no commit body gives it.
   Treat it as an estimate, not a measurement.

## 11. The four camera values as the LIVE file sets them (read 2026-09-14)

Source: `body/env/robot.env` on gx10-1 — the copy results 37 B.1.8 pulled from the Pi at
2026-09-14T03:02:50Z, 12,934 bytes, sha256 `63cd6722486a217c2af74abd7f49137f981a9aa92ad05af00b8ac26537232f31`.
Gitignored (it carries tokens); only the keys below were read, and no value here is a secret.

**The useful result is which keys are ABSENT.** Three of the four are not in the live file at all,
so the deployed robot runs the code defaults — which is what this file already recorded, but it
recorded it as a gap rather than as a fact. It is now a fact, with a digest behind it.

| key | live value | line | what it means |
|---|---|---|---|
| `RRROBOT_OWN_CAMERA` | **`1`** — set, on | `robot.env:102` | The deployed robot **does** own the camera in-process. Section 1's "carry the switch, drop the default" is confirmed against the live file and no longer rests only on `daemon_launcher.sh`'s comment |
| `REACHY_CAMERA_MODE` | **commented out** in the file, and **set in the environment** | `robot.env:101` | Commented out on the line directly above `RRROBOT_OWN_CAMERA`. **The conclusion this row drew from that is wrong and is corrected below.** |
| `RRROBOT_LORES_FPS` | **absent** → code default **15** | — | `main.py:405-407` |
| `RRROBOT_JPEG_FPS` | **absent** → code default **8** | — | `main.py:405-407` |

### 11.1 Correction, 2026-09-17 (task 40 C.4): the mode is set, just not in the file

This row used to end *"So mode discovery takes section 9's second path every boot: `GET
/api/camera/specs` with a 2.0 s timeout … The fallback `(2304, 1296)` is reached only if that
query fails."* **It takes the FIRST path, every boot, and has since 2026-05-19.** Read on the
Pi 2026-09-17T09:03Z, read-only:

    /etc/systemd/system/reachy-mini-daemon.service.d/override.conf   (root, dated 2026-05-19)
      Environment="REACHY_CAMERA_MODE=R2304x1296at30fps"
      ExecStart=/opt/reachy_overrides/daemon_launcher.sh

and the daemon hands its **whole environment** to every app it starts —
`app_env = os.environ.copy()` at `reachy_mini/apps/manager.py:189` (a **Pi path**,
`/venvs/mini_daemon/lib/python3.12/site-packages/…`, `reachy_mini` 1.10.0), scrubbing only the
eight `GST_*`/`XDG_*` keys listed there. `REACHY_CAMERA_MODE` is not among them.

**The old app's own docstring says so and this file did not read it**:
*"Use `REACHY_CAMERA_MODE` env var if present (set by the daemon's systemd drop-in, which child
processes typically inherit)"* (`_camera_override.py:17-19`). So `_discover_target_mode`
(`:78-81`) returns `R2304x1296at30fps` from the environment and never reaches the HTTP
fallback, and section 9's row about the two paths is right about the code while saying
nothing about which branch this robot takes — which is what 11.1 adds.

**Why it did not show up as a fault:** the drop-in and the daemon agree, so the first path and
the second would have returned the same string. **The lesson is the reading, not the value** —
"the key is commented out in `robot.env`" was read as "the key is unset", and a key can be set
in three places on this robot (the app's `.env`, the daemon's drop-in, the daemon's inherited
environment) of which this file had read one.

**What it means for the shell**: nothing for behaviour — the shell's camera hardcodes
`CAM_WIDTH = 2304` / `CAM_HEIGHT = 1296` in its own pipeline
(`body/src/body/shell/camera.py:132-133`) and reads no mode from anywhere. It means one thing
for the instrument: the shell's `/status` reports `old_app_camera` from the robot's `.env`
**only** (`config.py`, "Read, never obeyed"), so `REACHY_CAMERA_MODE` reads as absent there
while it is in fact set to `R2304x1296at30fps` in the process every app inherits. Recorded in
`docs/results/40-thin-body-app-slice-4.md` Part C.4; the reporting gap is not closed here.

Two neighbours read in the same pass, because they are the wedge-2 fix and this file's section 4
asserts it:

| key | live value | line | what it means |
|---|---|---|---|
| `ASD_BINDER_ENABLED` | **`false`** | `robot.env:194` | **Wedge 2's fix is live on the robot**, not merely committed. Section 4's account of the third branch being switched off is confirmed from the deployed configuration |
| `ENABLE_CAMERA` | `true` | `robot.env:83` | The camera is enabled at the app level; nothing here is gated off |

Port note for all six: **carry the reading method, not the values.** These are the OLD app's
settings. The shell sets its own, and the one that must not be inherited by accident is
`RRROBOT_OWN_CAMERA` — a shell that owns the camera while the daemon still does is the two-sided
switch half-reverted, which section 1 already names as "a camera nobody owns".

## Not found

- ~~**The live `.env` on the Pi.**~~ **CORRECTED 2026-09-14, and the correction matters more than
  the original gap.** The claim that "gx10-1 holds no copy" was wrong: results 37 **B.1.8** pulled
  the live file to `body/env/robot.env` on 2026-09-14T03:02:50Z — 12,934 bytes, sha256
  `63cd6722486a217c2af74abd7f49137f981a9aa92ad05af00b8ac26537232f31`, gitignored because it carries
  tokens. B.1.3 is the read that found the gap; B.1.8 is the step that closed it, and this file
  cited the first without the second. The four values, read from that copy (see section 11).
- **The deployed `/opt/reachy_overrides/` bytes.** `robot/tools/camera_override/` is not in the
  wheel and is deployed by `deploy_to_robot.bat` (`daemon_launcher.sh:11-12`); whether the Pi's
  copy matches `487a4db` is unverified from here.
- **A source for the `~54 %` IPC-receive figure** (caveat 8). `robot/docs/cpu-contention-review.md`
  was read and does not contain it.
- **A root cause for either codec wedge.** Neither `daemon_main.py:240-243` ("Root cause under
  investigation (suspected …)") nor results 34 claims one. The two-branch state is dated and
  attributable; it is not an explanation.
- **A frame timestamp anywhere on the Pi's camera path.** Confirmed by absence across
  `camera_pipeline.py`, `camera_worker.py` and `debug_api.py`: the only per-frame identity is an
  integer counter (section 5). This is what slice 2 Part C adds.
- **Any camera health surface.** No fault counter, no health flag, no bus watch, no watchdog
  (section 6). The app's only camera signal is the presence or absence of a 10 s throughput log
  line that cannot print zero.
- **A recorded reason for the numeric values of**: `_STALE_S 0.5`, `_DEMAND_WINDOW_S 0.5`,
  `LORES_WIDTH 320` / `LORES_HEIGHT 180` as such, the constructor defaults `lores_fps 20.0` /
  `jpeg_fps 15.0` / `hd_fps 25.0`, `RRROBOT_LORES_FPS 15` / `RRROBOT_JPEG_FPS 8` (the *rule* is
  quoted, the numbers are not), the `5.0 s` / `3.0 s` first-frame timeouts, the `2.0 s` join
  timeouts, `AF_WINDOW_FRACTION 0.5`, `MAIN_IPC_FPS 8` and the daemon's `JPEG_FPS 6` (the margin is
  reasoned, the value is not).
