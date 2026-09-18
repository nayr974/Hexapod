# Hexapod Companion Robot: Feasibility Summary and Recommendations

Status as of 2026-09-03. Research and decisions from the planning discussion.
Purchased so far: Reachy Mini Wireless; ASUS Ascent GX10 ordered 2026-09-01;
a second GX10 bought 2026-09-03 ahead of a price increase (role undecided,
see section 6.3).

Revision note: this document originally selected a Mac mini M5 Pro as the
brain. After reviewing the existing RRRobot software (see
`RRROBOT-ONDEVICE-REVIEW.md`), the brain decision changed to an NVIDIA GB10
system, specifically the ASUS Ascent GX10. Section 6 records why. Everything
downstream of that decision has been updated here.

## 1. Concept

Three interconnected subsystems:

| Subsystem | Role | Status |
|---|---|---|
| Reachy Mini Wireless | Expressive head, camera, mic array, speaker | Purchased |
| Compute brain: ASUS Ascent GX10 (NVIDIA GB10, 128 GB) | LLM, VLM, speech to text, text to speech, perception, navigation, high-level logic | Ordered 2026-09-01 |
| Hexapod base | Walking, balance, obstacle avoidance, carries the battery | Custom build, budget under $5,000 |

Hard requirements: fully offline, no internet or external network. Reasonable
runtime on battery.

## 2. Bottom line

- Feasible under $5,000 for the base, power and sensors, but **not with any
  off-the-shelf hexapod kit**. Every kit sold today tops out around 1 to 3 kg
  payload. This robot's payload is about 5 to 7 kg.
- The design is governed by **payload mass**. Every kilogram lands on the femur
  servos and on walking power.
- The compute choice is settled on the **ASUS Ascent GX10** because the
  existing software is a prefill-heavy, concurrency-heavy CUDA workload that
  ports to it nearly verbatim. Alternatives are recorded in section 6.

## 3. Payload and mass budget

Two power layouts are carried. Both keep the servo pack separate and bare,
because a power station's 12 V port is limited to ~10 A and the femur servos
surge past 40 A.

| Item | Option A: power station | Option B: bare pack |
|---|---|---|
| ASUS Ascent GX10 | 1.2 kg | 1.2 kg |
| Reachy Mini Wireless | 1.48 kg | 1.48 kg |
| Compute power | Anker SOLIX C300, 288 Wh, integrated inverter, BMS, charger: 4.1 kg (River 3, 245 Wh: 3.5 kg) | 4S LiFePO4 40 Ah, 512 Wh, plus 300 W inverter, BMS, fusing: ~5.2 kg |
| Servo pack | 4S LiFePO4 10 to 15 Ah, 130 to 190 Wh: 1 to 1.5 kg | shared with compute pack |
| Lidar, depth camera, Teensy, IMU, Pi Zero 2 W, hubs | ~0.5 kg | ~0.5 kg |
| Deck, wiring, Reachy charging pad | ~0.5 kg | ~0.5 kg |
| **Payload total** | **~8.8 to 9.3 kg** | **~8.9 kg** |
| Frame plus 18 servos | ~3 to 4 kg | ~3 to 4 kg |
| **All-up robot** | **~12 to 13 kg** | **~12 to 13 kg** |

Mass is a wash between the two. At the 250 to 300 Wh size a station costs
about half a kilogram over a bare pack with its own inverter, because the
inverter is required either way: the GX10 negotiates 48 V at 5 A on USB-C,
which no consumer station's USB-C port supplies, so it runs from the AC
socket through its own adapter in both layouts.

Option A is the version-one choice: swappable in thirty seconds, no battery
engineering, UPS mode for docked charging, a state-of-charge display, and
USB-C for the Pi Zero, hubs and Teensy. If the 28 V test in section 5 passes,
the station becomes the EcoFlow TRAIL 300 DC at 2.58 kg, which drops the
Option A payload to ~7.3 to 7.8 kg and removes the inverter from the chain. Its costs are a 25 x 21 x 11 cm
block on the deck, a compute-runtime ceiling near three hours, and consumer
auto-off behaviour that must be disabled. Option B wins on density and
footprint and is the upgrade if the runtime ceiling or the block bites.

The GX10 is about half a kilogram heavier than the Mac mini it replaced, and
it removes the separate base computer, so the electronics mass is roughly
neutral. The all-up mass sits toward the top of what the chosen servos
handle, and it is the first thing to verify on the single-leg rig (section 9).

## 4. Hexapod base

### 4.1 Servo selection (18 servos, mixed fleet)

Single 12 V rail, single Feetech packet protocol, two physical buses.

| Joint | Servo | Torque | Weight | Speed | Bus | Price | Qty | Subtotal |
|---|---|---|---|---|---|---|---|---|
| Femur | Feetech SM80BL-C001 | 80 kg·cm @ 12 V | 97.5 g | 0.161 s/60° | RS485 | $187 | 6 | $1,122 |
| Coxa, tibia | Feetech STS3250 | 50 kg·cm @ 12 V | 74.5 g | 0.133 s/60° | TTL | ~$50 | 12 | ~$600 |
| | | | | | | | **18** | **~$1,720** |

Reasoning:

- The femur is the only joint that needed the upgrade. At 10 kg all-up in a
  tripod gait, each supporting leg carries ~3.3 kg. With the foot within 10 cm
  horizontally of the femur joint that is ~35 kg·cm static, more when stepping.
  At 12 to 13 kg all-up the static figure is ~45 kg·cm, still inside the
  SM80BL's margin but with less room for dynamics. Verify on the rig.
- SM80BL is brushless, so it runs cooler under sustained load, and it is half
  the weight, faster and cheaper than the SM85CL alternative.
- Tibia carries little torque if kept near vertical under the body. Coxa sees
  mostly propulsion loads. 50 kg·cm is comfortable at both.
- STS (TTL) and SM (RS485) share Feetech protocol 0 and the same SDK. They
  cannot share a wire, so run a TTL bus and an RS485 bus from two UARTs on the
  Teensy, with a MAX485-class transceiver on the RS485 side.
- Rejected: 24 x STS3250 with doubled femurs ($1,200, more mechanical
  complexity). Dynamixel XM540 ($420 to $495 each, ~$7,500 for 18). Hiwonder
  HTD-85H femur + HTD-45H elsewhere (~$640 total, but 2S and 3S servos need
  two rails, and potentiometer feedback).

### 4.2 Servo power rail

- SM80BL stalls at 5.9 A. Six femurs on a stumble plus twelve STS3250s means a
  rail that delivers 40 A peaks without sagging.
- Fuse each leg. Keep the servo rail isolated from the GX10's inverter feed.

### 4.3 Kits evaluated and rejected

| Kit | Why not |
|---|---|
| Hiwonder JetHexa (Jetson Nano, lidar, depth cam, 35 kg·cm servos) | 2 to 3 kg robot, ~1 to 2 kg payload. Closest turnkey option, still far short. |
| Hiwonder SpiderPi Pro (Pi 5, 20 kg·cm servos) | Weaker still. |
| CrustCrawler HexRod | 3.4 kg payload rating, discontinued. |
| Freenove, DFRobot, Lynxmotion class | Hobby tier, sub-kilogram payload. |

### 4.4 Control electronics and sensors

| Item | Choice | Price |
|---|---|---|
| Reflex controller | Teensy 4.1: inverse kinematics, gait, IMU balance, both servo buses, foot contacts, E-stop, heartbeat watchdog, 100 to 200 Hz | ~$35 |
| RS485 transceiver, bus wiring, DC-DC converters | | ~$80 |
| Navigation computer | The GX10 itself, ROS 2 Jazzy native on DGX OS | included |
| 2D lidar | RPLIDAR C1 or LDROBOT LD19 | $70 to $130 |
| Depth camera | **OAK 4 D Pro W, ordered 2026-09-07 (REWRITE-PLAN decision 20).** OAK-D Lite was the original budget line; the choice narrowed on 2026-09-06 to the OAK-D Pro Wide against the OAK 4 D Pro wide, both with depth computed on the camera so the GX10's GPU stays out of it. Task 16 built both drivers on this box under ROS 2 Jazzy arm64 from plain packages; the OAK 4's on-camera compute decided it, its rolling-shutter colour and newer driver are the caveats carried | about $600 |
| IMU | BNO085 class, on the Teensy | ~$25 |
| Foot contact | 6 x FSR on the Teensy's analog inputs | ~$50 |
| Onboard network | Spare Raspberry Pi Zero 2 W as access point (hostapd), bridged to the GX10 over USB Ethernet gadget. Task 01 Part A: the GX10's own MT7925 radio reports AP mode, so the box can host the fallback AP itself; whether the Pi Zero stays is open | owned |
| USB | Two powered USB-C hubs, one for the camera, one for serial and lidar | ~$60 |

