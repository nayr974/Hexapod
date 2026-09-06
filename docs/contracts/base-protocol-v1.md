# Contract: base protocol v1 (GX10 to Teensy 4.1)

`REWRITE-PLAN.md` 5.3 and `DESIGN-SUMMARY.md` 7.1 fix the shape: fixed-size
binary packets with a CRC at 100 Hz over USB CDC serial, one consumer on the
GX10 side, the ROS 2 `base_bridge` node, and the Teensy's limits overriding
everything above it. The base does not exist yet; this contract is what the
firmware and the bridge are built against, so both can be tested on the desk
with a loopback before a leg is wired. Version 1 is intentionally small.

## Transport

- USB CDC ACM, the Teensy's native USB. Baud is ignored by CDC; the bridge
  opens the device by udev symlink `/dev/hexapod-teensy` (rule in
  `deploy/udev/`), never by `/dev/ttyACM*` number.
- Command packets from the GX10 at 100 Hz. Telemetry packets from the Teensy
  at 100 Hz, phase-locked to the command it just received. Either side may
  send `EVENT` packets asynchronously.
- Little-endian. Every packet is `SYNC(2) LEN(1) TYPE(1) SEQ(1) PAYLOAD(LEN)
  CRC16(2)`. `SYNC` is `0xA5 0x5A`. `CRC16` is CRC-16/CCITT-FALSE over
  `LEN TYPE SEQ PAYLOAD`. A receiver drops any packet failing the CRC and
  counts it; it does not resynchronise on partial packets beyond scanning
  for `SYNC`.
- `SEQ` increments per packet per direction and wraps at 255; a gap is
  counted and reported in telemetry, never retransmitted.

## Watchdog

If the Teensy receives no valid `CMD_*` packet for 200 ms, it enters `HOLD`:
gait frozen, body lowered to the sit height at a fixed rate, torque kept,
`fault.watchdog = 1` in telemetry. It leaves `HOLD` only on a `CMD_MODE`
with `mode = STAND` after commands resume. The GX10 side never rate-limits
below 50 Hz; a bridge that cannot hold 100 Hz logs it.

## Command packets (GX10 to Teensy)

| TYPE | name | payload | fields |
|---|---|---|---|
| `0x01` | `CMD_VELOCITY` | 12 bytes | `vx` f32 m/s forward, `vy` f32 m/s left, `wz` f32 rad/s yaw. Clamped by the Teensy to its limits; the clamped values are echoed in telemetry. |
| `0x02` | `CMD_BODY` | 16 bytes | `height` f32 m above the standing reference, `roll` f32 rad, `pitch` f32 rad, `yaw_offset` f32 rad. Rate-limited on the Teensy. |
| `0x03` | `CMD_MODE` | 2 bytes | `mode` u8: `0 SIT`, `1 STAND`, `2 WALK_TRIPOD`, `3 WALK_WAVE`, `4 HOLD` (request), `5 JOINT_TARGET`; `flags` u8: bit0 torque enable, bit1 E-stop clear. |
| `0x04` | `CMD_JOINT_TARGET` | 36 bytes | 18 x i16 joint targets in 0.01 degree units, order fixed in `base/firmware/joints.h` (leg 0 to 5, coxa, femur, tibia). Honoured only in `JOINT_TARGET` mode; used by the actuator identification rig and never by the brain. |
| `0x05` | `CMD_HEARTBEAT` | 0 bytes | may be sent instead of a velocity when nothing changes; resets the watchdog. |

The brain never sends these. The brain calls a tool that publishes a nav2
goal; nav2 publishes `cmd_vel`; `base_bridge` converts `cmd_vel` to
`CMD_VELOCITY` (`DESIGN-SUMMARY.md` 7.1).

## Telemetry packets (Teensy to GX10)

| TYPE | name | payload | fields |
|---|---|---|---|
| `0x81` | `TLM_STATE` | 2 + 36 + 36 + 18 + 24 + 1 + 12 + 2 bytes | `mode` u8, `flags` u8 (bit0 torque on, bit1 e-stop, bit2 hold); 18 x i16 joint position 0.01 deg; 18 x i16 joint current mA; 18 x u8 joint temperature C; IMU `ax ay az gx gy gz` 6 x f32 (m/s2, rad/s); `contacts` u8 bit per foot; odometry `dx dy dyaw` 3 x f32 since the last packet (m, m, rad); `crc_errors` u8, `seq_gaps` u8 since last packet. |
| `0x82` | `TLM_LIMITS` | 12 bytes | the currently applied `vx vy wz` after clamping, f32 each. Sent every packet so the bridge can publish what the base is actually doing. |
| `0x83` | `EVENT` | 2 + 4 bytes | `code` u8: `1 BUMP`, `2 TILT`, `3 SERVO_FAULT`, `4 OVERTEMP`, `5 LOW_VOLTAGE`, `6 WATCHDOG_HOLD`, `7 ESTOP`; `arg` u8 (servo index or unused); `value` f32. Sent when it happens; the corresponding fault bit stays in `TLM_STATE.flags` until cleared. |
| `0x84` | `TLM_INFO` | variable, once on connect and on request | firmware version string, joint count, limit table (`vx_max vy_max wz_max height_min height_max` f32), loop rate. |

## Limits the Teensy owns

Velocity, body height, tilt, per-joint position and current, temperature
cut-off, and the E-stop input. They are compiled into the firmware and read
out over `TLM_INFO`; the GX10 cannot raise them at runtime. The bridge
publishes them as ROS parameters so nav2's velocity smoother is configured
from the same numbers.

## ROS 2 mapping (`base_bridge`)

| direction | topic or frame | from |
|---|---|---|
| in | `/cmd_vel` (`geometry_msgs/Twist`) | nav2 |
| in | `/base/mode` (`std_msgs/UInt8`), `/base/body` (custom `BodyPose`) | the brain's nav bridge |
| out | `/odom` (`nav_msgs/Odometry`) integrated from `TLM_STATE` odometry; TF `odom -> base_link` | telemetry |
| out | `/imu/data` (`sensor_msgs/Imu`) | telemetry |
| out | `/joint_states` (`sensor_msgs/JointState`) | telemetry |
| out | `/base/contacts`, `/base/faults`, `/base/events` | telemetry and events |

The brain's nav bridge subscribes to `/base/faults` and `/base/events`; a
`BUMP` or `TILT` is a frame to the body (`base_state`) and an entry in the
room model, per `REWRITE-PLAN.md` 5.1 v2.

## Conformance tests (`tests/contract/test_base_protocol.py`, `base/firmware/test/`)

- A Python encoder and decoder round-trip every packet type with random
  payloads; CRC is verified against a known vector.
- The firmware, built for the Teensy's native test target, decodes the
  same vectors and encodes matching telemetry (PlatformIO unit tests).
- Watchdog: with a loopback harness that stops sending after 150 ms, no
  `HOLD`; after 250 ms, `HOLD` and `EVENT 6`.
- A clamped velocity request is echoed clamped in `TLM_LIMITS`.
- `CMD_JOINT_TARGET` outside `JOINT_TARGET` mode is ignored and counted.

## Open until the rig exists

Joint order and sign conventions, the odometry model, and the limit values
are placeholders until the single-leg rig (`DESIGN-SUMMARY.md` 9) measures
them. The packet layout is frozen now so the bridge and the firmware skeleton
can be written and tested against each other in loopback.
