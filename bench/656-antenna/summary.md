# 656-antenna: the right antenna's fault, for hardware support

**Motor.** Daemon name `right_antenna`, bus ID 17 (ID 18 is `left_antenna`). Model XL330-M077-T per Seeed's parts list, not read from the servo; no line gives model or firmware.

**Errors** (Pi journal `-u reachy-mini-daemon`, read 2026-11-27 02:15Z; it is RAM-only and **starts at 11-25 15:09:21Z**; older facts are from repo records, and the brain's store has no motor rows):
- `Overload Error`: 11-21 18:03:11Z to 11-23 07:35:48Z, 132,108 lines, about 1/s (5,610 from 06:00Z 11-23). Only the total survives; per day at 0.977/s, estimated: 11-21 ~20.9k, 11-22 ~84.4k, 11-23 ~26.7k.
- `Motor 'right_antenna' hardware errors: ['Overheating Error']`: first seen 11-24 02:27Z, continuous from 11-25 07:41Z (decision 236). Journal counts: 11-25 31,167 (from 15:09Z), 11-26 84,582, 11-27 7,754 (to 02:11:56Z). Max gap 1.07 s.
- Since 629b (torque off 11-25 18:07:48Z): the same, 0.98/s with torque on or off (585 in the 10 min before, 588 after). Also: `Motor communication error` 11-26 00:18:10Z, `Serial I/O recovered after 1 retries` ×3. Left antenna: nothing.

**Readings.** No temperature, load or voltage in the logs, `/status` (`status-right-antenna.json`) or store. The last register read was 2026-10-18 (`bench/antenna-2026-10-18/regs1.txt`): ID 17 at 33-34 C and 7.4 V, ID 18 at 36 C and 7.4-7.5 V. Both error status 1 (input voltage).

**Power-on vs movement.** The daemon restart at 11-23 07:35:48Z cleared the Overload, with 0 lines after it. Overheating began 13 h 18 m after the next restart (13:09:30Z). No daemon restart since; nine app restarts never cleared it: it looks latched until a power cycle.

**2026-10-13 early sign** (incidents.md): "on 2026-10-13 the right antenna sat on one encoder tick for 189.8 of 419.9 s (longest 28.2 s, 0.352 deg total range over 210 breathing cycles) while the left swept 9.756 deg at exactly ANT_FREQUENCY 0.4998 Hz"

**Forty raw lines** (`forty-lines.log`, also in `journal-excerpt.log`), all UTC: 11-25 15:09:21, 15:09:22, 18:00:00, 18:07:41, 18:07:45 ×3, 18:07:47, 18:07:48 ×2, 18:07:49, 19:24:31, 20:00:00, 20:17:07 ×2; 11-26 00:18:06, 00:18:09, 00:18:10 ×3, 00:18:12 ×2, 00:28:42, 00:28:43 ×2, 03:07:46, 03:07:47, 13:09:41, 13:50:31, 13:50:32, 19:06:38 ×2; 11-27 00:41:31, 00:41:35, 00:41:37 ×2, 00:41:38, 02:11:53, 02:11:54, 02:11:56.