Rejected for the reflex layer: Raspberry Pi Zero 2 W (soft real-time, one
usable UART, no ADC, SD card, 20 s boot). It is used for the access point and
telemetry instead. A Pico 2 or ESP32-S3 would also work with compromises.

### 4.5 Base budget

| Item | Cost |
|---|---|
| 18 servos (6 x SM80BL, 12 x STS3250) | $1,720 |
| Frame, aluminium brackets, printed or CNC body plates, fasteners | $400 |
| Teensy, transceiver, DC-DC converters, hubs | $175 |
| Lidar | $70 to $130 |
| Depth camera | $270 |
| IMU, foot sensors | $75 |
| Power, Option A: Anker C300 or River 3 ($200 to $300) plus a bare 4S servo pack with BMS and fusing ($150) | $350 to $450 |
| Power, Option B instead: 4S LiFePO4 40 Ah, inverter, BMS, fusing | $450 to $600 |
| Deck, Reachy wireless charging pad, wiring, connectors | $200 |
| Spares and rework allowance | $400 |
| **Total** | **~$3,650 to $4,000, depending on the power option** |

The separate base computer is gone, which offsets most of the larger pack.
The GX10 itself is not in this budget.

## 5. Power and runtime

| Consumer | Draw |
|---|---|
| GX10, idle headless | ~22 W at the wall (community figure, not yet measured here). Measured on gx10-1, task 01: GPU domain only, 10.2 W with no engine and 12.6 W with Tier A loaded and idle; the box exposes no input-power telemetry, so the wall figure needs the meter |
| GX10, LLM inference | 60 to 90 W at the wall (community). Measured on gx10-1, task 01, GPU domain under the robot-shaped load at 1 Hz over a 30-minute run (task 02 control): mean 32 W, p90 66 W, max 71 W; with the ambient streams on a second small model, mean 26 W, p90 47 W, max 57 W; both servers loaded and idle, 10.9 W; wall pending the meter |
| GX10, full load | ~200 W measured, 240 W supply |
| GX10, realistic average under the RRRobot ambient-cognition load | ~50 W |
| Inverter loss | 10 to 15 % |
| Lidar, camera, Teensy, Pi Zero, hubs | ~10 W |
| Hexapod walking at this mass | ~120 to 180 W (estimate, scaled; bench test before trusting) |
| Hexapod sitting, torque off | ~0 W |

The brain is never truly idle under this software: the inner-voice appraiser
runs every 10 s, scene gist every 20 s, the SEV detector on motion, the floor
classifier on every speech final. That is why the average is budgeted at
50 W rather than the idle figure.

Compute-side draw from the battery, both options: ~50 W brain average, ~10 W
peripherals, 5 to 10 W inverter quiescent, 10 to 15 % conversion loss, so
roughly 75 W.

| Duty cycle | Option A, C300 288 Wh + 190 Wh servo pack | Option B, 512 Wh shared |
|---|---|---|
| Mostly conversing, servos off | ~3.2 h, compute-limited | ~6 h |
| 25 % walking | ~3.2 h compute, ~4 h servo | ~3.5 h |
| Continuous walking | ~1 h servo-limited | ~1.8 h |

Option A's compute ceiling is fixed by the station; a second charged station
swapped at the three-hour mark restores it in under a minute.

Design rules:

- **Sit down and disable servo torque whenever the robot is talking or
  thinking.** Holding a standing pose is what drains hexapods and cooks servos.
- The GX10 ships with a 240 W, 48 V adapter, but that adapter also advertises
  28 V and 36 V profiles, the box's PD controller accepts lower contracts,
  and a documented failure mode shows it boots and runs capped at ~30 W on a
  failed negotiation. Whether it runs usefully on a 140 W, 28 V source has
  not been published by anyone. **Test this first** with a $40 140 W GaN
  adapter once the GX10 arrives: boot, read the negotiated cap, run the full
  stack under load. If it holds, the compute station becomes the EcoFlow
  TRAIL 300 DC (288 Wh, 2.58 kg, two 140 W USB-C ports, no inverter): 1.5 kg
  lighter and ~10 % more efficient than the C300 on AC. If not, the C300 or
  River 3 on AC through the stock adapter stays the plan.
- No consumer station supplies 48 V on USB-C today. The Talix Zeta does at
  1 kWh and 9.8 kg, too heavy; its 91 Wh 240 W power bank proves the category
  and is worth watching. A DIY 12.8 V to 48 V EPR source is feasible in
  principle, untested with the GX10, and not a plan.
- Servo pack and brain rail stay isolated so servo surges never brown out the
  GX10.
- On a power station, disable the AC auto-off timer, and mount it away from
  the Reachy's microphone array because of fan noise.
- Airflow across the GX10 is a design requirement, not an afterthought.
  Owners report units capping at 100 W with half the performance when hot.

## 6. Compute brain: evaluation

Decision: **ASUS Ascent GX10**, NVIDIA GB10, 128 GB unified memory (121 GiB
usable as measured in task 01), 273 GB/s. $5,499.99 CAD at Memory Express or Canada Computers as of
2026-09-01, about $6,160 with BC tax. Education and Inception discounts
were investigated and do not apply (no institutional affiliation; the
corporation is a consulting firm, which Inception excludes).

### 6.1 Why the platform changed from the Mac mini

The Mac mini M5 Pro was chosen on idle power and mass for a simple
conversational loop. The existing RRRobot software is not that. It sustains
on the order of 600 tokens per second of prefill demand all day from ambient
cognition, and it is served today by vLLM with prefix caching, continuous
batching and priority scheduling, all tuned and in production. (Correction,
2026-09-04: the brain sends `priority` on every request and vLLM is launched
with `--scheduling-policy priority`, but the Cortex gateway never forwards the
field, so priority is configured and inert today. The rewrite fixes this; see
`REWRITE-PLAN.md`.)

| | Mac mini M5 Pro, MLX | GX10, CUDA |
|---|---|---|
| Prefill | 500 to 900 tok/s, estimated | ~4,000 tok/s community; **1,300 to 2,000 tok/s measured on gx10-1** (task 01: 1,965 at a cold 16k prompt, 1,388 at 63k) |
| Ambient load as GPU duty | 60 to 100 % on the 27B, forcing a 4B second tier | ~15 % on the 27B, estimated; **measured 47 % mean at 1 Hz** under the task 01 robot-shaped load, and the floor classifier missed its 1 s deadline on every request, so the 4B second tier is needed here too |
| Decode, Qwen3.8-27B | 15 to 30 tok/s, estimated | 28 to 38 tok/s community (code content, SGLang with a block drafter); **measured on gx10-1 with vLLM 0.28.0 and MTP n=3: 13.6 tok/s at 15k context, 24 tok/s at 1 to 5k** |
| Prefix caching for hybrid Qwen | broken in every Mac server today | works, already in use |
| Priority scheduling across consumers | must be built | vLLM, configured; gateway must forward the field |
| Cortex engines | all three replaced, Fish voice lost | port nearly verbatim |
| Perception | carries over | port CoreML to CUDA ONNX Runtime, days |
| ROS 2 for the base | separate computer required | same box |
| Idle / inference | 7 W / 30 to 65 W | 22 W / 60 to 90 W at the wall (community); GPU domain measured 10 to 13 W idle, 31 W mean and 69 W peak under load (task 01) |
| Mass with inverter | ~1.4 kg | ~1.9 kg, minus the base computer it replaces |
| Price | ~$2,200 USD | ~$4,000 USD |

Under this workload the Mac's idle-power advantage largely disappears, and
the Mac path would have meant weeks of new serving-layer engineering to arrive
at a slower version of what already runs. The CUDA path also keeps Jetson Thor
open as a future drop-in if it ever becomes obtainable at a sane price.

### 6.2 Alternatives considered

| Option | Verdict |
|---|---|
| Mac mini M5 Pro 64 GB | Best idle power and mass. Rejected once the real workload was understood; see 6.1 |
| Mac Studio M5 Max / Ultra | 2.7 to 3.6 kg, 480 W supply, no DC option. Not for legs |
| MacBook Pro 16" M5 Max | Good power system, but a large flat rectangle that does not mount on a hexapod body |
| AMD Strix Halo mini PC | Fast on this model but ROCm remains hobbyist-hostile next to CUDA and MLX; Fish via vLLM-Omni does not run on it |
| Jetson AGX Thor | Purpose-built, DC input, robotics IO. $5,499 USD after the July 2026 hike and hard to obtain. Same software path as the GX10 |
| Jetson AGX Orin 64 GB | ~8 to 10 tok/s on a 27B model, no FP4, poor value post-hike |
| Other GB10 boxes in Canada | DGX Spark $7,300 to $9,449 CAD, Gigabyte AI TOP ATOM ~$8,200, Lenovo PGX $8,299, HP ZGX Nano $11,030, Dell Pro Max from $11,398. MSI EdgeXpert and Acer GN100 withdrawn from Canadian retail |

### 6.3 The second GX10 and DeepSeek V4 Flash

A second GX10 was bought ahead of a price rise. It is not required by the
version-one design, but it opens a model class the single box cannot hold.

**DeepSeek V4 Flash** (284B MoE, 13B active, MIT licence; the model the
RRRobot brain already uses through OpenRouter) needs two GB10s at FP8
(~167 GB for the whole checkpoint, not per box: task 17 measured
`DeepSeek-V4-Flash-0731` at 155.4 GiB on disk, about 77.7 GiB per rank at
TP=2). Current two-node numbers from the NVIDIA Spark forum, vLLM TP=2
with DSpark speculative decoding over the 200G ConnectX-7 direct cable:

| Metric | V4 Flash, two GB10s | Qwen3.8-27B, one GB10 |
|---|---|---|
| Fresh prefill | ~1,740 tok/s | ~4,000 tok/s community; 1,300 to 2,000 measured (task 01) |
| TTFT floor, warm | 0.29 s | ~0.5 s community; measured 3.2 s p50 for the 16k robot prompt with 73 % served from cache, 0.4 s for a 450-token prompt (task 01) |
| Decode, single stream | 40 tok/s, 60 to 67 with DSpark | 28 to 38 tok/s community, code content; 13.6 to 24 measured with MTP n=3 (task 01) |
| Aggregate | ~120 tok/s at 12 seats, ~170 ceiling | ~85 tok/s at 10 |
| Prefix-cache hit on agent workloads | 92.6 % | similar |
| Per-turn cost for a 2 to 3k-token spoken tail | 1.2 to 1.7 s | ~0.6 s |
| Vision | V4-Flash-Vision-Exp weights released 2026-08-31. Correction 2026-09-04: a community port serves it on two Sparks at TP=2 with the model's own ViT inside a patched vLLM 0.21 image, NVFP4 MLA KV, 1M context, DSpark n=5; reported single-stream decode 34.6 tok/s prose, 64.2 code, 67.6 mean, prefill 1,513 tok/s at 8k and 2,639 at 100k, a 336 px image answered in 1.03 s; five bind-mounted patch files, one of which halves decode silently if omitted (tonyd2wild, GitHub, updated 2026-08-31; community numbers, not measured here) | native |
| Peak SoC temperature on an open desk | 96.7 °C | lower |
| Known failure modes | ConnectX-7 link wedge needing cold boot; shared-memory deadlock at 16 seats | routine |

A second candidate for the pair, added 2026-09-04 from the NVIDIA Spark
forum (one user, miken, thread 382041, post 5; community numbers, not
measured here): **GLM-5.3-Flash**, a frontier-class MoE (about 320B total,
18B active per the companion thread), as `Intel/GLM-5.3-Flash-W4A16-AutoRound`
(4-bit GPTQ; 169 GiB of safetensors in the repository per task 17, so
the thread's "82 GiB" is the per-box share at TP=2) on two Sparks at TP=2
under a vLLM development build with FP8 KV and the DFlash2 drafter. Reported: cold
prefill 1,405 tok/s; decode at concurrency 1 of 23 to 25 tok/s on prose, 52
on code, 39 on structured output; 26 to 75 tok/s per stream under an 8-way
load; a cached 32k-context turn at 0.7 s TTFT with 99 % prefix hits; 524k
context; a tool-calling bench score of 90 out of 100; 10 minutes to boot.
Against the single-box numbers this repo measured for Qwen3.8-27B (tasks 01
to 03: prefill 1,260 to 1,965 tok/s, decode 13.6 tok/s at 15k context and 24
at short context, 2.2 s TTFT on the best layout), the pair matches or beats
the 27B on speed while running a far more capable model. Together with the V4 Flash Vision port in the table above, the pair now has
two frontier-class candidates with vision or tool-calling evidence on
record. That is the strongest argument yet for option 2 below, and it
depends on the bare-board mass in section 9 and on the power and heat
costs that have not changed. Both recipes run patched or pre-release vLLM
builds in containers with hand-applied fixes; the bench in next-step 8
must record every patch the way task 01 recorded flags.

Single-box V4 Flash also exists: a 3-bit pruned EXL3 checkpoint at 99.5 GB
runs on one GB10 at 44 to 47 tok/s with DSpark and ~625 tok/s prefill,
quality around a Q4 to Q5 GGUF. Strong agent quality on one box, but a
spoken turn is 4 to 5 s to first token. Suitable for the docked reasoner,
marginal for voice.

What two boxes on the robot cost: +1.2 kg plus hub and cable; both boxes at
22 W idle and 60 to 90 W under load, so about 2 h awake on one TRAIL 300 DC;
two heat sources in an enclosure; distributed failure modes; and a mass
cascade, since a second box and a second station push all-up mass to 14 to
15 kg, which takes the SM80BL femurs to their static limit and reopens the
doubled-femur or stronger-femur question.

Direction stated by Ryan on 2026-09-06, after weighing a bare board and
after tasks 02 to 12 measured the single-box GPU contention: he wants both
boxes on the robot, and may reconsider the hexapod base design to carry
them. Not a decision for today; option 2 below is the intent, and the base
sections 3 and 4 are open again where mass and runtime bind. Two boxes
change what shares a GPU, not whether things share one: whatever is
co-resident on each box still time-slices, and the scheduling rules the
single box produced (the tier split by deadline, ambient consumers
yielding while speaking, decode held for the first clause) stay in force
on each box. Ryan's words: scheduling will still be a concern. On
2026-09-06 the second box came online with its own worker session
(task 17), without the QSFP cable; its first job is the speech engines
on a second GPU over the LAN so the contention measured on one box can be
measured with two, and Ryan's stated intent for the cable is DeepSeek V4
Flash across the pair. Task 17 (results 17, Part D) prepared that pair
without launching it and found three things that bind the choice. First,
the pair and the speech role are mutually exclusive on a box: the V4
Flash 0731 lane asks vLLM for 0.78 of memory, 94.9 GiB of the GB10's
121.6, and with the three speech engines up the box has about 95.4 GiB
free, a margin of half a gigabyte against a check vLLM fails outright
(task 01 failure 2 was a third of a gigabyte short); the fraction cannot
be trimmed, since the recipe's authors record 0.80 booting and then dying
under traffic. So a pair rank runs on a box with nothing else on it.
Second, the QSFP port presents as two virtual NICs; the recipe's field
report gets 98 Gb/s with one configured and 161 Gb/s with both merged,
and the addresses must be persisted by netplan because NetworkManager
profiles on DGX OS do not survive a reboot. Third, the first boot after
any NCCL topology change re-runs JIT tuning for about 36 minutes, so the
first pair boot is budgeted at an hour. The launch plan is
`docs/tasks/drafts/pair-launch-plan.md`. Task 19 then measured the speech
role on the second box (section 8): the two-box layout takes 1.05 s off
first audio and removes the cut-outs on the Wi-Fi path, before the cable,
and the brain runs that way on the desk now. The pair bench, when the
cable arrives, stops those engines for its duration; which of the two
roles the second box keeps on the robot, or whether the robot carries
both boxes, is the base-design question sections 3 and 4 hold open.

**Measured on this pair, 2026-09-08 (task 24, `docs/results/24-glm-pair-bench.md`):**
GLM-5.3-Flash NVFP4 with the DFlash2 drafter runs across the two GX10s
over the 200G cable, on Ryan's abliterated checkpoint
(`drowzeys/keys-GLM-5.3-Flash-NVFP4-ablit-l15-45-anchorstock`, W4A4,
177 GiB read with the MTP shard excluded, 90.8 GiB resident per rank).
Boot 13 minutes; it needed the recipe's shipping KV pin of 3.0 GiB
(launcher default 6.0 and the ladder's 4.14 both starved the head to a
hard power-off) and a watchdog keyed on log staleness, not free memory.
Single stream at temperature 0: 26 tok/s on code at 33 % draft
acceptance, 18 tok/s on prose at 16 %, first token 0.43 s on short
prompts; the recipe's 46.9 tok/s at 74 % is on the stock checkpoint, and
the deficit is the drafter's acceptance on the abliterated residual
stream, not prefill. Under the recipe's own C1 to C6 sweep the pair
matches the recipe within a few percent from C2 up (48 tok/s aggregate
at C4), so the acceptance loss costs single-stream latency and little
else; the 3.0 GiB pool is 1.13x concurrency at 262k, so long contexts
queue. A 30k-token prompt: 17.9 s to first token (1,676 tok/s prefill),
34 tok/s decode, the needle found. Power on gx10-1: 11 to 14 W idle,
36 W single stream, 64 W mean and 73 W peak in prefill, 73 C, no
throttling. The fabric carried the tensor-parallel traffic on both
virtual NICs within 0.2 % of each other, busiest window 7.3 Gb/s. The
pair and the speech role cannot coexist on gx10-2 (above), and the
robot was down for this.

**DeepSeek V4 Flash with DSpark, measured on this pair 2026-09-10 (task
25, `docs/results/25-deepseek-pair.md`):** Ryan's abliterated
DSpark-merged 0731 (`drowzeys/keys-DeepSeekV4-Flash-GA-0731-Dspark-Abliterated-Anchored-Tensors`,
FP8 block-quant attention with FP4 experts, 155 GiB, the DSpark draft
layers verified byte-identical to the official 0731) in the tonyd2wild
Vision-Exp recipe's text lane, vLLM 0.21.1rc1 image, KV cache
`nvfp4_ds_mla`, `max_model_len` 1,048,576, `gpu_memory_utilization` 0.85
unpinned. Boot under ten minutes; the profiler sized the KV pool at 16.4
to 16.8 GiB for 2.48M tokens. The recipe's DSpark overlay (patch 4) is
not baked into the image and must be mounted, or the draft's shared
expert loads uninitialised: unpatched 65.7 / 38.1 / 20.9 tok/s on
count-to-100 / code / prose, patched **80.7 / 67.2 / 33.0 tok/s at 97.6 /
76.9 / 26.0 % draft acceptance**, against the guide's 80.1 / 51.8 / 33.2
on the stock checkpoint. Concurrency 6 for ten minutes: 236 requests, 0
failures, 99.5 tok/s aggregate on a flat plateau (guide 197; we run
`max_num_seqs` 12 where the guide validated 6). A 100k-token prompt: 57 s
to first token (1,750 tok/s TTFT-derived; the head's log reports 10,011
tok/s during active prefill, a different measure), 18.7 tok/s decode, the
buried constant recovered. Power on the head: 11.4 W idle, 46 to 48 W at
c=6, **70 to 78 W in 100k prefill**, which is the ceiling any power budget
must use; concurrency never came near it. Both fabric planes carried the
TP traffic within 5 % of each other. Against GLM (above) on the same
pair: three times the single-stream speed on code, twice the aggregate,
with a 1M context. Four recipe defects found by rendering rather than
reading are in results 25.

Options, in the order they are being considered:

1. **One box on the robot with the 27B; the pair at home.** When docked and
   cabled to the second box, the pair forms and runs V4 Flash for the
   nightly window (becoming, reflection, heavy planning). Off the dock the
   robot's box reverts to its single-box model. Lowest risk; uses the pair
   for what it is good at.
2. **The pair on the robot** running V4 Flash as the conversational and
   agentic brain, with the 27B alongside for vision until the vision
   variant is servable. Defensible on the current numbers; decided by
   runtime, heat and the base cascade rather than model speed.
3. **Single-box V4 Flash** on the robot if agent quality matters more than
   voice latency.

Bench test before choosing, with both boxes on the desk and reachyd's
cortex backend pointed at the pair: spoken-turn TTFT under the real RRRobot
load (voice, perception, ambient cognition all live); wall power per box
under that duty cycle, which nobody has published; and thermal behaviour
with restricted airflow, a cardboard mock of the body around both boxes
under sustained load. Keep vLLM concurrency at 8 to 12 seats.

Meanwhile the second box's certain jobs: Isaac Lab and Newton for
locomotion training (section 8.1), staging and bring-up of the Cortex and
perception ports, and hot spare.

## 7. System architecture

```
                 GX10 (DGX OS, Ubuntu 24.04 arm64)
 +----------------------------------------------------------------+
 | vLLM  .  cortex gateway  .  reachyd  .  FRS perception (CUDA)   |
 |                                                                 |
 | ROS 2 Jazzy: slam_toolbox . nav2 . depthai . lidar driver       |
 |              base_bridge node  <->  /cmd_vel /odom /imu /contacts|
 +------+--------------+--------------+---------------+------------+
   USB-C hub        USB-C hub       USB gadget       Wi-Fi
   (powered)        (powered)          |               |
      |                |          Pi Zero 2 W AP    Reachy Mini
   OAK-D Lite      RPLIDAR C1     (hostapd, bridge)  (CM4, rrrobot app)
                                      |
                   USB serial, 100 Hz |
                 +--------------------+------------------+
                 | Teensy 4.1 reflex controller          |
                 | IK . gait . balance . watchdog        |
                 | TTL bus -> 12x STS3250                |
                 | RS485 bus -> 6x SM80BL                |
                 | IMU (BNO085) . 6x foot FSR . E-stop   |
                 +---------------------------------------+
```

| Layer | Runs on | Owns | Rate |
|---|---|---|---|
| Reflex | Teensy 4.1 | Inverse kinematics, gait, IMU balance, both servo buses, foot contacts, servo current and temperature limits, hardware E-stop, heartbeat watchdog | 100 to 200 Hz |
| Navigation | GX10, ROS 2 | Lidar SLAM, costmaps, path planning, obstacle avoidance from depth, leg odometry fusion | 10 to 30 Hz |
| Brain | GX10, reachyd | Where to go and why, as navigation goals and body-pose requests | per turn |
| Body | Reachy CM4 | Head, antennas, mics, speaker, face camera, unchanged | unchanged |

### 7.1 Serial contract, GX10 to Teensy

Commands: linear and angular velocity, body height and tilt, gait mode, sit
and stand, torque enable. Telemetry: joint positions, servo currents and
temperatures, IMU, foot contact bits, leg-odometry estimate. Fixed-size binary
packets with CRC at 100 Hz over USB CDC serial. A Python ROS 2 node translates
to standard topics so nav2 sees an ordinary mobile base. micro-ROS is the
fancier option and not needed.

Watchdog: no heartbeat from the GX10 for 200 ms, the Teensy freezes the gait
and lowers the body. The language model never touches a servo; it calls a
tool that publishes a navigation goal, nav2 produces velocities, the Teensy
produces legs, and the Teensy's limits override everything above it.

### 7.2 Reachy Mini integration notes

- Reachy Mini Wireless only talks over Wi-Fi. Its USB-C port is a host port
  and does **not** charge it. It charges wirelessly, so the charging pad has
  to be built into the deck.
- Compute is a Raspberry Pi CM4 (4 GB) running the `robot/` app. It runs its
  own 12.8 Wh battery for 2 to 4 h.
- Power input if ever fed externally: 6.8 to 7.6 V.
- Mass 1.475 kg, 30 x 20 x 15.5 cm extended. It sits high, so centre of mass
  matters.
- Today the perception service polls the Reachy's camera at `robot:8765` at
  4 Hz and the Reachy polls the service back at 4 Hz. Under the rewrite
  (`REWRITE-PLAN.md` 3.2) the head link is a USB Ethernet adapter on the
  Reachy's USB-C host port into a powered hub on the GX10, carrying an
  H.264 stream encoded on the CM4 (3 to 10 Mbps) plus the voice and body
  sockets; the Pi Zero AP is the fallback. USB 2.0 is not the limit once
  the CM4 encodes; gaze round-trip latency is what gets measured.
- Division of labour: the Reachy's camera tracks people and objects above
  the ground and never feeds navigation; the base's depth camera, wired to
  the GX10 over USB 3, handles terrain, obstacles and map-frame positions
  and never feeds identity.

### 7.3 GX10 mounting notes

- 150 x 150 x 51 mm, 1.2 kg, 240 W USB-C PD input.
- Ryan's observation, 2026-09-04: most of that mass is the thick metal
  chassis, which is not part of the cooling path, and it opens with four
  screws. A custom mount carrying the bare board and its cooler could put
  both GX10s on the robot for less than one cased unit. Measured by Ryan
  on 2026-09-06: the bare board with its cooler reads about 950 g against
  the 1.2 kg cased unit, so the shell is about 250 g, not most of the
  mass. Two bare boards are about 1.9 kg: the pair on the robot costs
  roughly 0.7 kg over one cased box, plus hub and cable, not the 1.2 kg
  the section 6.3 cascade assumed, and not nothing. Things to check when it is opened: whether the shell forms
  the blower's intake or exhaust duct, where the Wi-Fi antennas live,
  what the shell grounds, and how the QSFP and USB-C ports are supported.
- Give it ducted airflow. Thermal capping at 100 W is a documented failure
  mode in enclosures.
- Use powered USB-C hubs; the ports are not specified for sustained
  bus-powered peripherals. Pin serial device names with udev rules.
- Run ROS 2 natively, not in a container, so it sees USB devices without
  privilege work.
- DGX OS is Ubuntu 24.04 arm64. ROS 2 Jazzy, slam_toolbox, nav2, DepthAI,
  and the lidar drivers ship arm64 binaries.

### 7.4 Size

A 12 kg hexapod has a leg span near 70 cm. Plan a narrow-stance gait for
doorways.

## 8. LLM serving and latency

On the GX10 the serving layer is vLLM, as it is today on the workstation.
The MLX cache-broker design from the earlier revision is no longer needed;
vLLM's prefix caching and priority scheduling do that job. The tuning that
still matters:

- **Keep the bootstrap prefix cache-resident.** The ~15 to 19k token system
  prefix must never be evicted by ambient vision calls. Size the KV pool with
  that in mind and keep ambient consumers at `priority: 1`, the resident at 0,
  as the brain already does. The new gateway must actually pass the field
  through to vLLM; the current one drops it.
- **Volatile tokens at the tail.** The brain already places the room model,
  self block, recall and wall clock in the last user message. History
  compaction rebuilds the condensed head every turn past 12 turns, which
  limits prefix reuse to the system message. Append-only history with a
  periodic reseed extends the reusable prefix.
- **Thinking off for spoken turns.** Time to first word on a reasoning model
  is prefill plus every thinking token. The brain already pins this per turn
  via the `cortex_thinking` knob.
- **Stream text-to-speech** from the first complete sentence. Already how the
  robot works. Task 05 measured that the first sentence, not the engine, is
  most of the 2.7 to 3.3 s from end of prompt to first audio, so the reply
  opens with a short clause and the cut is on the first clause boundary.
- **Ambient cognition pauses while the robot speaks.** Task 06 measured
  that on one GB10 the reply's decode plus the appraiser and gist saturate
  the GPU, and the TTS engine falls behind real time; with them paused it
  keeps up. This is the software counterpart of sitting down to talk.
- **Camera frames on demand**, downscaled to 640 px, as the perception
  doctrine already specifies.

Expected before the box arrived: 28 to 38 tok/s decode with speculative
decoding, ~4,000 tok/s prefill, warm time to first token in the same 0.4 to
0.6 s range as today's workstation, end of speech to first word near today's
~1.5 s.

Measured on gx10-1, 2026-09-04, task 01 (`docs/results/01-gx10-baseline-and-tier-a.md`):
vLLM 0.28.0 native, `unsloth/Qwen3.8-27B-NVFP4`, MTP n=3, under the
robot-shaped load for 60 minutes. Interactive decode 13.6 tok/s p50 at 15k
context (24 tok/s on 1 to 5k prompts); prefill 1,300 to 2,000 tok/s; warm
interactive TTFT 3.2 s p50 with 73 % of the 16k prompt served from cache;
0.4 s TTFT for a 450-token prompt on an idle server. The 28 to 38 figure
traces to a code-content benchmark on SGLang with a block drafter; the same
forum thread measured vLLM with this exact checkpoint and MTP at 16 tok/s on
prose and 23 on code, which brackets this box (`bench/01/vllm/tuned-recipes.md`).
Three things follow. The 16k prefix, not the model, costs most of the TTFT;
the attention block is 1,600 tokens on this hybrid architecture, so prompts
under 3,200 tokens cache nothing. Forwarding `priority` changed nothing
because the engine never queued at this load. And the floor classifier
missed its 1 s deadline on every request while sharing Tier A, so Tier B is
required, not optional (task 02). Candidate speedups, none run yet: DFlash2
speculation in the installed vLLM, a wider MTP draft, and measuring on an
otherwise idle box.

Task 02 (`docs/results/02-tier-b-and-floor-deadline.md`) added the process
layout. A second vLLM process for the small model clears the floor
classifier's 1 s deadline with margin, and costs the interactive turn 1.6 s
of TTFT whenever it is busy, because GB10 has no MPS or MIG and two CUDA
contexts time-slice. The interactive TTFT is the prefill of about 4,100
uncached tokens, so the two levers are the ambient duty cycle on the second
process and the uncached token count of the interactive prompt; task 03
measures both. On the drafter, DFlash2 tied MTP on prose and won on code by
1.6 to 1.8x; its output quality is unmeasured.

Task 09 (2026-09-06) put the robot on the new brain over the LAN and
measured the live chain: 5.0 s from end of speech to first audio at the
speaker, of which the GX10's own stages are 0.65 s; the rest is the Pi
waiting for a whole first sentence (1.4 s) and the TTS engine's first audio
while Tier A decodes beside it (up to 3.7 s). Long replies skipped because
the TTS engine ran below real time under that decode. The wired link is
3 ms from the robot against 88 ms over Wi-Fi. Task 10 moved speech
orchestration to the GX10, closed the body socket with a token, and
measured decode pacing: not adopted. First clause to first audio is a
constant 3.6 s while Tier A decodes and 0.56 s when it does not, two thirds
of the delay; holding decode for the first clause brought first audio to
3.7 s, and the 2.1 s the TTS engine still took for that first driven clause
was the container needing eight codec frames under decode. Tasks 11 and 12
closed the loop: decode is held from the first clause until the engine's
first chunk is out, released on the event, and the prefix is aligned to
the engine's real block with the tool specs inside it. On the harness
inputs first audio is 3.4 s p50 and Tier A's first token 0.24 s with the
full prefix cached. Task 15 put the robot on the direct head link at 1.8
ms and Ryan's 21 turns came in at 2.9 s p50. Task 19 (2026-09-07) moved
STT, TTS and Tier B to the second box over Wi-Fi and left Tier A alone on
the first: first audio 3.26 s to 2.21 s pooled over two passes of each
arm, underruns 0.31 to 0.07 per 100 chunks, Tier A decode 6.1 to 11.3
tokens/s, transcript latency unchanged, the hop 20 ms. The brain runs that
way now; the cut-outs Ryan heard were the TTS engine falling below real
time under Tier A's decode on one GPU, and on two GPUs that cost is 0.6 ms.
Tasks 24 to 28 (2026-09-08 to 11) then measured three brains on the same
instrument. The DeepSeek V4 Flash pair across the cable (task 26): first
audio 2.39 s, and TTS beside a decoding GPU collapses to 0.43x real time
whatever the model, so a decoding box cannot host the voice.
Qwen3.8-Flash-Next on one box with MTP off (task 28), speech and Tier B on
the other: first token on the aligned real prefix **0.42 s p50**, **first
audio 1.60 s p50**, 10 of 10 spoken, decode about 24 tok/s; Ryan's
verdict "nearly perfect. Very fast responses. I think I detected one
brief underrun." The prefix aligner needed a fix for this template (a
system-only probe is rejected) and the engine's block size is 800, read
from its log and a cache probe, not from `/metrics`, which reports 4.
Task 28 closed 2026-09-11 with the rest of it: decode 24.8 tok/s
single stream with an idle brain resident, flat across workloads, 20 %
under the recipe's figure and unattributed because the recipe's
default `MTP=2` does not boot at 128k context and 0.70 of memory (no
KV left for one request with the drafter resident) and retries forever
under its restart policy; the engine reads an image's pixels (two
controls), the brain's image path untested; speech on the other box
holds 575 ms to first chunk whatever the language engine is doing,
with each concurrent decode displacing one clause. The one audible
underrun is a short opening clause, fixed in task 29 where the opening
is cut. Like for like on the same ten harness inputs, the pair's first
token is 0.792 s and Qwen's unaligned 0.789 s; Qwen aligned is 0.424 s,
so the headline gain is the prefix aligner, not the model or the box
count (results 26 addendum, results 28 Part F). This is the walking layout of 8.1 measured: one box for the
language model, one for everything timely.

Phase 4, head perception, closed 2026-09-14 (tasks 31 to 36, results 31
to 36). Perception runs as its own unit on gx10-1 beside the brain,
pulling the head camera's JPEG at 8 Hz over the private link and running
SCRFD and AdaFace on TensorRT: tick p50 34.9 ms and p95 51.0 ms on
camera-healthy windows against the 97 ms gate, no detectable cost to
speech beside Tier A, so perception stays on the box that terminates the
head link and the gx10-2 arm is optional (results 31 C.2, 33 A.3). The
room model, the anonymous ledger with one bank per person (twelve
prototypes by bucket, banking only after twenty seconds of attentive
dwell), enrolment by conversation with a confirmation and a name
filter, the speaker tag from the STT's diarizer bound per turn to the
one face in view, the reverse channel the Pi pulls for its tracker, the
console's perception views, the mint crops, and the wakes that reach
speech through the brain's ledger consumer are all live. The greeting
by name on return fired for the first time at 2026-09-13 23:44:43Z on a
measured absence of 2822 s, after three independent blockers were found
in one day (results 35 and 36). Measured on the way: the diarizer's id
restarts at every commit and a faint untranscribed voice takes its first
slot, so the id is evidence inside one utterance only and the face is
the durable anchor (results 34 D.1, gx10-2's bench); a hand over the
face embeds at 0.27 to 0.33 against the owner's bank while two genuine
views of the same face already score under the 0.48 mint bar, so no
threshold separates an occluded owner from a phantom and the identity
linger, applied to minting and waking, is the rule instead (results 36
F and H); the 60 s gist on gx10-2 pushes the TTS below real time when
its call sits inside a reply, so the gist yields to speech (results 33
A.3.6); the brain's store socket held the brain open against SIGTERM
for as long as perception ran, so every restart had been a kill
(results 36 A); a consumer cursor that only advanced on rows it owned
sat parked for twenty-five hours while reporting success (results 35
F). Not claimed: one shelf is one shelf, which needs head pose. Size:
`perception/` 16,562 insertions against a 6k target, with the
instruments (recorder, replayer, crops, counters, provenance,
contamination, the keys lint) the difference; six checks were found
measuring nothing in the closing week. Phase 5, the thin body app
against body protocol v2, starts from the fourteen-item Pi-side list in
the handoff and the draft brief for its first slice.

Phase 5, the thin body app, closed 2026-09-18 (tasks 37 to 40, results 37
to 40). The Pi runs one process, `body` 0.7.0, against body protocol v2:
camera at 15 fps served as JPEG over the head link and pulled by
perception at 14 (10.8 of about 14.9 frames a second captured, against
7.3 at the old ceiling of 8), the neck driven by the lifted integrator
from perception's gaze relay, the eyes with a known state on start and
stop, one duplex audio socket with the playback position read from the
device so the gateway's echo and barge gates key on what was heard
rather than what was sent (2.3 s apart in a real room), body-follow on
the old app's five-second consensus, the filler and the ack chirp, the
emotion frame driving the eyes and the head. Cost on the Pi: about 43
percent of one core and 155 MB in one process against the old app's
84.65 percent and 216 MB in two (results 38, 40). The gate was met on
all four items with Ryan's judgement "the robot behaves as I would expect
it now", and the phase's characteristic finding was that the robot's
ears depend on a mixer control nothing of ours had ever read: a
dashboard write set the microphone to -60 dB and the robot answered only
when the transcriber happened to stall, until the shell learned to read
and floor both gains at start. The old app stays installed as the
fallback. Two things the phase did not do: the H.264 push to the GX10
(the poll captures enough, section 9's row) and the Coral tracker
fallback (never needed). What the brain inventory at the close showed
is the next work: the scene gist is described every minute and reaches
nothing the model reads, and the old temporal-event detector is a port
with no slice.

Task 03 (`docs/results/03-layout-and-prefix-levers.md`) found the layout and
the prompt shape that meet both budgets. Floor classifier alone on the
second process, appraiser and gist on Tier A, stable prefix padded to the
1,600-token block, volatile tail 500 tokens: floor TTFT p95 0.38 s,
interactive TTFT p50 2.2 s with the MTP drafter and 1.0 s without it, at
9.2 tok/s decode. One uncached token costs about 1 ms of TTFT here, and the
drafter keeps the last prefix block out of the cache, so it trades 1.2 s of
TTFT for 3 tok/s; the two finish level at about 45 output tokens. Raising
the scheduler's batched-token limit made TTFT worse. Cutting ambient
cadence or reply length did not help while those streams shared the second
process. Tier A is back on MTP n=3 pending a drafter decision. The NGC vLLM container works on this
box through CDI with no daemon change and is a tested fallback, 5 % slower
on prose than the native 0.28.0 venv.

### 8.1 Simulation and learned locomotion

Three layers, built in order:

1. **Classical gait on the Teensy, no learning.** Tripod, ripple and wave
   gaits from a phase clock, leg inverse kinematics, IMU body levelling, and
   a search-for-ground reflex on the foot sensors. This is how every working
   hobby hexapod walks; it handles floors, rugs and cables and is the
   fallback the learned controller degrades to.
2. **Simulation as the test bench.** One robot model (URDF or MJCF from CAD)
   used to tune the gait, check servo torque and current margins at 12 to
   13 kg, verify the centre of mass with the Reachy and station up top, and
   run the Teensy gait code compiled for the host before hardware.
3. **A learned locomotion policy** for push recovery, stepping over things,
   slopes and soft ground.

Simulators and where they run:

| Tool | On the GX10 | On the RTX PRO 6000 workstation |
|---|---|---|
| MuJoCo, CPU | yes | yes |
| MuJoCo Warp / Newton, GPU-parallel | yes, confirmed on GB10 | yes |
| Isaac Lab | arm64 builds are supported on Spark-class hardware; PhysX GPU is not yet working on GB10, use the Newton backend; expect rough edges | fully supported |

Plan: model and unit-test in plain MuJoCo; train in Isaac Lab on the
workstation, or on the second GX10 with the Newton backend; deploy on the
robot's GX10.

**Where the policy executes, and what keeps the robot upright when it
does not (added 2026-09-10 on Ryan's question).** The learned policy is
a small network, hundreds of thousands of parameters, at 50 to 100 Hz on
a few dozen inputs; it runs on the GX10's **CPU**, pinned to an isolated
core under real-time scheduling, never on the GPU. Tasks 02 to 26
established that the GB10's GPU time-slices between processes with no
way to weight one over another, and a decoding model starves a
co-resident consumer; a policy on the CPU is untouched by any of that.
The Teensy keeps the reflex layer: servo position and torque limits, IMU
levelling, the classical gait of layer 1, and a deadline: when policy
targets stop arriving for a few ticks it holds the stance or drops to
the classical gait by itself, so the GX10 may hang, reboot or lose the
link and the robot stands. Below that, a Teensy 4.1 can execute a
network of this size with the vendor's neural kernels if the GX10's
scheduling jitter ever fails a 100 Hz loop; then the GX10 sends goals
only. Rule: no control loop that can hurt the robot or itself depends on
the GX10 answering in time, and no such loop runs on the GPU.

**Ryan's direction, 2026-09-10, which reorders the three layers above:**
"I'm not interested in a programmed classical robot gait, ideally I'm
looking for something that can manage complex environment data that
we'll be getting from the cameras and LIDAR in an outdoor setting. It may
not be a hexapod in the end, but it will be some form of walking or
balancing robot." So locomotion is a learned, perception-aware policy
from the start: joint state, IMU and a local terrain map (an elevation
map from the depth camera and lidar at about 10 Hz, a GPU consumer that
must stay timely) in, joint targets out at 50 to 100 Hz, trained in
Isaac Lab with the morphology as an input to training rather than a
constraint on it. Layer 1's classical gait is no longer a way of walking;
what remains beneath the policy is the microcontroller's reflex layer
(servo limits, levelling, the deadline) and the blind proprioceptive
mode such policies are trained with for when the map is stale. The
morphology (hexapod, quadruped, biped, balancer) is open and is decided
by simulation and the mass budget of two GX10s, a battery and the
station. Consequence for the compute layout: the terrain map, tracking
and speech must live on a GPU that is not decoding a large model (tasks
19 and 26: decode starves any co-resident consumer to under half real
time, and no priority exists between processes), so the walking layout
is one box for the language model and one for everything timely; the
pair (6.3) is what the two boxes do when docked. The single-box build of
the chosen model is therefore the next thing to measure after task 27.

**The OAK 4 D Pro's own compute (Ryan, 2026-09-10).** The camera's RVC4
is a Snapdragon-class part: an eight-core ARM CPU, an Adreno GPU and a
Hexagon NPU of about 50 TOPS, running its own Linux under DepthAI v3,
and it takes custom models and user code. The terrain pipeline for the
policy (stereo depth, obstacle segmentation, the elevation map) runs on
the camera and ships the map to the GX10 at 10 Hz, so the one timely GPU
consumer the paragraph above put on the GX10 need not be there at all.
As the controller it is the wrong place: it has no servo bus, so joint
targets would add a hop and a dependency on the camera to the loop that
must never stop; the microcontroller keeps the reflex layer and the
deadline, the policy runs on the GX10's CPU with the camera's CPU as a
fallback host, the map comes from the camera. What the camera carries is decided by
measurement when it arrives, not assumed (Ryan: "it depends, we maybe
want some perception on both GX10 depending on what models run with
reasonable performance on the camera, or if we want other vision
processing"): the models that run acceptably on its NPU at the rate the
policy needs live there; everything else, and any further vision work
(faces and identity, the scene gist, anything a large model should look
at) lands on a GX10, so both boxes may carry perception. The walking
layout's default is unchanged: a brain box that may saturate its GPU,
and a timely box for speech and whatever perception is not on the
camera; the camera's compute widens what the timely box can afford
rather than replacing it. One box carrying the brain plus speech comes
back on the table only if the clause-serial schedule (task 27) or a CPU
voice proves out. The on-camera models are task 16's Part D list, for
when the unit arrives.

Modelling rules that decide sim-to-real on this robot:

- Each joint is a PD position servo with a velocity ceiling (~450°/s for
  the STS3250, slightly lower for the SM80BL), a torque limit, 4096-count
  resolution and 5 to 10 ms of bus latency. Measure one real servo's step
  response at the chosen gains and fit the simulated stiffness and damping
  to it. Isaac Lab's actuator-network option is the fallback if the fit is
  poor.
- Run the servos softer than factory defaults: lower proportional gain and
  a torque limit set per servo at boot by the Teensy, so joints yield under
  a push. Put the same numbers in the simulator.
- Randomize mass, friction, latency and motor strength during training.
- Mount the IMU rigidly on the body frame, not on the deck with the station.
- Keep the foot sensors out of the policy's observation; use them for reward
  shaping and the classical gait's ground search only.

The three behaviours: **walking** is a policy that observes IMU, joint
positions and velocities, previous action and commanded velocity, and
outputs 18 joint targets at 50 Hz; **balance** on a statically stable
hexapod is posture, kept level with the centre of mass inside the support
polygon, and falls out of the same policy with attitude and height reward
terms plus randomized pushes; **terrain** comes from Isaac Lab's terrain
curricula, blind proprioceptive policies handling domestic cases up to
roughly a third of leg length, with a depth-camera heightmap as a later
perceptive variant. Path planning stays with nav2.

What this adds to the Teensy contract: a joint-target command mode beside
the gait mode; sync-read telemetry (joint position, velocity, load, IMU)
at 50 Hz with timestamps; a hard envelope under the policy (joint limits,
maximum step per tick, current limits, watchdog); boot-time gain writes.
The policy is a small MLP, well under a millisecond on the GX10, and would
also fit on the Teensy if walking must survive without the GX10.

Servo choice is unchanged. Torque-controllable actuators (Dynamixel X in
current mode, quasi-direct-drive units) would improve disturbance rejection
at four to eight times the price per joint; softened gains capture most of
that on the servos chosen.

### 8.2 Power station chemistry

EcoFlow TRAIL 300 DC (LiFePO4, 288 Wh, 2.58 kg, 167 × 115 × 166 mm, two
140 W USB-C) versus TRAIL Plus 300 DC (NMC, 288 Wh, 2.26 kg, 206 × 115 ×
123 mm, three 140 W USB-C). The Plus is lower and slightly smaller by
volume, a better deck shape, but NMC is rated for roughly 500 to 800 cycles
against ~3,000 for LiFePO4 and can enter thermal runaway under abuse. On a
machine that can fall, share a rail with 40 A servo surges and sit beside a
200 W computer's exhaust, the 320 g saving is not worth it. Decision: the
LiFePO4 TRAIL 300 DC in a printed cradle, unless the deck genuinely cannot
fit a 166 mm block.

Estimated runtime on the TRAIL 300 DC with one GX10, ~250 Wh usable at 90 %
conversion: asleep (GX10 idle, sensors off, ambient cognition paused) ~9 h;
awake and sitting, ~60 W at the ports, ~3.7 h; walking, the same on this
pack, servo pack limits walking to ~1 h continuous or ~4 h at 25 % duty;
heavy inference ~2.5 h. Stretching ambient-cognition intervals when nobody
has been present is the single largest runtime lever.

## 9. Open questions and next steps

1. **Verify Fish s2-pro and parakeet.cpp on GB10** before buying. Both run
   today on sm_120 with workarounds; the GB10 is sm_121 and arm64. Search the
   NVIDIA Spark forums for vLLM-Omni and parakeet.cpp reports. If Fish does
   not run, Kokoro is the fallback and the voice changes. Task 04:
   parakeet.cpp builds and runs on GB10, but it cannot read NVIDIA's GGUF of
   the English streaming checkpoint; NVIDIA's own NeMo-Speech.cpp runs it
   and is the recommended STT runtime. Task 05: Fish s2-pro runs on GB10
   through vLLM-Omni and Ryan ranked its voice first, but the default
   recipe is compute-bound at half real time and cannot speak live; one
   vendor recipe (task 06) changed nothing. Decided 2026-09-05: the voice
   is Qwen3-TTS 1.7B on the faster-qwen3-tts runtime with the same cloned
   reference, deterministic per seed, 0.35 s to first audio
   (`REWRITE-PLAN.md` decision 17). Kokoro stays the floor.
2. **Bench the walking power figure.** Build one leg, load it, measure.
3. **Confirm femur torque margin** on a single-leg rig at 12 to 13 kg all-up
   before ordering all 18 servos.
4. **Thermal test the GX10** in a mock enclosure with ducted airflow under
   sustained inference and perception load. Open desk, task 01: 66 °C max
   GPU at 1 Hz sampling, SM clock never more than 1.6 % off boost, no
   throttle reason in 60 minutes of the robot-shaped load.
5. **Ask Memory Express** whether the GX10 is in the current sale, then buy
   at $5,499.99 and expense it through the corporation.
6. **Perception port**: switch ONNX Runtime providers from CoreML to CUDA,
   re-export the Depth Anything metric model to ONNX, re-validate the tick
   budget.
7. **Rotate and untrack the secrets** in `robot/.env.cleanup-bak` before
   anything else touches that repo.
8. **Bench the GX10 pair** (section 6.3): V4 Flash TP=2 on the desk with
   reachyd pointed at it; measure spoken-turn TTFT under the real load,
   wall power per box, and thermals with restricted airflow. This decides
   one box versus two on the robot.
9. **Single-leg rig doubles as the actuator identification rig**: log step
   responses at the chosen soft gains for the Isaac Lab actuator model.
10. **Weigh a bare GX10.** Done 2026-09-06: about 950 g bare against
    1.2 kg cased, so the shell is about 250 g. Two bare boards are about
    1.9 kg, roughly 0.7 kg over one cased box; the section 6.3 cascade
    softens but does not disappear, and all-up mass with the pair lands
    near 13.5 to 14 kg, still at the femur servos' margin. The case for
    the pair now rests on what tasks 02 to 12 measured, not on mass: on one
    box the reply's own decode and the speech engine time-slice the GPU,
    which is what every remaining second of first-audio latency and every
    underrun comes from, and a second GPU removes it. What the shell does
    for airflow, antennas and grounding is still to note.
11. Rejected but worth remembering: a wheeled or tracked base with the same
   sensors is ~$800, has several times the runtime, and needs no torque
   engineering. The hexapod is a deliberate choice for terrain and character.

## 10. Sources

Hardware:

- Reachy Mini hardware datasheet: https://huggingface.co/docs/reachy_mini/platforms/reachy_mini/hardware
- Reachy Mini Wireless store page: https://store.pollen-robotics.com/products/reachy-mini-wireless-version
- ASUS Ascent GX10 at Memory Express: https://www.memoryexpress.com/Products/MX00135681
- ASUS Ascent GX10 at Canada Computers: https://www.canadacomputers.com/en/workstations/281714/asus-ascent-gx10-ai-desktop-gb10-128gb-1tb-gen4-1y-gx10-gg0010bn-gx10-gg0010bn.html
- GB10 systems on Newegg.ca: https://www.newegg.ca/p/pl?d=gb10
- DGX Spark hardware overview: https://docs.nvidia.com/dgx/dgx-spark/hardware.html
- DGX Spark power clarification: https://forums.developer.nvidia.com/t/dgx-spark-power-clarification/349668
- DGX Spark idle power update: https://www.tomshardware.com/tech-industry/artificial-intelligence/nvidia-dgx-spark-update-cuts-idle-power-by-32-percent-or-more-hot-plug-detection-on-connectx-nic-makes-for-a-more-efficient-ai-workstation
- DGX Spark 100 W cap reports: https://forums.developer.nvidia.com/t/only-getting-half-the-advertised-performance-and-capping-at-100w/352253
- Battery-powering the DGX Spark: https://forums.developer.nvidia.com/t/battery-powering-the-dgx-spark/369626
- Mac mini specs (rejected option): https://www.apple.com/mac-mini/specs/
- Mac mini 12 V DC conversion (rejected option): https://mikegyver.com/products/upgrade-service-12v-apple-mac-mini-m1-m2-m4-in-your-car-rv-boat

Servos and base:

- Feetech SM80BL: https://aifitlab.com/products/feetech-sm80bl-servo-motor
- Feetech brushless series: https://www.feetechrc.com/brushless-actuator-series.html
- Feetech STS3250 specs: https://servodatabase.com/servo/feetech/sts3250
- Feetech FE-URT-1: https://www.feetechrc.com/FE-URT1-C001.html
- LeRobot Feetech protocols: https://huggingface.co/docs/lerobot/integrate_hardware
- Hiwonder HTD-85H: https://ozrobotics.com/shop/hiwonder-htd-85h-intelligent-serial-bus-servo-stainless-steel-gear-85kg-high-torque/
- Dynamixel XM540-W270-T: https://www.robotis.us/dynamixel-xm540-w270-t/
- Hiwonder JetHexa: https://www.hiwonder.com/products/jethexa
- CrustCrawler HexRod: https://www.crustcrawler.com/products/hexrod/?prod=19
- Jetson price increase, July 2026: https://www.cnx-software.com/2026/07/22/nvidia-increases-the-price-of-jetson-modules-and-devkits-by-up-to-101/
- OAK-D Lite: https://shop.luxonis.com/products/oak-d-lite-1
- RPLIDAR C1: https://www.slamtec.com/en/c1
- Hexapod power consumption study: https://link.springer.com/article/10.1007/s10846-012-9771-9

Models and serving:

- Qwen3.8-27B specs: https://www.yottalabs.ai/post/qwen-3-8-27b-specs-hardware-requirements-how-to-run-2026
- Qwen3.8-27B at 34 to 38 tok/s on DGX Spark: https://forums.developer.nvidia.com/t/qwen3-8-27b-at-34-38-tok-s-on-dgx-spark-open-source-one-command-setup-sglang-nvfp4-dspark/380257
- Qwen3.8-27B NVFP4 vs FP8 on Spark: https://forums.developer.nvidia.com/t/qwen3-8-27b-on-dgx-spark-using-vllm-nvfp4-vs-fp8-performance/380258
- mlx-lm hybrid prefix cache issue (why MLX was rejected): https://github.com/ml-explore/mlx-lm/issues/980
- llama-server hybrid re-processing issue: https://github.com/ggml-org/llama.cpp/issues/21831

Second box, V4 Flash, simulation, power station:

- V4 Flash on two GB10 nodes, tuning and benchmark notes: https://forums.developer.nvidia.com/t/deepseek-v4-flash-on-two-gb10-nodes-tuning-and-benchmark-notes/380340
- V4-Flash-DSpark on 2x Spark, 60 to 67 tok/s: https://forums.developer.nvidia.com/t/deepseek-v4-flash-dspark-on-2x-dgx-spark-gb10-big-single-stream-speed-boost-60-67-tok-s-1m-context-now-with-concurrency/374846
- V4 Flash on a single GB10 with DSpark: https://forums.developer.nvidia.com/t/optimizing-deepseek-v4-flash-on-a-single-nvidia-gb10-gx10-with-dspark-speculative-decoding/376830
- V4 Flash EXL3 on one DGX Spark: https://github.com/MiaAI-Lab/DeepSeek-v4-Flash-One-DGX-Spark
- V4-Flash-Vision-Exp, Spark status: https://forums.developer.nvidia.com/t/deepseek-v4-flash-vision-exp-is-released-as-open-weights/381911
- Dual Spark NCCL bandwidth reality: https://multimodalflow.net/en/blog/dgx-spark-dual-node-nccl-rdma/
- ASUS GX10 ConnectX-7 and stacking: https://www.asus.com/us/support/faq/1056142/
- GLM-5.3-Flash W4A16 on two Sparks: https://forums.developer.nvidia.com/t/intel-glm-5-3-flash-w4a16-autoround/382041/5
- DeepSeek V4 Flash Vision Exp on two Sparks, DSpark, 1M context: https://github.com/tonyd2wild/DeepSeek-v4-Flash-Vision-Exp-DSpark-1M-NVFP4-KV-2x-DGX-Spark
- faster-qwen3-tts for DGX Spark: https://github.com/mARTin-B78/dgx-spark-faster-qwen3-tts and https://forums.developer.nvidia.com/t/three-times-voiceclone-voicedesign-customvoice-faster-qwen3-tts-for-nvidia-dgx-spark-gb10/370530
- Isaac Sim and Isaac Lab on DGX Spark: https://learn.arm.com/learning-paths/laptops-and-desktops/dgx_spark_isaac_robotics/
- Newton on GB10, PhysX GPU workaround: https://github.com/isaac-sim/IsaacLab/issues/4813
- Newton physics engine: https://github.com/newton-physics/newton
- Deep RL control of a hexapod, 2026: https://doi.org/10.3390/act15010033
- EcoFlow TRAIL 300 DC: https://renewableoutdoors.com/products/ecoflow-trail-300-dc-portable-power-station
- EcoFlow TRAIL Plus 300 DC: https://solarpowersupply.eu/portable-power-stations/ecoflow-trail-plus-300-dc-portable-power-station
- DGX Spark adapter PDOs: https://www.chargerlab.com/teardown-of-the-nvidia-dgx-spark-original-240w-usb-c-power-adapter/
- DGX Spark power modes: https://ai-muninn.com/en/blog/dgx-spark-30w-power-safety-mode

Discounts investigated:

- DGX Spark GB10 discount routes, pi3g: https://pi3g.com/how-to-get-nvidia-dgx-spark-gb10-discounts/
- NVIDIA education pricing: https://developer.nvidia.com/education-pricing
- ASUS Canada special offers FAQ: https://special-offers.asus.com/ca-en/faq/
